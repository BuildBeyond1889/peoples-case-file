"""US state business registries: a separate lookup index (states_index.sqlite), like the UK index.

Not canonical: about 10M state entities would swamp the World Tree. The crawler and investigators look a company
up here; an entity is promoted into tpc.sqlite only when it is linked to something under investigation.

Kept: registry number, name, entity type, status, formation date, dissolution date, formation jurisdiction,
principal city and state, NAICS. Not kept: officers, registered agents, people's names or addresses, and owner
demographic flags. A state number is an identifier only inside its own state ("REG:US-CO" etc.).
"""
import csv
import re
import hashlib
import os
import sqlite3
import time

from . import normalize as N

SCHEMA = """
CREATE TABLE IF NOT EXISTS state_entity (
  state TEXT, number TEXT, name TEXT, legal TEXT, core TEXT, type TEXT, status TEXT, formed TEXT, dissolved TEXT,
  formed_in TEXT, city TEXT, pstate TEXT, naics TEXT, dataset TEXT, last_seen TEXT, PRIMARY KEY (state, number));
CREATE INDEX IF NOT EXISTS se_legal ON state_entity(legal);
CREATE INDEX IF NOT EXISTS se_core ON state_entity(core);
CREATE TABLE IF NOT EXISTS state_import (state TEXT, dataset TEXT, file TEXT, sha256 TEXT, rows INTEGER, entities INTEGER,
  started TEXT, finished TEXT, PRIMARY KEY (state, dataset, sha256));
"""


def _iso(d):
    d = (d or '').strip()
    if not d:
        return None
    if len(d) >= 10 and d[4] == '-' and d[7] == '-':
        return d[:10]
    if len(d) >= 10 and d[2] == '/' and d[5] == '/':
        return f'{d[6:10]}-{d[:2]}-{d[3:5]}'
    if len(d) == 8 and d.isdigit():
        return f'{d[:4]}-{d[4:6]}-{d[6:]}'
    return None


def _g(r, *ks):
    for k in ks:
        v = (r.get(k) or '').strip()
        if v:
            return v
    return None


def _jur(v):
    j = N.jurisdiction(v) if v else None
    return j or (v.strip() if v else None)


def norm_header(k):
    return re.sub(r'[^a-z0-9]+', '_', (k or '').strip().lower()).strip('_')


# state code -> (portal, dataset id, row (normalized headers) -> entity dict)
DATASETS = {
    'CO': ('data.colorado.gov', '4ykn-tg5h', lambda r: dict(
        number=_g(r, 'entityid'), name=_g(r, 'entityname'), type=_g(r, 'entitytype'), status=_g(r, 'entitystatus'),
        formed=_iso(_g(r, 'entityformdate')), formed_in=_jur(_g(r, 'jurisdictonofformation')),
        city=_g(r, 'principalcity'), pstate=_g(r, 'principalstate'))),
    'NY': ('data.ny.gov', 'n9v6-gdp6', lambda r: dict(
        number=_g(r, 'dos_id'), name=_g(r, 'current_entity_name'), type=_g(r, 'entity_type'), status='Active',
        formed=_iso(_g(r, 'initial_dos_filing_date')), formed_in=_jur(_g(r, 'jurisdiction')))),
    'OR': ('data.oregon.gov', 'tckn-sxa6', lambda r: dict(
        number=_g(r, 'registry_number'), name=_g(r, 'business_name'), type=_g(r, 'entity_type'), status='Active',
        formed=_iso(_g(r, 'registry_date')), formed_in=_jur(_g(r, 'jurisdiction')))),
    'CT': ('data.ct.gov', 'n7gp-d28j', lambda r: dict(
        number=_g(r, 'accountnumber', 'id'), name=_g(r, 'name'), type=_g(r, 'business_type'), status=_g(r, 'status'),
        formed=_iso(_g(r, 'date_registration')), dissolved=_iso(_g(r, 'dissolution_date')),
        formed_in=_jur(_g(r, 'state_or_territory_formation', 'country_formation')),
        city=_g(r, 'business_city'), pstate=_g(r, 'business_state'), naics=_g(r, 'naics_code'))),
    'TX': ('data.texas.gov', '9cir-efmm', lambda r: dict(
        number=_g(r, 'taxpayer_number'), name=_g(r, 'taxpayer_name'), type=_g(r, 'taxpayer_organizational_type'),
        status=_g(r, 'sos_status_code') or 'Active franchise taxpayer', formed=_iso(_g(r, 'sos_charter_date')),
        city=_g(r, 'taxpayer_city'), pstate=_g(r, 'taxpayer_state'), naics=_g(r, 'naics_code'))),
}
URL = {s: f'https://{d[0]}/d/{d[1]}' for s, d in DATASETS.items()}


