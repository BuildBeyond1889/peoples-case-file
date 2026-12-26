"""Railroads: train accidents, crossing collisions, and people hurt or killed, last 10 years (no key needed).

    python collector/rail.py <nat> --cache <cache>

Runs after pipelines.py and before families.py. Writes
  <nat>/rr/<FIPS>.json          one row per train accident or crossing collision in the county
  <nat>/c/<FIPS>.json           adds counts
  <cache>/rail_rows.json.gz     for the company pages: one row per accident and railroad, plus one per railroad and state with its casualty totals

Source: the Federal Railroad Administration (FRA), forms 54, 57 and 55a, from data.transportation.gov. Only the columns named here are asked
for: never the free-text narrative, anyone's age or sex, or the road at a private crossing (it can be someone's driveway).

When several railroads are in one accident each files its own report. The FRA's incident key joins them, so an accident counts once in a county
and once for each railroad that filed. Accidents at crossings are on both forms: they are taken from form 57 only.
Connecticut is reported by its old counties, which the map no longer has: train accidents there are placed by their map point, but crossing
collisions and casualties have none, so they are on the company pages only.
Deaths and injuries are the official count (form 55a). The FRA reports suicides separately and they are not in these numbers.
"""
import csv, os, sys, urllib.parse
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_owners  # noqa: E402
import homes  # noqa: E402
import national as N  # noqa: E402
import osha as O  # noqa: E402

FIRST = f'{int(N.TODAY[:4]) - 10}-01-01'
API = 'https://data.transportation.gov/resource/'
PAGES = {'fra_acc': '85tf-25kj', 'fra_cross': '7wn6-i5b9', 'fra_cas': 'rash-pd2d'}
ASK = {
    'fra_acc': 'incidentkey,reportkey,date,reportingrailroadname as name,jointcd,accident_type_code as type,statecode,countycode,countyname,latitude,longitude,hazmatreleasedcars as hz,personsevacuated as evac,'
               'totaldamagecost as cost,primaryaccidentcausecode as cause,totalpersonskilled as killed,totalpersonsinjured as hurt',
    'fra_cross': "reportkey,date,railroadname as name,statecode,countycode,publicprivate as kind,case(publicprivate='Public',gradecrossingid,true,'') as cross,case(publicprivate='Public',highwayname,true,'') as road,"
                 'highwayusercode as user,totalkilledform55a as killed,totalinjuredform55a as hurt',
    'fra_cas': 'railroadname as name,statecode,countycode,typeofpersoncode as who,fatality,count(*) as n'}
GROUP = {'fra_cas': 'railroadname,statecode,countycode,typeofpersoncode,fatality'}
KIND = {'01': 'D', '02': 'C', '03': 'C', '04': 'C', '05': 'C', '06': 'C', '07': 'X', '08': 'C', '09': 'O', '10': 'F', '11': 'F', '12': 'I', '13': 'Z'}      # derailment, collision (08: where two rail lines cross), highway crossing, obstruction, fire or explosion, other impact, other
USER = {'A': 'car', 'B': 'truck', 'C': 'semi', 'D': 'pickup', 'E': 'van', 'F': 'bus', 'G': 'school', 'H': 'cycle', 'J': 'other', 'K': 'foot', 'M': 'other'}
WHO = {'A': 'w', 'F': 'w', 'H': 'w', 'E': 't'}            # employees, contractors and volunteers on duty; trespassers; passengers and everyone else are 'o'

COLS = ['id', 'date', 'what', 'name', 'type', 'cause', 'killed', 'hurt', 'cost', 'hz', 'evac', 'user', 'road', 'cross', 'owners']      # owners: the other railroads that filed a report on it, as [[name], ...]
ALL_COLS = ['id', 'date', 'viol', 'name', 'state', 'fips', 'what', 'type', 'cause', 'killed', 'hurt', 'cost', 'hz', 'evac', 'user', 'road', 'cross',
            'trains', 'crossings', 'dead', 'wdead', 'tdead', 'injured', 'whurt']
COUNTS = ('rail_total', 'rail_trains', 'rail_cross', 'rail_cost', 'rail_hz', 'rail_evac', 'rail_dead', 'rail_wdead', 'rail_tdead', 'rail_hurt', 'rail_whurt', 'rail_private')
ALIAS = {'Amtrak (National Railroad Passenger Corporation)': 'National Railroad Passenger Corporation'}


