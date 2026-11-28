"""Persistent identity store (SQLite, Python standard library).

The SQLite file is the source of truth for TPC Canonical Entity IDs. Keep it (it lives on the data drive)
and keep the published id-registry export: if the file is ever lost, IDs can be re-attached by identifier.

Merges never move or delete rows. A merge only sets entity.merged_into, so un-merging restores the exact
state before; every merge and un-merge is written to the audit table with its evidence.
"""
import datetime as dt
import json
import sqlite3

from . import normalize as N

SCHEMA_VERSION = 2
SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS entity (
  n INTEGER PRIMARY KEY AUTOINCREMENT,          -- TPC-%08d
  kind TEXT NOT NULL,                           -- org | facility | mine | person
  name TEXT NOT NULL,
  jurisdiction TEXT,                            -- jurisdiction of formation when known (US-DE, GB ...)
  country TEXT, state TEXT, city TEXT,          -- where it is / operates (corroboration only)
  status TEXT,
  created TEXT NOT NULL,
  merged_into INTEGER REFERENCES entity(n)
);
CREATE TABLE IF NOT EXISTS identifier (
  scheme TEXT NOT NULL, value TEXT NOT NULL,     -- LEI, CIK, MSHA_OPERATOR, KY_SOS, UK_CH, FRS ...
  entity INTEGER NOT NULL REFERENCES entity(n),
  issuer TEXT, jurisdiction TEXT, valid_from TEXT, valid_to TEXT,
  source TEXT NOT NULL, verification TEXT NOT NULL,   -- official | cross_reference | source_specific
  added TEXT NOT NULL,
  PRIMARY KEY (scheme, value)
);
CREATE TABLE IF NOT EXISTS alias (
  entity INTEGER NOT NULL REFERENCES entity(n),
  name TEXT NOT NULL, legal TEXT NOT NULL, core TEXT NOT NULL, first TEXT NOT NULL,
  kind TEXT NOT NULL,                            -- legal | former | as_listed | trade
  valid_from TEXT, valid_to TEXT, source TEXT NOT NULL,
  UNIQUE (entity, legal, kind, source)
);
CREATE INDEX IF NOT EXISTS alias_legal ON alias(legal);
CREATE INDEX IF NOT EXISTS alias_core ON alias(core);
CREATE INDEX IF NOT EXISTS alias_first ON alias(first);
CREATE TABLE IF NOT EXISTS record (              -- original source records, unchanged
  source TEXT NOT NULL, key TEXT NOT NULL, kind TEXT, name TEXT,
  url TEXT, pulled TEXT, raw TEXT,
  PRIMARY KEY (source, key)
);
CREATE TABLE IF NOT EXISTS link (                -- how each record was resolved to an entity
  source TEXT NOT NULL, key TEXT NOT NULL, entity INTEGER REFERENCES entity(n),
  decision TEXT NOT NULL,                        -- verified | strong | new | manual
  algo TEXT NOT NULL, signals TEXT, contradictions TEXT, decided TEXT NOT NULL, decided_by TEXT NOT NULL,
  PRIMARY KEY (source, key)
);
CREATE TABLE IF NOT EXISTS candidate (           -- matches NOT merged: shown for review, never silently used
  entity INTEGER NOT NULL, other INTEGER NOT NULL, class TEXT NOT NULL,   -- probable | possible | rejected
  signals TEXT, contradictions TEXT, algo TEXT, found TEXT,
  PRIMARY KEY (entity, other)
);
CREATE TABLE IF NOT EXISTS relationship (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  subject INTEGER NOT NULL, type TEXT NOT NULL, object INTEGER NOT NULL,   -- subject <type> object
  start TEXT, end TEXT, observed TEXT,           -- start/end NULL = unknown; observed = date the source said so
  discovered TEXT NOT NULL, source TEXT NOT NULL, source_key TEXT, evidence TEXT,
  confidence TEXT NOT NULL, verification TEXT NOT NULL, jurisdiction TEXT, note TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS rel_unique ON relationship
  (subject, type, object, IFNULL(start, ''), IFNULL(end, ''), source, IFNULL(source_key, ''));
CREATE INDEX IF NOT EXISTS rel_subject ON relationship(subject);
CREATE INDEX IF NOT EXISTS rel_object ON relationship(object);
CREATE TABLE IF NOT EXISTS fact (                -- source-specific attributes (status, penalties, disclosure exceptions)
  entity INTEGER NOT NULL, source TEXT NOT NULL, key TEXT NOT NULL, value TEXT, observed TEXT, url TEXT,
  PRIMARY KEY (entity, source, key)
);
CREATE TABLE IF NOT EXISTS coverage (
  entity INTEGER NOT NULL, source TEXT NOT NULL, state TEXT NOT NULL, checked TEXT, note TEXT,
  PRIMARY KEY (entity, source)
);
CREATE TABLE IF NOT EXISTS job (                 -- background discovery queue (resumable)
  entity INTEGER NOT NULL, source TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued',
  attempts INTEGER NOT NULL DEFAULT 0, next_at TEXT, last_error TEXT,
  PRIMARY KEY (entity, source)
);
CREATE INDEX IF NOT EXISTS entity_merged ON entity(merged_into);
CREATE INDEX IF NOT EXISTS identifier_entity ON identifier(entity);
CREATE INDEX IF NOT EXISTS alias_entity ON alias(entity);
CREATE INDEX IF NOT EXISTS fact_entity ON fact(entity);
CREATE INDEX IF NOT EXISTS link_entity ON link(entity);
CREATE INDEX IF NOT EXISTS candidate_other ON candidate(other);
CREATE TABLE IF NOT EXISTS http_cache (url TEXT PRIMARY KEY, body BLOB, status INTEGER, fetched TEXT);
CREATE TABLE IF NOT EXISTS audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, action TEXT NOT NULL, detail TEXT
);
"""

DISCOVERY_SCHEMA = """
CREATE TABLE IF NOT EXISTS discovery (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  entity INTEGER, scheme TEXT, value TEXT, jurisdiction TEXT,
  found_via TEXT, found_on TEXT, reason TEXT, via_rel INTEGER, depth INTEGER DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'queued',          -- queued | done | unresolved | failed | skipped
  pending TEXT, priority INTEGER DEFAULT 50, attempts INTEGER DEFAULT 0,
  last_attempt TEXT, last_success TEXT, note TEXT,
  UNIQUE (entity)
);
CREATE INDEX IF NOT EXISTS discovery_status ON discovery(status, priority);
"""

COVERAGE_STATES = {
    'found': 'Record found',
    'searched_none': 'Source searched, no matching record returned',
    'not_searched': 'Source not searched yet',
    'unavailable': 'Source unavailable',
    'unresolved': 'Entity match unresolved',
    'withheld': 'Information withheld',
    'not_disclosed': 'Information not publicly disclosed',
    'history_unavailable': 'Historical information unavailable',
    'restricted': 'Source access restricted',
    'stale': 'Data stale, awaiting refresh',
}


def now():
    return dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def tpc_id(n):
    return f'TPC-{n:08d}'


def parse_tpc(s):
    s = str(s).strip().upper()
    return int(s[4:]) if s.startswith('TPC-') else int(s)


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=120)
        self.db.row_factory = sqlite3.Row
        # WAL: readers never block on the writer; NORMAL sync is safe with WAL (a power cut can lose the last commit, never
        # corrupt the file). A large page cache matters once the store holds millions of rows.
        for pragma in ('journal_mode=WAL', 'synchronous=NORMAL', 'cache_size=-262144', 'temp_store=MEMORY'):
            self.db.execute(f'PRAGMA {pragma}')
        self.db.executescript(SCHEMA)
        self.migrate()
        self.db.commit()

    def migrate(self):
        """Additive migrations only (new columns/tables); old data is never rewritten."""
        cols = {r[1] for r in self.db.execute('PRAGMA table_info(relationship)')}
        for c in ('control', 'natures', 'status', 'last_verified', 'source_type'):
            if c not in cols:
                self.db.execute(f'ALTER TABLE relationship ADD COLUMN {c} TEXT')
        self.db.executescript(DISCOVERY_SCHEMA)
        self.db.execute("INSERT OR REPLACE INTO meta VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))

    # ---------- entities ----------
    def create(self, kind, name, jurisdiction=None, country=None, state=None, city=None, status=None):
        cur = self.db.execute('INSERT INTO entity (kind, name, jurisdiction, country, state, city, status, created) VALUES (?,?,?,?,?,?,?,?)',
                              (kind, name, jurisdiction, country or N.country_of(jurisdiction), state, city, status, now()))
        return cur.lastrowid

    def canonical(self, n):
        seen = set()
        while n is not None and n not in seen:
            seen.add(n)
            r = self.db.execute('SELECT merged_into FROM entity WHERE n=?', (n,)).fetchone()
            if not r or r['merged_into'] is None:
                return n
            n = r['merged_into']
        return n

    def members(self, n):
        """Every entity row merged into canonical n (including n)."""
        n = self.canonical(n)
        out, todo = {n}, [n]
        while todo:
            x = todo.pop()
            for r in self.db.execute('SELECT n FROM entity WHERE merged_into=?', (x,)):
                if r['n'] not in out:
                    out.add(r['n']); todo.append(r['n'])
        return sorted(out)

    def entity(self, n):
        n = self.canonical(n)
        e = dict(self.db.execute('SELECT * FROM entity WHERE n=?', (n,)).fetchone())
        mem = self.members(n)
        q = ','.join('?' * len(mem))
        rows = [dict(r) for r in self.db.execute(f'SELECT * FROM entity WHERE n IN ({q})', mem)]
        # Fill blanks from merged rows (first non-empty wins, canonical row first).
        for r in sorted(rows, key=lambda r: r['n'] != n):
            for k in ('jurisdiction', 'country', 'state', 'city', 'status'):
                if not e.get(k) and r.get(k):
                    e[k] = r[k]
        e['id'] = tpc_id(n)
        e['members'] = [tpc_id(m) for m in mem]
        e['identifiers'] = [dict(r) for r in self.db.execute(f'SELECT * FROM identifier WHERE entity IN ({q}) ORDER BY scheme', mem)]
        e['aliases'] = [dict(r) for r in self.db.execute(f'SELECT * FROM alias WHERE entity IN ({q}) ORDER BY kind, name', mem)]
        e['facts'] = [dict(r) for r in self.db.execute(f'SELECT * FROM fact WHERE entity IN ({q}) ORDER BY source, key', mem)]
        return e

    def light(self, n):
        """What matching needs: kind, jurisdiction, state, aliases, identifiers (no facts)."""
        n = self.canonical(n)
        mem = self.members(n)
        q = ','.join('?' * len(mem))
        rows = [dict(r) for r in self.db.execute(f'SELECT * FROM entity WHERE n IN ({q})', mem)]
        e = next(r for r in rows if r['n'] == n)
        for r in rows:
            for k in ('jurisdiction', 'state'):
                if not e.get(k) and r.get(k):
                    e[k] = r[k]
        e['aliases'] = [dict(r) for r in self.db.execute(f'SELECT legal, core FROM alias WHERE entity IN ({q})', mem)]
        e['identifiers'] = [dict(r) for r in self.db.execute(f'SELECT scheme, value FROM identifier WHERE entity IN ({q})', mem)]
        return e

    def update_location(self, n, **kw):
        cols = {k: v for k, v in kw.items() if v and k in ('jurisdiction', 'country', 'state', 'city', 'status')}
        if not cols:
            return
        row = self.db.execute('SELECT * FROM entity WHERE n=?', (n,)).fetchone()
        sets = {k: v for k, v in cols.items() if not row[k]}
        if sets:
            self.db.execute(f"UPDATE entity SET {', '.join(k + '=?' for k in sets)} WHERE n=?", (*sets.values(), n))

    # ---------- identifiers / aliases ----------
    def find_id(self, scheme, value):
        r = self.db.execute('SELECT entity FROM identifier WHERE scheme=? AND value=?', (scheme, str(value))).fetchone()
        return self.canonical(r['entity']) if r else None

    def ids_of(self, n, scheme=None):
        mem = self.members(n)
        q = ','.join('?' * len(mem))
        sql = f'SELECT * FROM identifier WHERE entity IN ({q})' + (' AND scheme=?' if scheme else '')
        return [dict(r) for r in self.db.execute(sql, (*mem, scheme) if scheme else mem)]

    def add_id(self, n, scheme, value, source, verification, issuer=None, jurisdiction=None, valid_from=None, valid_to=None):
        self.db.execute('INSERT OR IGNORE INTO identifier VALUES (?,?,?,?,?,?,?,?,?,?)',
                        (scheme, str(value), n, issuer, jurisdiction, valid_from, valid_to, source, verification, now()))

    def add_alias(self, n, name, source, kind='legal', valid_from=None, valid_to=None):
        if not name or not N.core_key(name):
            return
        self.db.execute('INSERT OR IGNORE INTO alias VALUES (?,?,?,?,?,?,?,?,?)',
                        (n, name, N.legal_key(name), N.core_key(name), N.first_token(name), kind, valid_from, valid_to, source))

    def by_legal(self, legal, kind=None):
        sql = 'SELECT DISTINCT a.entity FROM alias a JOIN entity e ON e.n=a.entity WHERE a.legal=?' + (' AND e.kind=?' if kind else '')
        return sorted({self.canonical(r[0]) for r in self.db.execute(sql, (legal, kind) if kind else (legal,))})

    def by_core(self, core, kind=None):
        sql = 'SELECT DISTINCT a.entity FROM alias a JOIN entity e ON e.n=a.entity WHERE a.core=?' + (' AND e.kind=?' if kind else '')
        return sorted({self.canonical(r[0]) for r in self.db.execute(sql, (core, kind) if kind else (core,))})

    def by_first(self, first, kind=None, limit=400):
        sql = 'SELECT DISTINCT a.entity, a.core FROM alias a JOIN entity e ON e.n=a.entity WHERE a.first=?' + (' AND e.kind=?' if kind else '') + f' LIMIT {limit}'
        return [(self.canonical(r[0]), r[1]) for r in self.db.execute(sql, (first, kind) if kind else (first,))]

    # ---------- records, links, candidates ----------
    def put_record(self, rec):
        self.db.execute('INSERT OR REPLACE INTO record VALUES (?,?,?,?,?,?,?)',
                        (rec.source, rec.key, rec.kind, rec.name, rec.url, rec.pulled, json.dumps(rec.raw, default=str) if rec.raw is not None else None))

    def link_of(self, source, key):
        r = self.db.execute('SELECT * FROM link WHERE source=? AND key=?', (source, key)).fetchone()
        return dict(r) if r else None

    def put_link(self, source, key, n, decision, algo, signals, contradictions, by='engine'):
        self.db.execute('INSERT OR REPLACE INTO link VALUES (?,?,?,?,?,?,?,?,?)',
                        (source, key, n, decision, algo, json.dumps(signals), json.dumps(contradictions), now(), by))

    def put_candidate(self, a, b, cls, signals, contradictions, algo):
        a, b = sorted((a, b))
        if a == b:
            return
        self.db.execute('INSERT OR REPLACE INTO candidate VALUES (?,?,?,?,?,?,?)',
                        (a, b, cls, json.dumps(signals), json.dumps(contradictions), algo, now()))

    def candidates_of(self, n):
        mem = self.members(n)
        q = ','.join('?' * len(mem))
        rows = self.db.execute(f'SELECT * FROM candidate WHERE entity IN ({q}) OR other IN ({q})', (*mem, *mem))
        out = []
        for r in rows:
            other = r['other'] if r['entity'] in mem else r['entity']
            other = self.canonical(other)
            if other in mem or other == self.canonical(n):
                continue
            out.append({'other': other, 'class': r['class'], 'signals': json.loads(r['signals'] or '[]'),
                        'contradictions': json.loads(r['contradictions'] or '[]'), 'algo': r['algo']})
        return out

    # ---------- merge / un-merge ----------
    def merge(self, keep, gone, reason, evidence, by='engine'):
        keep, gone = self.canonical(keep), self.canonical(gone)
        if keep == gone:
            return keep
        self.db.execute('UPDATE entity SET merged_into=? WHERE n=?', (keep, gone))
        self.audit('merge', {'keep': tpc_id(keep), 'merged': tpc_id(gone), 'reason': reason, 'evidence': evidence, 'by': by})
        return keep

    def unmerge(self, n, reason, by='user'):
        r = self.db.execute('SELECT merged_into FROM entity WHERE n=?', (n,)).fetchone()
        if not r or r['merged_into'] is None:
            return False
        self.db.execute('UPDATE entity SET merged_into=NULL WHERE n=?', (n,))
        self.audit('unmerge', {'entity': tpc_id(n), 'was_in': tpc_id(r['merged_into']), 'reason': reason, 'by': by})
        return True

    def audit(self, action, detail):
        self.db.execute('INSERT INTO audit (at, action, detail) VALUES (?,?,?)', (now(), action, json.dumps(detail, default=str)))

    # ---------- relationships / facts / coverage ----------
    def add_rel(self, subject, rtype, obj, source, confidence, verification, start=None, end=None, observed=None,
                source_key=None, evidence=None, jurisdiction=None, note=None, control=None, natures=None, status=None, source_type=None):
        start, end, observed = start or None, end or None, observed or None     # '' means unknown, stored as NULL
        if self.canonical(subject) == self.canonical(obj):
            return                                       # e.g. MSHA listing an operator as its own controller: no edge
        status = status or ('historical' if end else ('current' if start else None))
        cur = self.db.execute('INSERT OR IGNORE INTO relationship (subject, type, object, start, end, observed, discovered, source, source_key, '
                              'evidence, confidence, verification, jurisdiction, note, control, natures, status, last_verified, source_type) '
                              'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                              (subject, rtype, obj, start, end, observed, now(), source, source_key, evidence, confidence, verification,
                               jurisdiction, note, control, json.dumps(natures) if natures else None, status, now()[:10], source_type))
        if not cur.rowcount:                         # seen again: only refresh the verification date
            self.db.execute("UPDATE relationship SET last_verified=? WHERE subject=? AND type=? AND object=? AND IFNULL(start,'')=? "
                            "AND IFNULL(end,'')=? AND source=? AND IFNULL(source_key,'')=?",
                            (now()[:10], subject, rtype, obj, start or '', end or '', source, source_key or ''))

    def rels(self, n, direction='both'):
        mem = self.members(n)
        q = ','.join('?' * len(mem))
        out = []
        if direction in ('both', 'out'):
            out += [dict(r, dir='out') for r in self.db.execute(f'SELECT * FROM relationship WHERE subject IN ({q})', mem)]
        if direction in ('both', 'in'):
            out += [dict(r, dir='in') for r in self.db.execute(f'SELECT * FROM relationship WHERE object IN ({q})', mem)]
        for r in out:
            r['subject'], r['object'] = self.canonical(r['subject']), self.canonical(r['object'])
        return out

    def set_fact(self, n, source, key, value, observed=None, url=None):
        self.db.execute('INSERT OR REPLACE INTO fact VALUES (?,?,?,?,?,?)', (n, source, key, json.dumps(value, default=str), observed, url))

    def set_coverage(self, n, source, state, note=None, checked=None):
        assert state in COVERAGE_STATES, state
        old = self.db.execute('SELECT state FROM coverage WHERE entity=? AND source=?', (n, source)).fetchone()
        if old and old['state'] == 'found' and state != 'found':
            return                                   # a found record is never downgraded by a later empty search
        self.db.execute('INSERT OR REPLACE INTO coverage VALUES (?,?,?,?,?)', (n, source, state, checked or now()[:10], note))

    def coverage(self, n):
        mem = self.members(n)
        q = ','.join('?' * len(mem))
        best = {}
        rank = ['found', 'withheld', 'not_disclosed', 'unresolved', 'searched_none', 'history_unavailable', 'unavailable', 'not_searched']
        for r in self.db.execute(f'SELECT * FROM coverage WHERE entity IN ({q})', mem):
            cur = best.get(r['source'])
            if not cur or rank.index(r['state']) < rank.index(cur['state']):
                best[r['source']] = dict(r)
        return best

    # ---------- queue ----------
    def enqueue(self, n, source):
        self.db.execute("INSERT OR IGNORE INTO job (entity, source) VALUES (?, ?)", (self.canonical(n), source))

    def next_jobs(self, source, limit):
        return [dict(r) for r in self.db.execute(
            "SELECT * FROM job WHERE source=? AND status IN ('queued','retry') AND (next_at IS NULL OR next_at<=?) LIMIT ?", (source, now(), limit))]

    def finish_job(self, n, source, ok, error=None, retry_at=None):
        if ok:
            self.db.execute("UPDATE job SET status='done', attempts=attempts+1, last_error=NULL WHERE entity=? AND source=?", (n, source))
        else:
            self.db.execute("UPDATE job SET status=?, attempts=attempts+1, last_error=?, next_at=? WHERE entity=? AND source=?",
                            ('retry' if retry_at else 'failed', error, retry_at, n, source))

    # ---------- http cache ----------
    def cache_get(self, url, max_age_days):
        r = self.db.execute('SELECT * FROM http_cache WHERE url=?', (url,)).fetchone()
        if not r:
            return None
        age = dt.datetime.now(dt.timezone.utc) - dt.datetime.strptime(r['fetched'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=dt.timezone.utc)
        return (r['status'], r['body']) if age.days < max_age_days else None

    def cache_put(self, url, status, body):
        self.db.execute('INSERT OR REPLACE INTO http_cache VALUES (?,?,?,?)', (url, body, status, now()))

    def backup(self, folder, keep=3):
        """Consistent copy of the store (SQLite backup API); keeps the newest `keep` copies."""
        import glob, os
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, 'tpc-' + now().replace(':', '').replace('-', '')[:13] + '.sqlite')
        dst = sqlite3.connect(path)
        self.db.commit()
        self.db.backup(dst)
        dst.close()
        for old in sorted(glob.glob(os.path.join(folder, 'tpc-*.sqlite')))[:-keep]:
            os.remove(old)
        return path

    def commit(self):
        self.db.commit()
