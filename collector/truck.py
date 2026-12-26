"""Trucks and buses: crashes, roadside inspections, and orders to stop operating (no key needed).

    python collector/truck.py <nat> --cache <cache> [--drop-raw]

Runs after rail.py and before families.py. Writes
  <nat>/tk/<FIPS>.json           one row per crash in the county that killed someone or spilled hazardous material, last 5 years
  <nat>/c/<FIPS>.json            adds counts (every reported crash)
  <cache>/truck_rows.json.gz     for the company pages: the same crashes, one row per company in them, plus one row with totals per company that has LEAST crashes, a deadly one or an order to stop

Source: the Federal Motor Carrier Safety Administration (FMCSA), from data.transportation.gov. The crash file has one row per truck or bus; rows
with the same state and police report number are one crash. States report a crash when someone was killed, someone was hurt and taken for
treatment, or a vehicle was towed. Being in the file says nothing about who caused it.

Only the columns named here are asked for: never a driver, licence plate, vehicle number, street or road. Many carriers are one person, so a name
is shown only when it is plainly a company's. The name is the one registered under the
carrier's USDOT number, or the one on most of its crash reports. A company is matched by the state it is registered in, never by where a truck crashed.
"""
import csv, os, sys, urllib.parse
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_owners  # noqa: E402
import national as N  # noqa: E402
import osha as O  # noqa: E402

YEARS = 5
FIRST = f'{int(N.TODAY[:4]) - YEARS}-01-01'
F8 = FIRST.replace('-', '')
API = 'https://data.transportation.gov/resource/'
PAGES = {'fmcsa_crash': 'aayw-vxb3', 'fmcsa_census': 'az4n-8mr2', 'fmcsa_oos': 'p2mt-9ige', 'fmcsa_insp': 'fx4q-ay7w'}
ASK = {
    'fmcsa_crash': f"select report_state,county_code,report_number,report_date,dot_number,crash_carrier_name,crash_carrier_state,truck_bus_ind,hazmat_released,vehicles_in_accident,fatalities,injuries where report_date>='{F8}' and federal_recordable='Y' order by :id limit 3000000",
    'fmcsa_census': 'select dot_number,legal_name,phy_state,power_units,safety_rating,safety_rating_date where safety_rating is not null order by :id limit 3000000',
    'fmcsa_oos': 'select dot_number,legal_name,oos_date,oos_reason where rescind_date is null order by :id limit 2000000',
    'fmcsa_insp': 'select dot_number,count(*) as n,sum(viol_total::number) as viol,sum(oos_total::number) as oos where dot_number is not null group by dot_number limit 3000000'}
LEAST = 5                  # a carrier gets a row of its own with this many crashes, or one that killed someone or spilled hazardous material, or an order to stop
# Orders that say something about how the company runs. Most of the file is new carriers that never answered a letter: left out.
ORDER = {'Unsatisfactory = Unfit': 'U', '90 day failure to pay fine': 'F', 'Imminent Hazard': 'I', 'Denial of Access': 'D'}
RATING = {'S': 'S', 'C': 'C', 'U': 'U', 'SATISFACTORY': 'S', 'CONDITIONAL': 'C', 'UNSATISFACTORY': 'U'}

COLS = ['id', 'date', 'killed', 'hurt', 'veh', 'bus', 'hz', 'names', 'hidden']     # names: [[company, state it is registered in], ...]; hidden: how many more were in it whose names aren't shown
ALL_COLS = ['id', 'date', 'viol', 'name', 'states', 'state', 'fips', 'what', 'dot', 'killed', 'hurt', 'veh', 'bus', 'hz', 'units', 'rating', 'rated', 'order', 'ordered',
            'crashes', 'fatal', 'dead', 'injured', 'insp', 'iviol', 'ioos']
COUNTS = ('truck_total', 'truck_fatal', 'truck_dead', 'truck_hurt', 'truck_bus', 'truck_hz')


def url(k):
    return f'{API}{PAGES[k]}.csv?' + urllib.parse.urlencode({'$query': ASK[k]})


def num(v):
    try:
        return int(float(v or 0))
    except ValueError:
        return 0


