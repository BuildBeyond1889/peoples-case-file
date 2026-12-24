"""Nursing homes: who owns and runs them, inspection results and fines (Medicare's open data; no key needed).

    python collector/homes.py <nat> --cache <cache> [--drop-raw]

Runs after wage.py and before families.py. Writes
  <nat>/nh/<FIPS>.json          every active Medicare or Medicaid nursing home in the county, with the companies Medicare lists for it
  <nat>/c/<FIPS>.json           adds counts
  <cache>/care_rows.json.gz     one row per home and company, for the company pages

The ownership file is what the homes themselves report to Medicare. It gives each company a role. STAKE roles own, run or control a home. The others
don't: a lender, a corporate officer, or an 'additional disclosable party' (ADP), which can be a landlord, an accountant or a supplier.

People: more than two thirds of the owner rows are individuals. They are only counted, never named, and so is an organization whose name isn't plainly
a company (family trusts, mostly). A chain that Medicare calls after a listed individual, or whose name
isn't plainly a business's, has no name here. No street addresses or phone numbers.
Fines: every one in Medicare's file, which holds the last three years. Citations: the last YEARS years, by Medicare's letter: G to I is actual harm, J to L immediate jeopardy. Those still in dispute are left out.
Place: the county the file names; where that isn't one county, the one its map point lies in.
"""
import csv, json, os, re, sys, urllib.request
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_companies as EC  # noqa: E402
import epa_owners  # noqa: E402
import national as N  # noqa: E402
import osha as O  # noqa: E402

YEARS = 3
API = 'https://data.cms.gov/provider-data/api/1/metastore/schemas/dataset/items/'
PAGE = 'https://data.cms.gov/provider-data/dataset/'
FILES = {'nh_info': '4pq5-n9py', 'nh_own': 'y2hd-n93e', 'nh_fine': 'g6vv-u9sr', 'nh_cite': 'r5ix-sfxw'}
CCN = 'CMS Certification Number (CCN)'
ROLE = 'Role played by Owner or Manager in Facility'
# L runs it under its own legal name, D direct owner, I indirect owner, P partner, M runs or controls it, T trustee | C officer or director, S lender, A other party
ROLES = {'5% OR GREATER DIRECT OWNERSHIP INTEREST': 'D', 'DIRECT OWNERSHIP INTEREST': 'D', '5% OR GREATER INDIRECT OWNERSHIP INTEREST': 'I', 'INDIRECT OWNERSHIP INTEREST': 'I',
         '5% OR MORE OWNERSHIP INTEREST': 'D', 'PARTNER': 'P', 'GENERAL PARTNERSHIP INTEREST': 'P', 'LIMITED PARTNERSHIP INTEREST': 'P', 'PARTNERSHIP INTEREST': 'P',
         'OPERATIONAL/MANAGERIAL CONTROL': 'M', 'MANAGING CONTROL - GOVERNING BODY': 'M', 'W-2 MANAGING EMPLOYEE': 'M', 'CONTRACTED MANAGING EMPLOYEE': 'M', 'TRUSTEE OF THE SNF': 'T',
         'CORPORATE OFFICER': 'C', 'CORPORATE DIRECTOR': 'C', '5% OR GREATER MORTGAGE INTEREST': 'S', '5% OR GREATER SECURITY INTEREST': 'S'}
ORDER = 'LDIPMTCSA'
BUSINESS = re.compile(r'\b(CARE|HEALTH|HEALTHCARE|LIVING|GROUP|SENIORS?|MANAGEMENT|COMMUNIT(Y|IES)|SERVICES|REHAB\w*|NURSING|HOMES|CENTERS?|MINISTRIES|SOCIETY|HOSPITALS?|MEDICAL|LTC|VETERANS)\b', re.I)
STAKE = set('LDIPMT')
COLS = ['ccn', 'home', 'name', 'city', 'kind', 'beds', 'residents', 'rating', 'health', 'staffing', 'watch', 'abuse', 'harm', 'ij', 'fines', 'fined', 'denials', 'chain', 'chain_homes', 'changed',
        'people', 'unnamed', 'owners']
ALL_COLS = ['ccn', 'home', 'name', 'roles', 'pct', 'since', 'stake', 'rating', 'watch', 'abuse', 'harm', 'ij', 'fined', 'city', 'fips', 'state']
COUNTS = ('care_homes', 'care_residents', 'care_one_star', 'care_watch', 'care_abuse', 'care_harm', 'care_ij', 'care_fined')


def rows(path):
    with open(path, encoding='utf-8-sig', errors='replace', newline='') as f:
        yield from csv.DictReader(f)


def word_set(s):
    return frozenset(re.sub(r'[^A-Z ]', ' ', (s or '').upper()).split())


