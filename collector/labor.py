"""Charges that an employer broke the labor law on unions and organizing, last 5 years and this one (no key needed).

    python collector/labor.py <nat> --cache <cache>

Runs after truck.py and before families.py. Writes
  <nat>/lb/<FIPS>.json           one row per charge against an employer in the county
  <nat>/c/<FIPS>.json            adds counts
  <cache>/labor_rows.json.gz     the same rows for the company pages

Source: the National Labor Relations Board (NLRB). collector/labor_pull.py reads its public data search a month at a time and keeps only the
fields used here; this reads those months from data/labor (kept in the repository) and <cache>/labor (newer copies win).

A charge is a claim anyone can file. How it ended comes from the board's own "reason closed". The board gives a town, not a county: the county
is the one the town's middle point is in (Census gazetteer), so a town in two counties counts in one.
"""
import csv, gzip, hashlib, io, json, os, re, sys, unicodedata, zipfile
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_owners  # noqa: E402
import national as N  # noqa: E402
import osha as O  # noqa: E402

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'labor')
# How the board says a charge ended -> what the page says. R: the workers got something, or an order was carried out. N: closed without that.
END = {'withdrawal adjusted': 'R', 'dismissal adjusted': 'R', 'informal settlement': 'R', 'formal settlement': 'R', 'compliance w/bo': 'R', 'compliance w/cj': 'R', 'compliance w/ct': 'R', 'compliance w/ct.': 'R',
       'partial compliance w/bo': 'R', 'partial compliance w/ct': 'R', 'withdrawal non-adjusted': 'N', 'dismissal non-adjusted': 'N', 'non-compliance w/bo': 'X', 'non-compliance w/ct': 'X'}
FIRE = re.compile(r'discharg|retaliat|disciplin|discriminat|refusal to hire|lay-?off|changes? in terms', re.I)
COLS = ['id', 'date', 'name', 'city', 'open', 'end', 'reason', 'closed', 'workers', 'claims']
ALL_COLS = ['id', 'date', 'viol', 'name', 'state', 'fips', 'city', 'open', 'end', 'reason', 'closed', 'workers', 'claims', 'remedy', 'fired', 'refuse']
COUNTS = ('labor_total', 'labor_open', 'labor_remedy', 'labor_fired', 'labor_refuse', 'labor_private')

# Towns the gazetteer can't place: its middle point is in the water, the census uses another name, a neighborhood is used as the town, or a small place shares a city's name.
BY_HAND = {'06075': 'San Francisco', '06081': 'South San Francisco', '06037': 'Burbank, Valencia, Wilmington, Sylmar, Sun Valley, Van Nuys, North Hollywood, Northridge, San Pedro, Canoga Park, Chatsworth, Pacoima', '06053': 'Monterey',
           '25025': 'Boston, Dorchester, Roxbury, Jamaica Plain, South Boston, East Boston, Brighton, Allston', '15003': 'Honolulu', '15001': 'Kailua Kona', '51107': 'Dulles', '51087': 'Henrico', '21067': 'Lexington', '21111': 'Louisville',
           '16001': 'Boise', '13021': 'Macon', '23005': 'Portland', '48201': 'Cypress', '72021': 'Bayamon', '78010': 'Christiansted, Kingshill, St Croix', '78030': 'St Thomas, Charlotte Amalie',
           '36081': 'Jamaica, Flushing, Maspeth, Long Island City, College Point, Far Rockaway, Astoria, Corona, Elmhurst, Queens, Woodside, Forest Hills', '36061': 'New York, Manhattan', '36047': 'Brooklyn', '36005': 'Bronx', '36085': 'Staten Island'}