def day(v):
    v = (v or '').strip()[:10].replace('-', '')
    return f'{v[:4]}-{v[4:6]}-{v[6:8]}' if len(v) == 8 and v.isdigit() else ''


def rows_of(path):
    with open(path, encoding='utf-8-sig', newline='') as fh:
        yield from csv.DictReader(fh)


def crashes(rows):
    """{(state, police report number): crash}. Every row of a crash carries the whole crash's numbers."""
    crash = {}
    for r in rows:
        k, d = (r['report_state'].strip(), r['report_number'].strip()), num(r['dot_number'])
        x = crash.setdefault(k, {'date': '', 'killed': 0, 'hurt': 0, 'veh': 0, 'bus': 0, 'hz': 0, 'county': '', 'dots': [], 'who': []})
        x['date'] = x['date'] or day(r['report_date'])
        x['county'] = x['county'] or (r['county_code'] or '').strip()
        for a, b in (('killed', 'fatalities'), ('hurt', 'injuries'), ('veh', 'vehicles_in_accident')):
            x[a] = max(x[a], num(r[b]))
        x['bus'] |= int(r['truck_bus_ind'] == 'B')
        x['hz'] |= int(r['hazmat_released'] == 'Y')
        if d not in x['dots'] or not d:
            x['dots'].append(d)
            x['who'].append(((r['crash_carrier_name'] or '').strip(), (r['crash_carrier_state'] or '').strip()))
    return crash


def orders(rows):
    """{USDOT number: (kind, date, name)}: the latest order to stop that is still in force."""
    out = {}
    for r in rows:
        o, d = ORDER.get(r['oos_reason'].strip()), num(r['dot_number'])
        if o and d and (d not in out or day(r['oos_date']) > out[d][1]):
            out[d] = o, day(r['oos_date']), (r['legal_name'] or '').strip()
    return out


def wanted(crash, order):
    n, big = Counter(d for x in crash.values() for d in set(x['dots']) if d), {d for x in crash.values() if x['killed'] or x['hz'] for d in x['dots'] if d}
    return sorted(set(order) | big | {d for d, k in n.items() if k >= LEAST})


