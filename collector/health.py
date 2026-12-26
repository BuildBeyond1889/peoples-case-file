"""Hospitals, home health agencies and hospices: who owns and runs them, ratings and penalties (Medicare's open data; no key needed).

    python collector/health.py <nat> --cache <cache> [--drop-raw]

Runs after labor.py and before families.py. Writes
  <nat>/hs/<FIPS>.json            every hospital, home health agency and hospice enrolled in Medicare in the county, with the companies listed for it
  <nat>/c/<FIPS>.json             adds counts
  <cache>/health_rows.json.gz     one row per provider and company, for the company pages

The ownership files are what the providers themselves report to Medicare; roles as in homes.py: STAKE roles own, run or control one, the others
(officers, lenders, 'other') don't. Branches and hospital units aren't listed apart from their main location.
People: most owner rows are individuals. They are only counted, never named, and so is an organization whose name isn't plainly a company. The
address, NPI and officer columns are never kept. The county is estimated from the ZIP code, as for OSHA.
Ratings: Medicare's 1 to 5 stars (hospitals overall; home health, quality of patient care). 'cut': Medicare is paying the hospital less this year
because it ranks among the worst quarter for infections and injuries caught there (HAC program). 'warn': notices for not posting prices.
"""
import csv, json, os, re, sys, urllib.request
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_companies as EC  # noqa: E402
import epa_owners  # noqa: E402
import homes as H  # noqa: E402
import national as N  # noqa: E402
import osha as O  # noqa: E402

LIST = 'https://data.cms.gov/data.json'
KIND = {'H': 'Hospital', 'A': 'Home Health Agency', 'S': 'Hospice'}
MAIN = {'hc_own_' + k.lower(): (k, f'{t} All Owners') for k, t in KIND.items()} | {'hc_enr_' + k.lower(): (k, f'{t} Enrollments') for k, t in KIND.items()}
PRICE = 'Hospital Price Transparency Enforcement Activities and Outcomes'
RATE = {'hc_rate_h': 'xubh-q36u', 'hc_rate_a': '6jpm-sxkc', 'hc_hac': 'yq43-i98g'}
ROLES = dict(H.ROLES, **{'5% OR GREATER INDIRECT OWNERSHIP INTEREST': 'I'})
FLAG = {'PRIVATE EQUITY COMPANY - OWNER': 'E', 'REIT - OWNER': 'R', 'INVESTMENT FIRM - OWNER': 'V', 'CHAIN HOME OFFICE - OWNER': 'C'}
COLS = ['id', 'kind', 'place', 'name', 'city', 'type', 'rating', 'cut', 'warn', 'pe', 'people', 'unnamed', 'owners']      # owners: [[company, roles, percent, since, flags], ...]
ALL_COLS = ['id', 'date', 'kind', 'place', 'name', 'roles', 'pct', 'since', 'stake', 'flags', 'type', 'rating', 'cut', 'warn', 'city', 'fips', 'state', 'viol', 'hospitals', 'agencies', 'hospices', 'low', 'cuts', 'warns']
COUNTS = ('health_total', 'health_hosp', 'health_home', 'health_hospice', 'health_low', 'health_cut', 'health_warn', 'health_pe', 'health_profit')


def day(v):
    m = re.search(r'(\d\d)/(\d\d)/(\d{4})', v or '')
    return f'{m[3]}-{m[1]}-{m[2]}' if m and '1900' < m[3] else None


def plain(s):
    return ' '.join(re.sub(r'[^A-Z0-9 ]', ' ', (s or '').upper()).split())


