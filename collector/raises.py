"""Private fundraising: money companies raised without a public offering (SEC Form D), last 3 years.

    python collector/raises.py <nat> --cache <cache> --sec <folder with formd.json.gz>

Runs after the SEC data is fetched and before families.py. Writes
  <nat>/fr/<FIPS>.json         one row per offering by a company in the county (the 500 that raised the most)
  <nat>/c/<FIPS>.json          adds counts
  <cache>/raise_rows.json.gz   the same offerings, plus those abroad or without a county, for the company pages

Source: the SEC's quarterly Form D files, reduced on Lu's PC by home/form_d.py (sec-data branch), which never opens the tables with people in
them. Amounts are what the company told the SEC; nobody checks them. Funds that pool investors' money are kept only from $25 million up.
"""
import gzip, hashlib, json, os, re, sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_owners  # noqa: E402
import national as N  # noqa: E402
import osha as O  # noqa: E402

MOST, FUND = 500, 25_000_000
KIN = re.compile(r'\b(family|irrevocable|revocable|living trust|estate of|ira|401k)\b', re.I)
COLS = ['id', 'date', 'name', 'city', 'group', 'fund', 'offered', 'sold', 'investors', 'nonacc', 'insiders', 'last']       # offered: null = no limit set; insiders: dollars set aside for officers, directors or promoters
ALL_COLS = COLS + ['state', 'fips', 'viol', 'raises', 'cik']
COUNTS = ('raise_total', 'raise_sold', 'raise_funds', 'raise_companies', 'raise_private')


def named(v):
    """The issuer's name if it is plainly a company's and not a family's, else None."""
    return None if KIN.search(v) else epa_owners.company_name(N.clean(v))


ODD = 100_000_000_000        # nobody has raised this much privately in one offering: listed as filed, never added up


def build(rows, zips, cty):
    """rows: dicts of home/form_d.py's columns. -> (rows by county, company rows, counts, stats)"""
    st, listed, out, counts, memo = defaultdict(int), defaultdict(list), [], {}, {}
    nm = lambda v: memo[v] if v in memo else memo.setdefault(v, named(v))  # noqa: E731
    for r in rows:
        fund = r['group'] == 'Pooled Investment Fund'
        if fund and r['sold'] < FUND:
            st['small_funds'] += 1
            continue
        name, state = nm(r['name'] or ''), r['state'] if r['state'] in STATES else ''
        f = zips.get(r['zip']) if state else None
        f = f if f and cty[f]['state'] == state else None
        city = re.sub(r'\s+', ' ', r['city'] or '').strip().title()
        x = dict(id=r['acc'] if name else None, date=r['first'], name=name, city=city if name and O.CITY.fullmatch(city) else None, group=r['group'] or None, fund=r['fund'] or None, offered=r['offered'], sold=r['sold'], investors=r['investors'], nonacc=r['nonacc'],
                 insiders=r['insiders'], last=r['last'], state=state, fips=f, viol=0, raises=1, cik=(r['cik'] or '').lstrip('0'))
        st['raises'] += 1
        st['funds'] += fund
        # Totals are companies' own money only: an open-ended fund reports everything it has sold since it began.
        real = 0 if fund or r['sold'] >= ODD else r['sold']
        st['sold'] += real
        st['odd'] += not fund and r['sold'] >= ODD
        st['withheld'] += not name
        st['no_county'] += not f
        if name:
            out.append([x[k] for k in ALL_COLS])
        if f:
            c = counts.setdefault(f, dict.fromkeys(COUNTS, 0))
            for k, v in (('total', 1), ('sold', real), ('funds', fund), ('companies', not fund), ('private', not name)):
                c['raise_' + k] += int(v)
            if name:
                listed[f].append([x[k] for k in COLS])
    i = COLS.index('sold')
    for f, v in listed.items():
        v.sort(key=lambda r: (-r[i], r[1], r[0]))
        del v[MOST:]
    st.update(listed=sum(map(len, listed.values())), company_rows=len(out), counties=len(counts))
    return dict(listed), out, counts, dict(st)


STATES = set('AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY PR'.split())


def fresh(cache, age):
    path = os.path.join(SEC, 'formd.json.gz')
    with open(path, 'rb') as fh:
        blob = fh.read()
    d = json.loads(gzip.decompress(blob))
    zips, cty, _ = O.places(cache)
    listed, out, counts, st = build((dict(zip(d['cols'], r)) for r in d['rows']), zips, cty)
    st.update(first=d['from'], to=d['to'], as_of=max(r[COLS.index('last')] for r in out))
    if st['raises'] < 40_000 or st['no_county'] > st['raises'] * 0.15:
        raise RuntimeError(f'the Form D file looks incomplete: {st}')
    src = {'sec_formd': {'title': N.SOURCES['sec_formd'][0], 'url': N.SOURCES['sec_formd'][1], 'file': 'formd.json.gz', 'bytes': len(blob), 'sha256': hashlib.sha256(blob).hexdigest(), 'pulled': d['made'], 'raw_published': False}}
    return listed, out, counts, st, src, []


SEC = ''


def main(argv):
    global SEC
    cache, SEC = argv[argv.index('--cache') + 1], argv[argv.index('--sec') + 1]
    listed, out, counts, st, src, _ = O.fresh_or_last(fresh, cache, 'raise', ALL_COLS, COLS)
    size = O.publish(argv[1], cache, 'raise', 'fr', listed, out, counts, COLS, ALL_COLS, {'raise_total': 0}, src, st,
                     f'One row per offering reported on Form D since {st["first"]}, in the county of the company’s ZIP code, with the figures of its newest filing. Funds that pool investors’ money are left out below $25 million. At most {MOST} per county are listed. '
                     'Companies are named only when the name is plainly a company.')
    N.log('Private fundraising:', st, f'{size / 1e6:.1f} MB')


if __name__ == '__main__':
    main(sys.argv)