def county_finder(cty, areas=None):
    """(state, county name, lon, lat) -> FIPS or None"""
    kinds = r'\b(county|parish|borough|census area|municipality|municipio|planning region|city)\b'

    def key(s):
        s = re.sub(r'\bsaint\b', 'st', re.sub(r'\bst\.', 'st', s.lower()))
        return re.sub(r'[^a-z]', '', re.sub(kinds, '', s))
    by = defaultdict(set)
    for f, c in cty.items():
        by[c['state'], key(c['name'])].add(f)

    def find(state, name, lon, lat):
        hit = by.get((state, key(name or '')), set())
        if len(hit) == 1:
            return next(iter(hit))
        try:
            at = {f for f in areas.containing(float(lon), float(lat)) if f in cty and cty[f]['state'] == state} if areas else set()
        except (TypeError, ValueError):
            return None
        at = at & hit or at
        return min(at) if at else None
    return find


def number(v):
    try:
        return round(float(v))
    except (TypeError, ValueError):
        return None


def build(paths, find, today=None):
    """-> (rows by county, one row per home and company, counts by county, stats)"""
    today = today or N.TODAY
    cut = f'{int(today[:4]) - YEARS}{today[4:]}'
    st, names = defaultdict(int), {}

    def company(v):
        v = N.clean(v) or ''
        if v not in names:
            names[v] = epa_owners.company_name(v) if v and '\ufffd' not in v else None
        return names[v]
    people, unnamed, who, persons = defaultdict(set), defaultdict(set), defaultdict(dict), set()

    def add(ccn, name, role, pct=None, since=None):
        k = EC.legal(name, ()) or name.lower()
        e = who[ccn].setdefault(k, {'name': name, 'roles': set(), 'pct': None, 'since': None})
        e['roles'].add(role)
        if role in STAKE:
            e['pct'] = max(x for x in (e['pct'], pct, 0) if x is not None) or None
            e['since'] = min((x for x in (e['since'], since) if x), default=None)
    for r in rows(paths['nh_own']):
        ccn, owner = r[CCN], (r['Owner Name'] or '').strip()
        if not owner or not r['Owner Type']:
            continue
        if r['Owner Type'] != 'Organization':
            people[ccn].add(owner.upper())
            persons.add(word_set(owner))
            continue
        nm = company(owner)
        if not nm:
            unnamed[ccn].add(owner.upper())
            continue
        m = re.search(r'(\d\d)/(\d\d)/(\d{4})', r['Association Date'] or '')
        p = re.fullmatch(r'(\d{1,3})(?:\.\d+)?%', (r['Ownership Percentage'] or '').strip())
        since = f'{m[3]}-{m[1]}-{m[2]}' if m else None
        add(ccn, nm, ROLES.get(r[ROLE].strip().upper(), 'A'), int(p[1]) if p and int(p[1]) <= 100 else None, since if since and '1900' < since <= today else None)
    cite = defaultdict(lambda: [0, 0])
    for r in rows(paths['nh_cite']):
        s = (r['Scope Severity Code'] or '').strip()
        if s < 'G' or not cut <= (r['Survey Date'] or '')[:10] <= today:
            continue
        if 'Y' in (r['Citation under IDR'], r['Citation under IIDR']):
            st['citations_in_dispute'] += 1
            continue
        cite[r[CCN]][s >= 'J'] += 1
    fine = defaultdict(lambda: [0, 0, 0])
    for r in rows(paths['nh_fine']):
        if not '2000' < (r['Penalty Date'] or '')[:10] <= today:        # the file itself holds Medicare's last three years
            continue
        if r['Penalty Type'] == 'Fine':
            fine[r[CCN]][0] += 1
            fine[r[CCN]][1] += number(r['Fine Amount']) or 0
        else:
            fine[r[CCN]][2] += 1
    persons = [p for p in persons if 2 <= len(p) <= 4]
    firms, chains = {word_set(n) for n in names.values() if n}, {}

    def chain(v):
        """Medicare names some chains after their owner. Two words in common with a listed individual is enough to leave the name out, and so is a name
        with no business word that isn't part of a listed company's name either."""
        if v and v not in chains:
            w = word_set(v)
            firm = BUSINESS.search(v) or any(w and w <= c for c in firms)
            chains[v] = v if company(v) or firm and not any(len(p & w) >= 2 for p in persons) else None
        return chains.get(v)
    listed, named, counts = defaultdict(list), [], {}
    for r in sorted(rows(paths['nh_info']), key=lambda r: r[CCN]):
        ccn, state, city = r[CCN], r['State'], re.sub(r'\s+', ' ', r['City/Town'] or '').strip()
        f = find(state, r['County/Parish'], r['Longitude'], r['Latitude'])
        legal = company(r['Legal Business Name'])
        if legal:
            add(ccn, legal, 'L')
        home, ch = N.clean(r['Provider Name']), (r['Chain Name'] or '').strip()
        if word_set(home) in people_sets(people[ccn]):
            home = None
        harm, ij = cite[ccn]
        x = {'ccn': ccn, 'home': home, 'name': None, 'city': city if O.CITY.fullmatch(city) else None, 'kind': r['Ownership Type'] or None, 'beds': number(r['Number of Certified Beds']),
             'residents': number(r['Average Number of Residents per Day']), 'rating': number(r['Overall Rating']), 'health': number(r['Health Inspection Rating']), 'staffing': number(r['Staffing Rating']),
             'watch': {'SFF': 'S', 'SFF Candidate': 'C'}.get(r['Special Focus Status']), 'abuse': 1 if r['Abuse Icon'] == 'Y' else 0, 'harm': harm, 'ij': ij, 'fines': fine[ccn][0], 'fined': fine[ccn][1],
             'denials': fine[ccn][2], 'chain': chain(ch), 'chain_homes': number(r['Number of Facilities in Chain']) if ch else None, 'changed': 1 if r['Provider Changed Ownership in Last 12 Months'] == 'Y' else 0,
             'people': len(people[ccn]), 'unnamed': len(unnamed[ccn]) + (0 if legal else 1), 'owners': []}
        for e in sorted(who[ccn].values(), key=lambda e: (min(ORDER.index(c) for c in e['roles']), e['name'])):
            roles = ''.join(c for c in ORDER if c in e['roles'])
            if 'L' in roles:
                x['name'] = e['name']
            else:
                x['owners'].append([e['name'], roles, e['pct'], e['since']])
            y = dict(x, name=e['name'], roles=roles, pct=e['pct'], since=e['since'], stake=1 if e['roles'] & STAKE else 0, fips=f, state=state)
            named.append([y[c] for c in ALL_COLS])
        add_up = dict(zip(COUNTS, (1, x['residents'] or 0, x['rating'] == 1, bool(x['watch']), x['abuse'], harm, ij, x['fined'])))
        for k, v in add_up.items():
            st[k[5:]] += int(v)
        st['legal_name_withheld'] += 0 if legal else 1
        st['chain_name_withheld'] += 1 if ch and not x['chain'] else 0
        if not f:
            st['no_county'] += 1
            continue
        c = counts.setdefault(f, dict.fromkeys(COUNTS, 0))
        for k, v in add_up.items():
            c[k] += int(v)
        listed[f].append([x[k] for k in COLS])
    i = {k: COLS.index(k) for k in ('watch', 'abuse', 'ij', 'harm', 'fined', 'home')}
    for v in listed.values():
        v.sort(key=lambda r: (not r[i['watch']], not r[i['abuse']], -r[i['ij']], -r[i['harm']], -r[i['fined']], r[i['home']] or ''))
    st.update(listed=sum(map(len, listed.values())), company_rows=len(named), people_not_named=len(set().union(*people.values())) if people else 0, since=cut)
    return dict(listed), named, counts, dict(st)


