"""Integrity audit of the canonical store: `python -m engine audit [--repro]`.

Every check returns a count and up to 10 examples. "error" checks must be 0 for a milestone; "warn" checks are
reported with their counts (known, explained conditions such as name-only candidates awaiting review).
The report is written to <data>/reports/audit-<timestamp>.json.
"""
import json
import os
import re
import time

ISO = re.compile(r'^\d{4}-\d{2}-\d{2}$')
SINGLE = ('LEI', 'CIK', 'UK_CH', 'KY_SOS', 'FRS', 'MSHA_MINE', 'TRI', 'EPA_CASE')
PSC_TYPES = ('significant_control_by',)


def _canon_map(db):
    m = {n: t for n, t in db.execute('SELECT n, merged_into FROM entity WHERE merged_into IS NOT NULL')}
    cache = {}

    def canon(n):
        if n in cache:
            return cache[n]
        seen, x = [], n
        while x in m:
            seen.append(x)
            x = m[x]
            if x in seen:                      # cycle
                return None
        for s in seen:
            cache[s] = x
        cache[n] = x
        return x
    return canon, m


def run(store, log=print, repro=None):
    db = store.db
    t0 = time.time()
    canon, merged = _canon_map(db)
    out = []

    def check(name, level, rows, explain):
        rows = list(rows)
        out.append({'check': name, 'level': level, 'count': len(rows), 'examples': [list(r) if not isinstance(r, (str, int)) else r for r in rows[:10]],
                    'explain': explain})
        log(f"  {'OK ' if not rows else ('ERR' if level == 'error' else 'WRN')} {name}: {len(rows)}")

    # 1. file integrity
    ic = [r[0] for r in db.execute('PRAGMA quick_check')]
    check('sqlite quick_check', 'error', [] if ic == ['ok'] else ic, 'SQLite structural check of the database file')

    # 2. merges
    check('merge cycles', 'error', [n for n in merged if canon(n) is None], 'merged_into chains that loop')
    check('merged into a missing entity', 'error',
          db.execute('SELECT e.n, e.merged_into FROM entity e LEFT JOIN entity t ON t.n=e.merged_into WHERE e.merged_into IS NOT NULL AND t.n IS NULL'),
          'merged_into points nowhere')
    kinds = {}
    for n, k in db.execute('SELECT n, kind FROM entity'):
        c = canon(n)
        if c is not None:
            kinds.setdefault(c, set()).add(k)
    check('mixed kinds in one canonical entity', 'error', [(c, sorted(k)) for c, k in kinds.items() if len(k) > 1],
          'a person merged with a company, a mine with a facility, etc.')

    # 3. identifiers
    per = {}
    for s, v, e in db.execute(f"SELECT scheme, value, entity FROM identifier WHERE scheme IN ({','.join('?' * len(SINGLE))}) OR scheme LIKE 'REG:%'", SINGLE):
        c = canon(e)
        if s == 'REG:DE':                                # 'HRB 77425' = 'HRB77425' = '77425' (section prefix often omitted)
            v = re.sub(r'^(HRB|HRA|VR|GNR|PR)', '', re.sub(r'[^0-9A-Z]', '', v.upper()))
        per.setdefault((c, s), set()).add(v)
    check('one-per-entity identifier with two values', 'error', [(c, s, sorted(v)) for (c, s), v in per.items() if len(v) > 1],
          'a canonical entity holding two LEIs, two CIKs, two UK numbers... (a wrong merge)')
    check('identifier on a missing entity', 'error',
          db.execute('SELECT i.scheme, i.value, i.entity FROM identifier i LEFT JOIN entity e ON e.n=i.entity WHERE e.n IS NULL LIMIT 1000'), '')
    check('REG: scheme without a state/country', 'error', db.execute("SELECT scheme, value FROM identifier WHERE scheme='REG:US' OR scheme='REG:'"),
          'a registration number must carry its issuing jurisdiction')

    # 4. people
    person_merges = []
    for (detail,) in db.execute("SELECT detail FROM audit WHERE action='merge'"):
        d = json.loads(detail)
        for k in ('keep', 'merged'):
            n = int(d[k][4:])
            if 'person' in kinds.get(canon(n), set()) and 'identifier' not in d.get('reason', '') and d.get('by') != 'user':
                person_merges.append((d['keep'], d['merged'], d.get('reason')))
    check('people merged without an identifier', 'error', person_merges, 'people are never merged by name')
    check('people linked by name', 'error',
          db.execute("SELECT l.source, l.key, l.decision FROM link l JOIN entity e ON e.n=l.entity WHERE e.kind='person' AND l.decision IN ('strong','probable')"),
          'a person record attached to an entity by name matching')

    # 5. relationships
    check('relationship to itself', 'warn',
          [(r[0], r[1]) for r in db.execute('SELECT id, type, subject, object FROM relationship') if canon(r[2]) == canon(r[3])],
          'subject and object became one entity through a later merge (writes skip self-edges)')
    check('relationship without source', 'error', db.execute("SELECT id FROM relationship WHERE source IS NULL OR source=''"), '')
    check('relationship without evidence', 'warn', db.execute("SELECT id, source, type FROM relationship WHERE evidence IS NULL OR evidence=''"),
          'no link to the original document or page')
    check('empty-string dates', 'error', db.execute("SELECT id FROM relationship WHERE start='' OR end='' OR observed=''"), 'unknown must be NULL')
    bad_dates = [(i, s, e) for i, s, e in db.execute('SELECT id, start, end FROM relationship WHERE start IS NOT NULL OR end IS NOT NULL')
                 if (s and not ISO.match(s)) or (e and not ISO.match(e))]
    check('non-ISO relationship dates', 'error', bad_dates, 'dates must be YYYY-MM-DD or NULL (unknown)')
    check('source reports end before start', 'warn',
          db.execute("SELECT id, source, type, start, end FROM relationship WHERE start <> '' AND end <> '' AND start > end"),
          'dates kept exactly as the agency filed them; pages should show them as inconsistent, not reorder them')
    check('relationship on a missing entity', 'error',
          db.execute('SELECT r.id FROM relationship r LEFT JOIN entity a ON a.n=r.subject LEFT JOIN entity b ON b.n=r.object WHERE a.n IS NULL OR b.n IS NULL'), '')
    check('PSC control without class', 'error', db.execute(f"SELECT id FROM relationship WHERE type IN ('significant_control_by') AND (control IS NULL OR control='')"),
          'every UK PSC link keeps its reported control class')
    check('PSC stored as an exact percentage', 'error',
          db.execute("SELECT id, control FROM relationship WHERE type='significant_control_by' AND (control LIKE '%\\%%' ESCAPE '\\' OR control GLOB '*[0-9]*')"),
          'bands must stay bands')
    check('PSC flattened into subsidiary_of', 'error',
          db.execute("SELECT id FROM relationship WHERE type='subsidiary_of' AND source LIKE '%psc%'"), 'PSC is significant control, not parenthood')
    check('enforcement link not to a facility', 'error',
          [r for r in db.execute("SELECT r.id, r.subject FROM relationship r WHERE r.type='subject_of_enforcement'")
           if 'facility' not in kinds.get(canon(r[1]), set()) and 'mine' not in kinds.get(canon(r[1]), set())], '')

    # 6. provenance
    check('entity without any source record', 'warn',
          db.execute('SELECT e.n, e.name FROM entity e WHERE e.merged_into IS NULL AND NOT EXISTS (SELECT 1 FROM link l WHERE l.entity=e.n) '
                     'AND NOT EXISTS (SELECT 1 FROM entity m WHERE m.merged_into=e.n)'),
          'should be 0; created only through a record')
    check('link to a missing entity', 'error', db.execute('SELECT l.source, l.key FROM link l LEFT JOIN entity e ON e.n=l.entity WHERE e.n IS NULL'), '')

    # 7. candidates
    check('stale candidates (both sides already one entity)', 'warn',
          [(a, b) for a, b, c in db.execute("SELECT entity, other, class FROM candidate WHERE class IN ('probable','possible')") if canon(a) == canon(b)],
          'review queue entries already resolved by a merge')

    stats = {
        'entities': dict(db.execute('SELECT kind, COUNT(*) FROM entity WHERE merged_into IS NULL GROUP BY kind').fetchall()),
        'merged_rows': db.execute('SELECT COUNT(*) FROM entity WHERE merged_into IS NOT NULL').fetchone()[0],
        'identifiers': dict(db.execute('SELECT scheme, COUNT(*) FROM identifier GROUP BY scheme').fetchall()),
        'relationships': dict(db.execute('SELECT type, COUNT(*) FROM relationship GROUP BY type').fetchall()),
        'relationships_by_verification': dict(db.execute('SELECT verification, COUNT(*) FROM relationship GROUP BY verification').fetchall()),
        'relationships_dated': db.execute('SELECT COUNT(*) FROM relationship WHERE start IS NOT NULL').fetchone()[0],
        'records': dict(db.execute('SELECT source, COUNT(*) FROM record GROUP BY source').fetchall()),
        'decisions': dict(db.execute('SELECT decision, COUNT(*) FROM link GROUP BY decision').fetchall()),
        'candidates': dict(db.execute('SELECT class, COUNT(*) FROM candidate GROUP BY class').fetchall()),
        'merges': db.execute("SELECT COUNT(*) FROM audit WHERE action='merge'").fetchone()[0],
    }
    rep = {'at': time.strftime('%Y-%m-%dT%H:%M:%S'), 'seconds': round(time.time() - t0), 'checks': out, 'stats': stats,
           'errors': sum(c['count'] for c in out if c['level'] == 'error'), 'repro': repro}
    return rep


def reproducibility(build_fn, open_fn, folder, limit=300, log=print):
    """Build the same sample twice into fresh stores; the content (names, identifiers, relationships) must be identical."""
    import hashlib
    hashes = []
    for i in (1, 2):
        p = os.path.join(folder, f'repro-{i}.sqlite')
        for suffix in ('', '-wal', '-shm'):
            if os.path.exists(p + suffix):
                os.remove(p + suffix)
        st = open_fn(p)
        build_fn(st, sec_limit=limit, log=lambda *a: None)
        h = hashlib.sha256()
        for q in ('SELECT kind, name, jurisdiction FROM entity WHERE merged_into IS NULL ORDER BY n',
                  'SELECT scheme, value, entity FROM identifier ORDER BY scheme, value',
                  'SELECT subject, type, object, start, end, source, control FROM relationship ORDER BY subject, type, object, start, end, source'):
            for r in st.db.execute(q):
                h.update(repr(tuple(r)).encode())
        hashes.append(h.hexdigest())
        st.db.close()
        log(f'  repro build {i}: {hashes[-1][:16]}')
    return {'sample_sec_companies': limit, 'hashes': hashes, 'identical': hashes[0] == hashes[1]}
