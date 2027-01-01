"""Environmental orders by state agencies against companies, last 10 years (no key needed): Texas, Connecticut and Delaware so far.

    python collector/stateorders.py <nat> --cache <cache> [--drop-raw]

Runs after trade.py and before families.py. Writes
  <nat>/se/<FIPS>.json           one row per order and company or public body in the county
  <nat>/c/<FIPS>.json            adds counts
  <cache>/state_rows.json.gz     the same rows, for the company pages

EPA's enforcement file leaves most state cases out. These are the states whose open-data portals publish theirs with names and allow reuse: Texas
(TCEQ's orders and court judgments; the agency calls its web content public domain and asks to be credited), Connecticut (public domain) and
Delaware (public data, as is). Each state is read on its own: one that fails keeps the others. A person's name is never kept, and the
files' free text and addresses are never copied.
"""
import json, os, re, sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_owners  # noqa: E402
import goods  # noqa: E402
import labor  # noqa: E402
import national as N  # noqa: E402
import osha as O  # noqa: E402

FILES = {'state_tx': ('data.texas.gov', 'u66a-qggj', 10000), 'state_txj': ('data.texas.gov', '7ift-kbgd', 150), 'state_ct': ('data.ct.gov', 't2bf-45ba', 200), 'state_ct1': ('data.ct.gov', 'tvbr-6b6t', 1500), 'state_de': ('data.delaware.gov', '2aud-x7q8', 150)}
COLS = ['id', 'date', 'what', 'name', 'city', 'about', 'fine', 'pay', 'docket', 'url']      # what: O an agency's order, J a court judgment. fine: assessed; pay: what was payable after deferrals
ALL_COLS = COLS + ['state', 'fips', 'viol', 'orders', 'judgments']
COUNTS = ('state_total', 'state_judgments', 'state_fines', 'state_private')
TX = {'PUBLIC WATER SUPPLY': 'drinking water', 'WATER QUALITY': 'wastewater and runoff', 'PETROLEUM STORAGE TANKS': 'fuel tanks', 'PETROLEUM STORAGE TANK': 'fuel tanks', 'AIR QUALITY': 'air', 'MULTI-MEDIA': 'more than one program', 'MUTI-MEDIA': 'more than one program',
      'MUNICIPAL SOLID WASTE': 'trash and landfills', 'WATER RIGHTS': 'water rights', 'OCCUPATIONAL LICENSING': 'licensing', 'INDUSTRIAL AND HAZARDOUS WASTE': 'industrial and hazardous waste', 'AGGREGATE PRODUCTION OPERATION': 'quarries and gravel pits',
      'CONCENTRATED ANIMAL FEEDING OPERATIONS': 'large livestock farms', 'DRY CLEANERS': 'dry cleaners'}
SKIP = {'occupational licensing'}                        # one person's licence


def money(v):
    try:
        return int(float(str(v).replace('$', '').replace(',', '')))
    except ValueError:
        return None


def rows(files, towns, cty, areas):
    """The files in one shape: [{state, id, date, what, who, fips, city, about, fine, pay, docket, url}]"""
    by = {(c['state'], re.sub(r'[^a-z]', '', re.sub(r' county$', '', (c.get('name') or '').lower()))): f for f, c in cty.items()}
    out, seen = [], set()
    for k, what in (('state_tx', 'O'), ('state_txj', 'J')):
        for r in files.get(k) or ():
            i = r.get('tceqdocketno') or r.get('district_court_docket_no') or r.get('case_no')
            p = (r.get('program') or '').strip().upper()
            if (k, i, r.get('respondent_name')) in seen or p.lower() in SKIP:
                continue
            seen.add((k, i, r.get('respondent_name')))
            out.append(dict(state='TX', id=f'TX{what}{i}', date=(r.get('order_date') or '')[:10], what=what, who=[r.get('respondent_name') or ''], fips=by.get(('TX', re.sub(r'[^a-z]', '', (r.get('county') or '').lower()))), city=None, about=TX.get(p, p.lower() or None),
                            fine=money(r.get('penalty_assessed')), pay=money(r.get('payable_amount')), docket=i, url=None))
    for k in ('state_ct', 'state_ct1'):
        for r in files.get(k) or ():
            u = (r.get('path') or {}).get('url') or ''
            d = r.get('date_issued') or r.get('date') or ''
            i = re.sub(r'\.pdf$', '', u.rsplit('/', 1)[-1], flags=re.I) or d[:10]
            if (i, r.get('respondent')) in seen:
                continue
            seen.add((i, r.get('respondent')))
            t = re.sub(r'\s+', ' ', r.get('town') or '').strip()
            out.append(dict(state='CT', id='CT' + i, date=d[:10], what='O', who=[r.get('respondent') or ''], fips=towns.get(('CT', labor.town(t))), city=t if O.CITY.fullmatch(t) else None, about=(r.get('deep_program') or r.get('program') or '').strip().lower() or None,
                            fine=money(r.get('penalty_amount')), pay=None, docket=i, url=u if u.startswith('https://portal.ct.gov/') else None))
    for r in files.get('state_de') or ():
        g = (r.get('the_geom') or {}).get('coordinates') or ()
        f = next((f for f in areas.containing(*g) if cty.get(f, {}).get('state') == 'DE'), None) if len(g) == 2 else None
        u = r.get('link') if isinstance(r.get('link'), str) else (r.get('link') or {}).get('url')
        out.append(dict(state='DE', id='DE' + (r.get('enforcement_order_number') or r.get('objectid') or ''), date=(r.get('date_of_order') or '')[:10], what='O', who=goods.parties(re.sub(r'\s+', ' ', r.get('sitename') or '')), fips=f, city=None, about=None,
                        fine=money(r.get('penalty')), pay=None, docket=r.get('enforcement_order_number'), url=u if (u or '').startswith('https://documents.dnrec.delaware.gov/') else None))
    return out