def people_sets(v):
    return {word_set(p) for p in v}


def fresh(cache, age):
    """Download and build. -> (listed, named, counts, stats, sources, raw file paths)"""
    paths, src = {}, {}
    for k, i in FILES.items():
        with urllib.request.urlopen(urllib.request.Request(API + i, headers={'User-Agent': N.UA}), timeout=60) as r:       # the file's address changes every month
            d = json.load(r)
        x = d['distribution'][0]
        url = x.get('downloadURL') or x['data']['downloadURL']
        if not url.startswith('https://data.cms.gov/'):
            raise RuntimeError('the file is not on data.cms.gov')
        paths[k], src[k] = N.download(k, url, cache, age)
        src[k].update(url=PAGE + i, api=url, source_modified=d.get('modified'))
    _, cty, _ = O.places(cache)
    import coal_permits
    yr = int(N.TODAY[:4])
    listed, named, counts, st = build(paths, county_finder(cty, coal_permits.county_areas(cache, [yr, yr - 1, yr - 2])))
    if st.get('homes', 0) < 12000 or not st.get('fined') or not st.get('ij') or len(named) < 40000:
        raise RuntimeError(f'the nursing home files look incomplete: {st}')
    return listed, named, counts, st, src, list(paths.values())


def main(argv):
    nat, cache = argv[1], argv[argv.index('--cache') + 1]
    listed, named, counts, st, src, raw = O.fresh_or_last(fresh, cache, 'care', ALL_COLS, COLS)
    size = O.publish(nat, cache, 'care', 'nh', listed, named, counts, COLS, ALL_COLS, {'care_homes': 0}, src, st,
                     f'Active nursing homes certified by Medicare or Medicaid, one row per home. Citations and fines are from the last {YEARS} years; citations still in dispute are left out. Companies and their '
                     'roles are as the homes report them to Medicare. Individuals are counted, never named; organizations are named only when the name is plainly a company.')
    if '--drop-raw' in argv:
        for p in raw:
            os.remove(p)
    N.log('Nursing homes:', st, f'{size / 1e6:.1f} MB')


if __name__ == '__main__':
    main(sys.argv)