def build(crash, order, census, insps, cty, codes):
    """-> (rows by county, company rows, counts, stats)"""
    st, listed, out, counts = defaultdict(int), defaultdict(list), [], {}
    insp = {num(r['dot_number']): (num(r['n']), num(r['viol']), num(r['oos'])) for r in insps}
    want, seen, who, memo = set(wanted(crash, order)), defaultdict(Counter), {}, {}
    nm = lambda v: memo[v] if v in memo else memo.setdefault(v, epa_owners.company_name(N.clean(v or '')))  # noqa: E731
    for x in crash.values():
        for d, w in zip(x['dots'], x['who']):
            if d in want:
                seen[d][w] += 1
    rated = {d: r for r in census if (d := num(r['dot_number'])) in want}
    for d in want:                                       # the name it registered, if its rating gives one; else the order's; else the one on most of its crashes
        r, c = rated.get(d, {}), seen[d].most_common(1)
        who[d] = nm(r.get('legal_name') or (order[d][2] if d in order else '') or (c[0][0][0] if c else '')), (r.get('phy_state') or (c[0][0][1] if c else '')).strip(), num(r.get('power_units')) or None, RATING.get((r.get('safety_rating') or '').strip().upper()), day(r.get('safety_rating_date'))
    st['carriers'] = len(who)
    zero, at = dict.fromkeys(ALL_COLS), {s: f for f, s in codes.items()}
    tot = defaultdict(Counter)
    for (s, rep), x in sorted(crash.items()):
        c3 = x['county'].zfill(3)
        f = at.get(s, '??') + c3
        f = f if f in cty else None
        st['crashes'] += 1
        st['fatal'] += x['killed'] > 0
        st['dead'] += x['killed']
        st['injured'] += x['hurt']
        st['hz'] += x['hz']
        st['no_county'] += not f
        big = x['killed'] > 0 or x['hz']
        nm = [(d, who[d]) if d in who and who[d][0] else None for d in x['dots']]
        for d in {d for d in x['dots'] if d}:
            tot[d].update(crashes=1, fatal=int(x['killed'] > 0), dead=x['killed'], injured=x['hurt'])
        if big:
            for d, w in {v[0]: v[1] for v in nm if v}.items():
                out.append([dict(zero, id=f'{s} {rep}', date=x['date'], viol=1, name=w[0], states=w[1], state=s, fips=f, what='A', dot=d, crashes=0, fatal=0, dead=0, injured=0, insp=0, iviol=0, ioos=0,
                                 **{k: x[k] for k in ('killed', 'hurt', 'veh', 'bus', 'hz')})[k] for k in ALL_COLS])
        if not f:
            continue
        c = counts.setdefault(f, dict.fromkeys(COUNTS, 0))
        for k, v in (('total', 1), ('fatal', x['killed'] > 0), ('dead', x['killed']), ('hurt', x['hurt']), ('bus', x['bus']), ('hz', x['hz'])):
            c['truck_' + k] += int(v)
        if big:
            listed[f].append([f'{s} {rep}', x['date'], x['killed'], x['hurt'], x['veh'], x['bus'], x['hz'], [list(n) for n in sorted({v[1][:2] for v in nm if v})], sum(1 for v in nm if not v)])
    for d in sorted(who):
        w = who[d]
        if not w[0]:
            st['names_withheld'] += 1
            continue
        i, o, t = insp.get(d, (0, 0, 0)), order.get(d, (None, None, None)), tot.get(d, {})
        out.append([dict(zero, id=f'dot-{d}', date='', viol=int(bool(o[0] or t.get('fatal'))), name=w[0], states=w[1], state='', what='P', dot=d, killed=0, hurt=0, veh=0, bus=0, hz=0, units=w[2], rating=w[3], rated=w[4], order=o[0], ordered=o[1],
                         insp=i[0], iviol=i[1], ioos=i[2], **{k: t.get(k, 0) for k in ('crashes', 'fatal', 'dead', 'injured')})[k] for k in ALL_COLS])
        st['companies'] += 1
        st['orders'] += bool(o[0])
    for v in listed.values():
        v.sort(key=lambda r: (r[1], r[0]), reverse=True)
    st.update(listed=sum(map(len, listed.values())), company_rows=len(out), counties=len(counts))
    return dict(listed), out, counts, dict(st)


def fresh(cache, age):
    paths, src = {}, {}
    for k in ASK:
        paths[k], m = N.download(k, url(k), cache, age)
        src[k] = dict(m, api=m['url'], url=f'https://data.transportation.gov/d/{PAGES[k]}')
    _, cty, _ = O.places(cache)
    crash, order = crashes(rows_of(paths['fmcsa_crash'])), orders(rows_of(paths['fmcsa_oos']))
    listed, out, counts, st = build(crash, order, rows_of(paths['fmcsa_census']), rows_of(paths['fmcsa_insp']), cty, {f[:2]: c['state'] for f, c in cty.items()})
    st.update(first=FIRST[:4], as_of=max(v[0][1] for v in listed.values()))
    if st['crashes'] < 700000 or st['fatal'] < 15000 or st['companies'] < 20000 or st['no_county'] > st['crashes'] * 0.05 or st['orders'] < 1000:
        raise RuntimeError(f'the truck files look incomplete: {st}')
    return listed, out, counts, st, src, list(paths.values())


def main(argv):
    cache = argv[argv.index('--cache') + 1]
    listed, out, counts, st, src, raw = O.fresh_or_last(fresh, cache, 'truck', ALL_COLS, COLS)
    size = O.publish(argv[1], cache, 'truck', 'tk', listed, out, counts, COLS, ALL_COLS, {'truck_total': 0}, src, st,
                     f'Truck and bus crashes police reported to the Federal Motor Carrier Safety Administration since {FIRST[:4]}, one row per police report. Listed when someone was killed or hazardous material was released; the others are '
                     'counted. A crash in the file does not mean the carrier was at fault. A carrier is named only when its name is plainly a company. Drivers, plates and roads are never read.')
    if '--drop-raw' in argv:
        for p in raw:
            os.remove(p)
    N.log('Trucks and buses:', st, f'{size / 1e6:.2f} MB')


if __name__ == '__main__':
    main(sys.argv)
