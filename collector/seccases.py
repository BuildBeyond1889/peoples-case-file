"""SEC cases that name a company: litigation releases and administrative proceedings, last 10 years.

    python collector/seccases.py <nat> --cache <cache> --sec <folder with cases.json.gz>

Runs after the SEC data is fetched and before families.py. Writes
  <cache>/seccase_rows.json.gz   one row per case and company, for the company pages
and a note in meta.json. Source: the SEC's own two lists, reduced on Lu's PC by home/sec_cases.py (sec-data branch) to the companies in them.
The lists give no address, so a case only goes on a page that is the company's name alone. They don't say how a case ended either.
An administrative proceeding usually has several releases under one file number: that is one case, with its newest release linked.
"""
import gzip, hashlib, json, os, re, sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_owners  # noqa: E402
import goods  # noqa: E402
import national as N  # noqa: E402
import osha as O  # noqa: E402

COLS = ['id', 'date', 'kind', 'name', 'file', 'releases', 'url']      # kind: L in court, A the SEC's own proceeding
ALL_COLS = COLS + ['state', 'fips', 'viol', 'cases', 'court', 'admin']


def cases(rs):
    """One company's releases -> [(first file number, {release: row})]. Releases that share a file number are one case, also when one lists several."""
    out = []
    for r in rs:
        nos = set(re.findall(r'\d+-\d+', re.sub(r'\s*-\s*', '-', r['file'] or ''))) or {r['release']}
        same = [c for c in out if c[0] & nos]
        out = [c for c in out if not c[0] & nos] + [(nos.union(*(c[0] for c in same)), {k: v for c in same for k, v in c[1].items()} | {r['release']: r})]
    return [(min(c[0]), c[1]) for c in out]


def build(rows):
    """rows: dicts of home/sec_cases.py's columns. -> (company rows, stats)"""
    st, by = defaultdict(int), {}
    for r in rows:
        if not goods.FIRST <= r['date'] <= N.TODAY:
            continue
        st['releases'] += 1
        ok = {n for v in r['names'] if (n := epa_owners.company_name(v)) == v}
        st['named'] += bool(ok)
        for n in ok:
            by.setdefault((r['kind'], n), []).append(r)
    out = []
    for kind, file, n, v in sorted(((k, *c) for (k, n), rs in by.items() for c in ((f, n, v) for f, v in cases(rs))), key=lambda x: x[:3]):
        r = max(v.values(), key=lambda r: (r['date'], r['release']))
        x = dict(id=f"{kind}{file}", date=r['date'], kind=kind, name=n, file=file, releases=len(v), url=r['url'], state='', fips=None, viol=1, cases=1, court=int(kind == 'L'), admin=int(kind == 'A'))
        out.append([x[k] for k in ALL_COLS])
    st.update(company_rows=len(out), listed=0)
    return out, dict(st)


SEC = ''


def fresh(cache, age):
    with open(os.path.join(SEC, 'cases.json.gz'), 'rb') as fh:
        blob = fh.read()
    d = json.loads(gzip.decompress(blob))
    out, st = build(dict(zip(d['cols'], r)) for r in d['rows'])
    st.update(first=max(d['from'], goods.FIRST)[:4], as_of=max(r[1] for r in out))
    if st['releases'] < 7000 or st['named'] < st['releases'] * 0.2:
        raise RuntimeError(f'the SEC case lists look incomplete: {st}')
    note = {'file': 'cases.json.gz', 'bytes': len(blob), 'sha256': hashlib.sha256(blob).hexdigest(), 'pulled': d['made'], 'raw_published': False}
    return {}, out, {}, st, {k: dict(note, title=N.SOURCES[k][0], url=N.SOURCES[k][1]) for k in ('seccase_l', 'seccase_a')}, []


def main(argv):
    global SEC
    cache, SEC = argv[argv.index('--cache') + 1], argv[argv.index('--sec') + 1]
    listed, out, counts, st, src, _ = O.fresh_or_last(fresh, cache, 'seccase', ALL_COLS, COLS)
    O.publish(argv[1], cache, 'seccase', 'sc', listed, out, counts, COLS, ALL_COLS, {'seccase_total': 0}, src, st,
              'Companies named in the SEC’s lists of litigation releases and administrative proceedings, last 10 years. The lists give no address and no outcome. Shown only on pages that are the company’s name alone.')
    N.log('SEC cases:', st)


if __name__ == '__main__':
    main(sys.argv)