def build(files, zips, cty):
    """files: {key: rows}. -> (rows by county, one row per provider and company, counts, stats)"""
    st, memo = defaultdict(int), {}

    def company(v):
        v = N.clean(v) or ''
        if v not in memo:
            memo[v] = epa_owners.company_name(v) if v and '\ufffd' not in v else None
        return memo[v]
    rate = {r['Facility ID']: H.number(r['Hospital overall rating']) for r in files['hc_rate_h']}
    rate.update({r[H.CCN]: H.number(r['Quality of patient care star rating']) for r in files['hc_rate_a']})
    cut = {r['Facility ID'] for r in files['hc_hac'] if r['Payment Reduction'].strip().lower() == 'yes'}
    warn = Counter((plain(r['Hosp_Name']), plain(r['City']), r['State'].strip()) for r in files['hc_price'] if r['Action'].strip() in ('Warning Notice', 'CAP Request', 'Civil Monetary Penalty', 'CMP Notice'))
    st['price_notices'], used = sum(warn.values()), set()
    listed, named, counts = defaultdict(list), [], {}
    for K, title in KIND.items():
        who, people, unnamed = defaultdict(dict), defaultdict(set), defaultdict(set)
        for r in files['hc_own_' + K.lower()]:
            e = r['ENROLLMENT ID']
            if r['TYPE - OWNER'] != 'O':
                people[e].add(r['ASSOCIATE ID - OWNER'])
                continue
            nm = company(r['ORGANIZATION NAME - OWNER'])
            if not nm:
                unnamed[e].add(r['ASSOCIATE ID - OWNER'])
                continue
            role, p = ROLES.get(r['ROLE TEXT - OWNER'].strip().upper(), 'A'), H.number(r['PERCENTAGE OWNERSHIP'])
            x = who[e].setdefault(EC.legal(nm, ()) or nm.lower(), {'name': nm, 'roles': set(), 'pct': None, 'since': None, 'flags': set()})
            x['roles'].add(role)
            x['flags'] |= {v for k, v in FLAG.items() if r[k].strip().upper() == 'Y'}
            if role in H.STAKE:
                x['pct'] = max(x['pct'] or 0, p if p and p <= 100 else 0) or None
                x['since'] = min((d for d in (x['since'], day(r['ASSOCIATION DATE - OWNER'])) if d), default=None)
        for r in sorted(files['hc_enr_' + K.lower()], key=lambda r: (r['CCN'], r['ENROLLMENT ID'])):
            if (r.get('PRACTICE LOCATION TYPE') or '').strip() not in ('', 'MAIN/PRIMARY HOSPITAL LOCATION'):
                st['branches'] += 1
                continue
            e, city, state = r['ENROLLMENT ID'], re.sub(r'\s+', ' ', r['CITY'] or '').strip(), r['STATE'].strip()
            legal, dba = company(r['ORGANIZATION NAME']), N.clean(r['DOING BUSINESS AS NAME'])
            sole = 'SOLE' in (r['ORGANIZATION TYPE STRUCTURE'] or '')
            if sole:
                legal = dba = None
            f = zips.get((r['ZIP CODE'] or '').strip()[:5].zfill(5))
            f = f if f and cty[f]['state'] == state else None
            keys = {(plain(v), plain(city), state) for v in (r['DOING BUSINESS AS NAME'], r['ORGANIZATION NAME']) if v} if K == 'H' else set()
            used |= keys & set(warn)
            own = dict(who[e])
            x = {'id': r['CCN'].strip() or e, 'kind': K, 'place': dba if dba and (company(dba) or H.BUSINESS.search(dba) or K == 'H') else None, 'name': legal, 'city': city if O.CITY.fullmatch(city) else None,
                 'type': 'G' if 'GOV' in (r['ORGANIZATION TYPE STRUCTURE'] or '') else {'P': 'P', 'N': 'N'}.get((r.get('PROPRIETARY_NONPROFIT') or r.get('PROPRIETARY NONPROFIT') or '').strip()),
                 'rating': rate.get(r['CCN'].strip()), 'cut': int(r['CCN'].strip() in cut), 'warn': sum(warn.get(k, 0) for k in keys), 'pe': int(any('E' in o['flags'] for o in own.values())),
                 'people': len(people[e]), 'unnamed': len(unnamed[e]) + (0 if legal else 1), 'owners': []}
            if legal:
                own.setdefault(EC.legal(legal, ()) or legal.lower(), {'name': legal, 'roles': set(), 'pct': None, 'since': None, 'flags': set()})['roles'].add('L')
            low = int((x['rating'] or 9) <= 2)
            for o in sorted(own.values(), key=lambda o: (min(H.ORDER.index(c) for c in o['roles']), o['name'])):
                roles = ''.join(c for c in H.ORDER if c in o['roles'])
                if 'L' not in roles:
                    x['owners'].append([o['name'], roles, o['pct'], o['since'], ''.join(sorted(o['flags']))])
                s = int(bool(o['roles'] & H.STAKE))
                y = dict(x, date='', name=o['name'], roles=roles, pct=o['pct'], since=o['since'], stake=s, flags=''.join(sorted(o['flags'])), fips=f, state=state, viol=int(s and bool(low or x['cut'] or x['warn'])),
                         hospitals=int(s and K == 'H'), agencies=int(s and K == 'A'), hospices=int(s and K == 'S'), low=s and low, cuts=s and x['cut'], warns=s and x['warn'])
                named.append([y[k] for k in ALL_COLS])
            add = dict(zip(COUNTS, (1, K == 'H', K == 'A', K == 'S', low, x['cut'], x['warn'] > 0, x['pe'], x['type'] == 'P')))
            for k, v in add.items():
                st[k[7:]] += int(v)
            st['legal_name_withheld'] += not legal
            if not f:
                st['no_county'] += 1
                continue
            c = counts.setdefault(f, dict.fromkeys(COUNTS, 0))
            for k, v in add.items():
                c[k] += int(v)
            listed[f].append([x[k] for k in COLS])
    st['price_notices_placed'] = sum(warn[k] for k in used)
    i = {k: COLS.index(k) for k in COLS}
    for v in listed.values():
        v.sort(key=lambda r: ('HAS'.index(r[i['kind']]), not r[i['cut']], r[i['rating']] or 9, r[i['place']] or r[i['name']] or ''))
    st.update(listed=sum(map(len, listed.values())), company_rows=len(named), counties=len(counts))
    return dict(listed), named, counts, dict(st)