def download(state, folder, log=print, page=50000, opener=None):
    """Page through the portal's API ($order=:id) so a dropped connection costs one page, not the whole file.
    Resumes from the pages already on disk."""
    import urllib.request
    portal, ds, _ = DATASETS[state]
    opener = opener or urllib.request.urlopen
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, f'{ds}.csv')
    if os.path.exists(out):
        return out
    pages = os.path.join(folder, 'pages'); os.makedirs(pages, exist_ok=True)
    i = 0
    while True:
        pf = os.path.join(pages, f'{i:05d}.csv')
        if not os.path.exists(pf):
            url = f'https://{portal}/resource/{ds}.csv?$limit={page}&$offset={i * page}&$order=:id'
            for attempt in range(6):
                try:
                    with opener(urllib.request.Request(url, headers={'User-Agent': 'PeoplesCase research'}), timeout=300) as r:
                        body = r.read()
                    break
                except Exception as e:
                    log(f'{state} page {i}: {type(e).__name__}, retry {attempt + 1}')
                    time.sleep(10 * (attempt + 1))
            else:
                raise RuntimeError(f'{state}: page {i} failed 6 times')
            open(pf + '.part', 'wb').write(body); os.replace(pf + '.part', pf)
        n = sum(1 for _ in open(pf, encoding='utf-8', errors='replace')) - 1
        if i % 20 == 0:
            log(f'{state}: page {i} ({n} rows)')
        if n < page:
            break
        i += 1
    with open(out + '.part', 'w', encoding='utf-8', newline='') as w:
        for j in range(i + 1):
            with open(os.path.join(pages, f'{j:05d}.csv'), encoding='utf-8', errors='replace') as f:
                head = f.readline()
                if j == 0:
                    w.write(head)
                for line in f:
                    w.write(line)
    os.replace(out + '.part', out)
    log(f'{state}: downloaded {i + 1} pages')
    return out


def _sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


class StateIndex:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=120)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.executescript(SCHEMA)

    def import_csv(self, state, path, snapshot, log=print, batch=50000):
        _, dataset, fn = DATASETS[state]
        sha = _sha(path)
        if self.db.execute('SELECT 1 FROM state_import WHERE state=? AND dataset=? AND sha256=? AND finished IS NOT NULL',
                           (state, dataset, sha)).fetchone():
            log(f'{state}: {os.path.basename(path)} already imported')
            return 0
        t0, rows, ents, buf = time.time(), 0, set(), []
        sql = ('INSERT INTO state_entity VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(state, number) DO UPDATE SET '
               'name=excluded.name, legal=excluded.legal, core=excluded.core, type=COALESCE(excluded.type, type), '
               'status=COALESCE(excluded.status, status), formed=COALESCE(excluded.formed, formed), '
               'dissolved=COALESCE(excluded.dissolved, dissolved), formed_in=COALESCE(excluded.formed_in, formed_in), '
               'city=COALESCE(excluded.city, city), pstate=COALESCE(excluded.pstate, pstate), naics=COALESCE(excluded.naics, naics), '
               'dataset=excluded.dataset, last_seen=excluded.last_seen')

        def flush():
            with self.db:
                self.db.executemany(sql, buf)
            buf.clear()

        with open(path, encoding='utf-8', errors='replace', newline='') as f:
            for r in csv.DictReader(f):
                rows += 1
                e = fn({norm_header(k): v for k, v in r.items() if k})
                if not e or not e.get('number') or not e.get('name'):
                    continue
                num = e['number'].strip().upper()
                if num in ents:
                    continue                       # Oregon lists one row per associated name: keep the entity once
                ents.add(num)
                buf.append((state, num, e['name'], N.legal_key(e['name']), N.core_key(e['name']), e.get('type'), e.get('status'),
                            e.get('formed'), e.get('dissolved'), e.get('formed_in'), (e.get('city') or '').title() or None,
                            e.get('pstate'), e.get('naics'), dataset, snapshot))
                if len(buf) >= batch:
                    flush()
        flush()
        if rows and not ents:
            raise RuntimeError(f'{state}: {rows} rows but no entity matched the column map; headers changed?')
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO state_import VALUES (?,?,?,?,?,?,?,?)',
                            (state, dataset, os.path.basename(path), sha, rows, len(ents), snapshot, time.strftime('%Y-%m-%dT%H:%M:%S')))
        log(f'{state}: {rows} rows, {len(ents)} entities in {round(time.time() - t0)}s')
        return len(ents)

    def by_name(self, name, state=None):
        q, a = 'SELECT * FROM state_entity WHERE legal=?', [N.legal_key(name)]
        if state:
            q += ' AND state=?'; a.append(state)
        return [dict(r) for r in self.db.execute(q, a)]

    def by_number(self, state, number):
        r = self.db.execute('SELECT * FROM state_entity WHERE state=? AND number=?', (state, (number or '').strip().upper())).fetchone()
        return dict(r) if r else None

    def stats(self):
        return {'by_state': {r[0]: {'entities': r[1], 'active': r[2]} for r in self.db.execute(
                    "SELECT state, COUNT(*), SUM(CASE WHEN status LIKE 'Active%' OR status LIKE 'Good%' OR status='A' THEN 1 ELSE 0 END) FROM state_entity GROUP BY 1")},
                'imports': [dict(r) for r in self.db.execute('SELECT * FROM state_import')]}