def town(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode()
    s = re.sub(r'\bsaint\b', 'st', re.sub(r'\bst\.', 'st', (s or '').lower()))
    return re.sub(r'[^a-z]', '', s)


KINDS = re.compile(r' (city|town|village|borough|CDP|municipality|township|city and borough|urban county|metro(politan)? government|consolidated government|unified government|zona urbana|comunidad|plantation|gore|grant|location|purchase)( \(balance\))?$')


def towns(paths, areas, cty):
    """{(state, town): FIPS}, from gazetteer files in order (places, then county subdivisions). A name twice in a state and in two counties is left out."""
    out = {}
    for p in paths:
        seen = defaultdict(set)
        with zipfile.ZipFile(p) as z, z.open(z.namelist()[0]) as fh:
            t = io.TextIOWrapper(fh, encoding='utf-8-sig')
            sep = '|' if '|' in (h := t.readline()) else '\t'
            h = [x.strip() for x in h.split(sep)]
            for r in csv.reader(t, delimiter=sep, quoting=csv.QUOTE_NONE):
                o = dict(zip(h, (x.strip() for x in r)))
                k = o['USPS'], town(re.sub(r'[-/].*', '', KINDS.sub('', o['NAME'])) if 'government' in o['NAME'] or 'balance' in o['NAME'] else KINDS.sub('', o['NAME']))
                if k in out:
                    continue
                for f in areas.containing(float(o['INTPTLONG']), float(o['INTPTLAT'])):
                    if f in cty and cty[f]['state'] == o['USPS']:
                        seen[k].add(f)
        out.update({k: min(v) for k, v in seen.items() if len(v) == 1})

    for f, names in BY_HAND.items():
        out.update({(cty[f]['state'], town(n)): f for n in names.split(', ') if f in cty})
    return out


def months(cache):
    """[(path, content)] of the newest copy of each month."""
    got = {}
    for d in (HERE, os.path.join(cache, 'labor')):
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else ():
            if f.endswith('.json.gz'):
                with gzip.open(os.path.join(d, f), 'rt', encoding='utf-8') as fh:
                    o = json.load(fh)
                if f not in got or o['read'] >= got[f]['read']:
                    got[f] = o
    return got


def build(rows, at):
    """rows: dicts of labor_pull.COLS; at: (state, town) -> FIPS or None. -> (rows by county, company rows, counts, stats)"""
    st, listed, out, counts = defaultdict(int), defaultdict(list), [], {}
    for r in rows:
        f, name = at.get((r['state'], town(r['city']))), r['name'] and epa_owners.company_name(r['name'])
        op, end = int(r['status'].lower().startswith('open')), END.get(r['reason'].lower().strip()) if r['reason'] else None
        fired, refuse = int(any(c.startswith('8(a)(3)') or FIRE.search(c) for c in r['claims'])), int(any(c.startswith('8(a)(5)') for c in r['claims']))
        x = {'id': r['case'], 'date': r['filed'], 'name': name, 'state': r['state'], 'fips': f, 'city': r['city'], 'open': op, 'end': end, 'reason': r['reason'] or None, 'closed': r['closed'] or None, 'workers': r['workers'],
             'claims': [c for c in r['claims'] if c.startswith('8(a)')], 'remedy': int(end == 'R'), 'fired': fired, 'refuse': refuse, 'viol': int(end in ('R', 'X'))}
        st['charges'] += 1
        st['open'] += op
        st['remedy'] += x['remedy']
        st['withheld'] += not name
        st['other_end'] += bool(r['reason'] and not end)
        if name:
            out.append([x[k] for k in ALL_COLS])
        if not f:
            st['no_county'] += 1
            continue
        c = counts.setdefault(f, dict.fromkeys(COUNTS, 0))
        for k, v in (('total', 1), ('open', op), ('remedy', x['remedy']), ('fired', fired), ('refuse', refuse), ('private', not name)):
            c['labor_' + k] += int(v)
        listed[f].append([x[k] for k in COLS])
    for v in listed.values():
        v.sort(key=lambda r: (r[1], r[0]), reverse=True)
    st.update(listed=sum(map(len, listed.values())), company_rows=len(out), counties=len(counts))
    return dict(listed), out, counts, dict(st)


def fresh(cache, age):
    import coal_permits
    yr = int(N.TODAY[:4])
    got = months(cache)
    want = {f'{y}-{m:02d}.json.gz' for y in range(yr - 5, yr + 1) for m in range(1, 13) if f'{y}-{m:02d}' < N.TODAY[:7]}
    if want - set(got):
        raise RuntimeError(f'{len(want - set(got))} months of labor charges are missing')
    _, cty, _ = O.places(cache)
    paths = [N.first_available(k, [yr, yr - 1, yr - 2], cache, 60)[0] for k in ('gaz_place', 'gaz_cousub')]
    at = towns(paths, coal_permits.county_areas(cache, [yr, yr - 1, yr - 2]), cty)
    rows = [dict(zip(o['cols'], r)) for f, o in sorted(got.items()) if f in want or f[:7] == N.TODAY[:7] for r in o['rows']]
    listed, out, counts, st = build(rows, at)
    st.update(first=str(yr - 5), as_of=max(r['filed'] for r in rows), read=max(o['read'] for o in got.values()))
    if st['charges'] < 60000 or st['no_county'] > st['charges'] * 0.12:
        raise RuntimeError(f'the labor charges look incomplete: {st}')
    raw = json.dumps(sorted((f, o['read'], len(o['rows'])) for f, o in got.items())).encode()
    src = {'nlrb': {'title': N.SOURCES['nlrb'][0], 'url': N.SOURCES['nlrb'][1], 'file': 'data/labor', 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(), 'pulled': st['read'], 'raw_published': False}}
    return listed, out, counts, st, src, []


def main(argv):
    cache = argv[argv.index('--cache') + 1]
    listed, out, counts, st, src, _ = O.fresh_or_last(fresh, cache, 'labor', ALL_COLS, COLS)
    size = O.publish(argv[1], cache, 'labor', 'lb', listed, out, counts, COLS, ALL_COLS, {'labor_total': 0}, src, st,
                     f'Unfair labor practice charges against employers filed with the National Labor Relations Board since {st["first"]}, one row per case number. A charge is a claim, not a finding. Employers are named only when the name is '
                     'plainly a company. The people and lawyers in a case are never kept. The county is the one the middle of the town is in.')
    N.log('Labor charges:', st, f'{size / 1e6:.2f} MB')


if __name__ == '__main__':
    main(sys.argv)