def address(ask):
    with urllib.request.urlopen(urllib.request.Request(ask, headers={'User-Agent': N.UA}), timeout=120) as r:
        return json.load(r)


def fresh(cache, age):
    paths, src, best = {}, {}, {}
    want = {t: k for k, (_, t) in MAIN.items()} | {PRICE: 'hc_price'}
    for x in address(LIST)['dataset']:                   # one entry per edition: 'Hospital All Owners : 2026-11-12'
        t, _, when = x['title'].partition(' : ')
        if t in want:
            for d in x.get('distribution') or ():
                if d.get('mediaType') == 'text/csv' and d['downloadURL'].startswith('https://data.cms.gov/'):
                    best[want[t]] = max(best.get(want[t], ('', '')), (when, d['downloadURL']))
    for k, i in RATE.items():
        d = address(H.API + i)
        x = d['distribution'][0]
        best[k] = d.get('modified') or '', x.get('downloadURL') or x['data']['downloadURL']
    if len(best) != len(want) + len(RATE) or not all(u.startswith('https://data.cms.gov/') for _, u in best.values()):
        raise RuntimeError('a Medicare file is missing from the list')
    for k, (when, u) in sorted(best.items()):
        paths[k], src[k] = N.download(k, u, cache, age)
        src[k].update(url=N.SOURCES[k][1], api=u, source_modified=when)
    zips, cty, _ = O.places(cache)
    listed, named, counts, st = build({k: list(H.rows(p)) for k, p in paths.items()}, zips, cty)
    if st['hosp'] < 4000 or st['home'] < 7000 or st['hospice'] < 4500 or st['cut'] < 300 or st['no_county'] > 600 or len(named) < 30000:
        raise RuntimeError(f'the hospital files look incomplete: {st}')
    st['as_of'] = max(w for w, _ in best.values())[:10]
    return listed, named, counts, st, src, list(paths.values())


def main(argv):
    cache = argv[argv.index('--cache') + 1]
    listed, named, counts, st, src, raw = O.fresh_or_last(fresh, cache, 'health', ALL_COLS, COLS)
    size = O.publish(argv[1], cache, 'health', 'hs', listed, named, counts, COLS, ALL_COLS, {'health_total': 0}, src, st,
                     'Hospitals, home health agencies and hospices enrolled in Medicare, one row per main location. Companies and their roles are as the providers report them to Medicare. Individuals are counted, never named; '
                     'organizations are named only when the name is plainly a company. County estimated from the ZIP code.')
    if '--drop-raw' in argv:
        for p in raw:
            os.remove(p)
    N.log('Hospitals, home health, hospices:', st, f'{size / 1e6:.1f} MB')


if __name__ == '__main__':
    main(sys.argv)
