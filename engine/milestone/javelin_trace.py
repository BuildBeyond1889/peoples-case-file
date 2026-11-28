"""Print every relationship on the Javelin chain with its sources, dates, bands and evidence (read-only)."""
import json
import sqlite3

db = sqlite3.connect('file:D:/pcf-data/engine/tpc.sqlite?mode=ro', uri=True, timeout=300)
db.row_factory = sqlite3.Row


def canon(n):
    while True:
        r = db.execute('SELECT merged_into FROM entity WHERE n=?', (n,)).fetchone()
        if not r or r[0] is None:
            return n
        n = r[0]


def members(n):
    out, todo = {n}, [n]
    while todo:
        x = todo.pop()
        for (m,) in db.execute('SELECT n FROM entity WHERE merged_into=?', (x,)):
            if m not in out:
                out.add(m); todo.append(m)
    return out


def by_id(scheme, value):
    r = db.execute('SELECT entity FROM identifier WHERE scheme=? AND value=?', (scheme, value)).fetchone()
    return canon(r[0]) if r else None


def name(n):
    return db.execute('SELECT name FROM entity WHERE n=?', (canon(n),)).fetchone()[0]


def ids(n):
    q = ','.join('?' * len(members(n)))
    return sorted({f"{r[0]} {r[1]}" for r in db.execute(f'SELECT scheme, value FROM identifier WHERE entity IN ({q})', list(members(n)))})


CHAIN = [('MSHA_CONTROLLER', '0178863'), ('UK_CH', '09489516'), ('UK_CH', '09626341'), ('UK_CH', 'OC400202'), ('MSHA_OPERATOR', '0190634')]
seen = set()
for scheme, value in CHAIN:
    n = by_id(scheme, value)
    print(f'\n=== {scheme} {value} -> TPC-{n:08d} {name(n)}  ids: {ids(n)}')
    q = ','.join('?' * len(members(n)))
    rows = db.execute(f'SELECT * FROM relationship WHERE subject IN ({q}) AND type IN '
                      "('significant_control_by','subsidiary_of','controlled_by','direct_parent_is','ultimate_parent_is') ORDER BY type, start",
                      list(members(n))).fetchall()
    for r in rows:
        if r['id'] in seen:
            continue
        seen.add(r['id'])
        nat = json.loads(r['natures']) if r['natures'] else None
        print(f"  {r['type']:24} -> {name(r['object'])[:50]:50} [{r['start'] or '?'} .. {r['end'] or 'present?'}] "
              f"{r['source']:12} {r['verification']:15} {r['control'] or ''} {nat or ''} {r['status'] or ''}")
        print(f"      evidence: {r['evidence']}")
print('\n=== merge audit')
for r in db.execute("SELECT * FROM audit WHERE action IN ('merge','repair') ORDER BY rowid DESC LIMIT 6"):
    print(' ', dict(r))