def build(files, towns, cty, areas):
    """-> (rows by county, company rows, counts, stats)"""
    st, listed, out, counts, memo, got = defaultdict(int), defaultdict(list), [], defaultdict(lambda: dict.fromkeys(COUNTS, 0)), {}, set()
    nm = lambda v: memo[v] if v in memo else memo.setdefault(v, epa_owners.company_name(N.clean(v or '')))  # noqa: E731
    for r in rows(files, towns, cty, areas):
        if not goods.FIRST <= r['date'] <= N.TODAY:
            continue
        names = list(dict.fromkeys(n for v in r['who'] if (n := nm(v))))
        new = r['id'] not in got                         # one order can name two companies, a row each
        got.add(r['id'])
        st['orders'] += new
        st['private'] += new and not names
        st[r['state']] += new
        f = r['fips']
        st['no_county'] += new and not f
        for i, name in enumerate(names or [None]):
            x = dict(r, id=r['id'] + (f'-{i}' if i else ''), name=name, viol=1, orders=int(r['what'] == 'O'), judgments=int(r['what'] == 'J'))
            if name:
                out.append([x[k] for k in ALL_COLS])
            if f and name:
                listed[f].append([x[k] for k in COLS])
        if f and new:
            c = counts[f]
            c['state_total'] += 1
            c['state_judgments'] += r['what'] == 'J'
            c['state_fines'] += r['fine'] or 0
            c['state_private'] += not names
    for v in listed.values():
        v.sort(key=lambda r: (r[1], r[0]), reverse=True)
    st.update(listed=sum(map(len, listed.values())), company_rows=len(out), counties=len(counts), fined=sum(c['state_fines'] for c in counts.values()))
    return dict(listed), out, {k: dict(v) for k, v in counts.items()}, dict(st)


def fresh(cache, age):
    import coal_permits
    files, src, raw = {}, {}, []
    for k, (host, i, least) in FILES.items():
        api = f'https://{host}/resource/{i}.json?$limit=50000'
        path, m = N.download(k, api, cache, age)
        raw.append(path)
        src[k] = dict(m, api=api, url=N.SOURCES[k][1])
        with open(path, encoding='utf-8') as fh:
            files[k] = json.load(fh)
        if not least <= len(files[k]) < 50000:
            raise RuntimeError(f'{k}: {len(files[k])} rows')
    zips, cty, _ = O.places(cache)
    yr = int(N.TODAY[:4])
    areas = coal_permits.county_areas(cache, [yr, yr - 1, yr - 2])
    towns = labor.towns([N.first_available(k, [yr, yr - 1, yr - 2], cache, 60)[0] for k in ('gaz_place', 'gaz_cousub')], areas, cty)
    listed, out, counts, st = build(files, towns, cty, areas)
    st.update(first=goods.FIRST[:4], as_of=max(r[1] for r in out))
    if st['orders'] < 9000 or st['no_county'] > st['orders'] * 0.1 or st['private'] > st['orders'] * 0.4:
        raise RuntimeError(f'the state files look incomplete: {st}')
    return listed, out, counts, st, src, raw


def main(argv):
    cache = argv[argv.index('--cache') + 1]
    listed, out, counts, st, src, raw = O.fresh_or_last(fresh, cache, 'state', ALL_COLS, COLS)
    size = O.publish(argv[1], cache, 'state', 'se', listed, out, counts, COLS, ALL_COLS, {'state_total': 0}, src, st,
                     'Environmental orders by the state agencies of Texas, Connecticut and Delaware, and Texas court judgments, last 10 years, in the county the state gives. An order against a person is counted but not listed.')
    if '--drop-raw' in argv:
        for p in raw:
            os.remove(p)
    N.log('State environmental orders:', st, f'{size / 1e6:.1f} MB')


if __name__ == '__main__':
    main(sys.argv)