def url(k):
    q = {'$select': ASK[k], '$where': f"date>='{FIRST}'", '$limit': '500000'}
    if k in GROUP:
        q['$group'] = GROUP[k]
    else:
        q['$order'] = 'reportkey,:id'
    return f'{API}{PAGES[k]}.csv?' + urllib.parse.urlencode(q)


def num(v):
    try:
        return int(float(v or 0))
    except ValueError:
        return 0


def named(v):
    """The railroad's name, or None if it isn't plainly a company's, a public body's or a railroad's."""
    v = N.clean((v or '').replace('\xa0', ' '))
    if not v or '\ufffd' in v:
        return None
    v = ALIAS.get(v, v)
    return epa_owners.company_name(v) or (v if epa_owners.rail_name(v) else None)


def may_show(v):
    return named(v) == v


def rows_of(path):
    with open(path, encoding='utf-8-sig', newline='') as fh:
        yield from csv.DictReader(fh)


def fips(r, ids, codes, find=None):
    """(county FIPS or None, state letters)"""
    s = (r['statecode'] or '').strip().zfill(2)
    st, f = codes.get(s, ''), s + (r.get('countycode') or '').strip().zfill(3)
    if f in ids:
        return f, st
    return (find(st, '', r.get('longitude') or '', r.get('latitude') or '') if find and st and r.get('latitude') else None), st


def build(files, cty, codes, find):
    """files: {key: rows}. -> (rows by county, company rows, counts, stats)"""
    st, listed, out, counts, zero = defaultdict(int), defaultdict(list), [], {}, dict.fromkeys(ALL_COLS, 0)
    ids, memo = set(cty), {}
    nm = lambda v: memo[v] if v in memo else memo.setdefault(v, named(v))  # noqa: E731
    at = lambda f: counts.setdefault(f, dict.fromkeys(COUNTS, 0))  # noqa: E731

    def add(x, f, state, who):
        for w in who:
            out.append([dict(dict(zero, **{k: v for k, v in x.items() if k in ALL_COLS}), name=w, state=state, fips=f, viol=int(bool(x['killed'] or x['hurt'] or x['hz'] or x['evac'] or x['cost'] >= 1000000)),
                             trains=int(x['what'] == 'A'), crossings=int(x['what'] == 'X'))[k] for k in ALL_COLS])
        if not f:
            st['no_county'] += 1
            return
        c = at(f)
        for k, v in (('rail_total', 1), ('rail_trains', x['what'] == 'A'), ('rail_cross', x['what'] == 'X'), ('rail_cost', x['cost']), ('rail_hz', x['hz'] > 0), ('rail_evac', x['evac']), ('rail_private', not x['name'])):
            c[k] += int(v)
        listed[f].append([x[k] for k in COLS])

    acc = defaultdict(list)
    for r in files['fra_acc']:
        if KIND.get(r['type'].strip().zfill(2)) == 'X':
            st['at_crossings'] += 1                              # on form 57 too
        else:
            acc[r['incidentkey'] or r['reportkey']].append(r)
    for k, v in acc.items():
        v.sort(key=lambda r: (r['jointcd'] != '1', r['reportkey']))
        a, seen = v[0], {}
        for r in v:
            if nm(r['name']):
                seen.setdefault(nm(r['name']), 1)
        f, state = fips(a, ids, codes, find)
        who = nm(a['name'])
        x = {'id': k, 'date': a['date'][:10], 'what': 'A', 'name': who, 'type': KIND.get(a['type'].strip().zfill(2), 'Z'), 'cause': (a['cause'] or '')[:1] or None, 'killed': max(num(r['killed']) for r in v), 'hurt': max(num(r['hurt']) for r in v),
             'cost': max(num(r['cost']) for r in v), 'hz': max(num(r['hz']) for r in v), 'evac': max(num(r['evac']) for r in v), 'user': None, 'road': None, 'cross': None, 'owners': [[w] for w in seen if w != who]}
        st['trains'] += 1
        st['cost'] += x['cost']
        st['hz'] += x['hz'] > 0
        st['reports'] += len(v)
        add(x, f, state, seen)
    done = set()
    for r in files['fra_cross']:
        if r['reportkey'] in done:
            continue
        done.add(r['reportkey'])
        f, state = fips(r, ids, codes)
        pub, who = r['kind'] == 'Public', nm(r['name'])
        x = {'id': r['reportkey'], 'date': r['date'][:10], 'what': 'X', 'name': who, 'type': 'U' if pub else 'V', 'cause': None, 'killed': num(r['killed']), 'hurt': num(r['hurt']), 'cost': 0, 'hz': 0, 'evac': 0,
             'user': USER.get(r['user'].strip().upper(), 'other'), 'road': N.clean(r['road']) or None if pub else None, 'cross': r['cross'].strip() or None if pub else None, 'owners': []}
        st['crossings'] += 1
        st['cross_killed'] += x['killed']
        add(x, f, state, [who] if who else [])
    by = defaultdict(lambda: defaultdict(int))
    for r in files['fra_cas']:
        n, w, dead = num(r['n']), WHO.get(r['who'].strip().upper(), 'o'), r['fatality'].strip().lower() == 'yes'
        f, state = fips(r, ids, codes)
        st['dead' if dead else 'injured'] += n
        if w in 'wt':
            st[w + ('dead' if dead else 'hurt')] += n
        if f:
            c = at(f)
            c['rail_dead' if dead else 'rail_hurt'] += n
            if w == 'w':
                c['rail_wdead' if dead else 'rail_whurt'] += n
            elif w == 't' and dead:
                c['rail_tdead'] += n
        else:
            st['casualties_no_county'] += n
        if nm(r['name']) and state:
            t = by[nm(r['name']), state]
            t['dead' if dead else 'injured'] += n
            if w == 'w':
                t['wdead' if dead else 'whurt'] += n
            elif w == 't' and dead:
                t['tdead'] += n
    for (w, s), t in sorted(by.items()):
        out.append([dict(zero, id=f'people-{w}-{s}', date='', name=w, state=s, fips=None, what='P', type=None, cause=None, user=None, road=None, cross=None, **t)[k] for k in ALL_COLS])
    for v in listed.values():
        v.sort(key=lambda r: (r[1], r[0]), reverse=True)
    st.update(listed=sum(map(len, listed.values())), company_rows=len(out), counties=len(counts), railroads=len({r[3] for r in out}), names_withheld=sum(1 for k, v in memo.items() if k and not v))
    return dict(listed), out, counts, dict(st)


def fresh(cache, age):
    paths, src = {}, {}
    for k in PAGES:
        paths[k], m = N.download(k, url(k), cache, age)
        src[k] = dict(m, api=m['url'], url=f'https://data.transportation.gov/d/{PAGES[k]}')
    import coal_permits
    yr = int(N.TODAY[:4])
    _, cty, _ = O.places(cache)
    listed, out, counts, st = build({k: rows_of(p) for k, p in paths.items()}, cty, {f[:2]: c['state'] for f, c in cty.items()}, homes.county_finder(cty, coal_permits.county_areas(cache, [yr, yr - 1, yr - 2])))
    st.update(first=FIRST[:4], as_of=max(r[1] for r in out))
    if st['trains'] < 15000 or st['crossings'] < 15000 or st['dead'] < 7000 or st['no_county'] > 600 or st['names_withheld'] > 40:
        raise RuntimeError(f'the railroad files look incomplete: {st}')
    return listed, out, counts, st, src, list(paths.values())


def main(argv):
    cache = argv[argv.index('--cache') + 1]
    listed, out, counts, st, src, _ = O.fresh_or_last(fresh, cache, 'rail', ALL_COLS, COLS)
    size = O.publish(argv[1], cache, 'rail', 'rr', listed, out, counts, COLS, ALL_COLS, {'rail_total': 0}, src, st,
                     f'Train accidents and highway-rail crossing collisions reported to the Federal Railroad Administration since {FIRST[:4]}, one row per accident however many railroads filed a report. Deaths and injuries are '
                     'the official casualty count, which leaves out suicides. Costs are damage to track and equipment as the railroad reported it. Narratives, ages, and the road at a private crossing are left out.')
    N.log('Railroads:', st, f'{size / 1e6:.2f} MB')


if __name__ == '__main__':
    main(sys.argv)
