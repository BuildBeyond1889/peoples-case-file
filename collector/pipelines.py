"""Pipelines: spills and accidents since 2010, federal enforcement cases since 2002, and miles of gas mains (no key needed).

    python collector/pipelines.py <nat> --cache <cache>                         the build
    python collector/pipelines.py trim <incidents.zip> <gas annual.zip> --cache <cache>     by hand, after downloading new files

Runs after plants.py and before families.py. Writes
  <nat>/pi/<FIPS>.json          one row per reported spill or accident in the county
  <nat>/c/<FIPS>.json           adds counts
  <cache>/pipe_rows.json.gz     one row per accident, enforcement case and state gas system that names a company, for the company pages

Source: the Pipeline and Hazardous Materials Safety Administration (PHMSA). Its enforcement file is read each run. Its main site, which has the
accident files, turns automated visits away, so those are downloaded by a person and trimmed here into data/pipelines/incidents.json.gz. The raw
files name the people who filed the reports, so they are never published: the trimmed copy has no contacts, addresses or coordinates, and for gas
lines to homes and businesses not even the town, because the place can be someone's home. The files' SHA-256 are kept.

A company's cases carry no place. The states its operator number has in the accident and gas reports are what ties them to a company page.
"""
import gzip, hashlib, io, json, os, re, sys, zipfile
import csv
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_owners  # noqa: E402
import homes  # noqa: E402
import national as N  # noqa: E402
import nuclear  # noqa: E402
import osha as O  # noqa: E402

TRIMMED = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'pipelines', 'incidents.json.gz')
PAGE = 'https://www.phmsa.dot.gov/data-and-statistics/pipeline/pipeline-incident-flagged-files'
GAS_PAGE = 'https://www.phmsa.dot.gov/data-and-statistics/pipeline/gas-distribution-gas-gathering-gas-transmission-hazardous-liquids'
CASES_PAGE = 'https://primis.phmsa.dot.gov/enforcement-data/'
FILES = {'gd2010toPresent': 'G', 'gtggungs2010toPresent': 'T', 'hl2010toPresent': 'L', 'lng2011toPresent': 'N'}      # gas to homes and businesses; long-distance gas, gathering, storage; oil, fuel and other liquids; liquefied gas plants
OLDER = ('gd1986tofeb2004', 'gdmar2004to2009', 'gtgg1986to2001', 'gtgg2002to2009', 'hl1986to2001', 'hl2002to2009')      # other forms: read only for which states an operator is in
CAUSE = {'ALL OTHER': 'O', 'CORROSION': 'C', 'EQUIPMENT': 'E', 'EXCAVATION': 'X', 'INCORRECT': 'I', 'MATERIAL': 'M', 'NATURAL FORCE': 'N', 'OTHER OUTSIDE': 'F'}
FLUID = (('CRUDE', 'crude'), ('REFINED', 'fuel'), ('HVL', 'hvl'), ('CO2', 'co2'), ('BIOFUEL', 'bio'), ('NATURAL GAS WHILE', 'gas'), ('NATURAL GAS', 'gas'), ('LNG', 'lng'), ('PROPANE', 'propane'), ('HYDROGEN', 'hydrogen'), ('NO RELEASE', 'none'))
CASE = {'Notice of Probable Violation': 'V', 'Warning Letter': 'W', 'Notice of Amendment': 'A', 'Corrective Action Order': 'O', 'Safety Order': 'S'}
STATES = set('AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY PR'.split())

INC = ['id', 'date', 'what', 'name', 'state', 'states', 'fips', 'city', 'fluid', 'amt', 'rec', 'sig', 'killed', 'hurt', 'cost', 'fire', 'evac', 'cause', 'water']      # the trimmed file
COLS = ['id', 'date', 'what', 'name', 'city', 'fluid', 'amt', 'rec', 'sig', 'killed', 'hurt', 'cost', 'fire', 'evac', 'cause', 'water']
ALL_COLS = ['id', 'date', 'viol', 'name', 'state', 'states', 'fips', 'what', 'fluid', 'amt', 'sig', 'killed', 'hurt', 'cost', 'fire', 'cause', 'water', 'spills', 'bbl', 'cases', 'proposed', 'fine', 'open', 'miles', 'services']
COUNTS = ('pipe_total', 'pipe_sig', 'pipe_killed', 'pipe_hurt', 'pipe_liquid', 'pipe_bbl', 'pipe_rec', 'pipe_cost', 'pipe_private')


def num(v, places=0):
    try:
        x = round(float(str(v).replace(',', '').replace('$', '')), places)
    except (TypeError, ValueError):
        return None
    return int(x) if x == int(x) else x


def named(v):
    """The operator's name when it is plainly a company's, a government's or a pipeline business's, else None."""
    v = N.clean(v or '')
    if not v or '\ufffd' in v:
        return None
    return epa_owners.company_name(v) or (v if epa_owners.pipe_name(v) else None)


def may_show(v):
    return named(v) == v


# ------------------------------------------------------------------ by hand: the trimmed copy ----
def sheet(z, stem):
    """dicts from a workbook's data sheet (the other one lists the fields)."""
    b = z.read(stem + '.xlsx')
    x = zipfile.ZipFile(io.BytesIO(b)).read('xl/workbook.xml').decode('utf-8')
    tabs = re.findall(r'<sheet [^>]*?name="([^"]+)"', x)
    head = None
    for r in nuclear.xlsx(b, next(i for i, t in enumerate(tabs) if not t.lower().endswith('fields'))):
        if head is None:
            head = r if 'OPERATOR_ID' in r else None
        else:
            yield dict(zip(head, r))


def day(v):
    v = str(v or '').strip()
    if re.match(r'\d{4}-\d\d-\d\d', v):
        return v[:10]
    if re.fullmatch(r'\d{5}(\.\d+)?', v):                       # a spreadsheet's day number
        import datetime as dt
        return str(dt.date(1899, 12, 30) + dt.timedelta(int(float(v))))
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4}|\d\d)\b', v)
    if not m:
        return ''
    y = int(m[3])
    return f'{y if y > 99 else 2000 + y if y < 70 else 1900 + y}-{int(m[1]):02d}-{int(m[2]):02d}'


def first(r, *ks):
    return next((r[k].strip() for k in ks if (r.get(k) or '').strip()), '')


def incident(r, what, find):
    """One report -> a trimmed row (a list as in INC). states is filled in by trim()."""
    yes = lambda k: (r.get(k) or '').upper() == 'YES'
    off = r.get('ONSHORE_STATE_ABBREVIATION') is not None and not first(r, 'ONSHORE_STATE_ABBREVIATION')
    st = first(r, 'LOCATION_STATE_ABBREVIATION', 'ONSHORE_STATE_ABBREVIATION', 'OFFSHORE_STATE_ABBREVIATION', 'FACILITY_STATE').upper()
    st = st if st in STATES else ''
    cty = first(r, 'LOCATION_COUNTY_NAME', 'ONSHORE_COUNTY_NAME')
    f = find(st, cty, first(r, 'LOCATION_LONGITUDE'), first(r, 'LOCATION_LATITUDE')) if st and what != 'N' and not off else None
    city = N.clean(first(r, 'ONSHORE_CITY_NAME')) if what in 'TL' and f else None      # never for lines to homes and businesses
    city = re.sub(r'^nearest city( was)?:?\s*|\s*[,(].*$', '', city, flags=re.I) if city else None
    city = city.title() if city and not re.search(r'\d|^(n/?a|none|unknown|rural)\b', city, re.I) else None
    com = first(r, 'COMMODITY_RELEASED_TYPE').upper()
    fluid = next((v for k, v in FLUID if com.startswith(k)), 'other' if com else None)
    amt = num(first(r, 'UNINTENTIONAL_RELEASE_BBLS', 'UNINTENTIONAL_RELEASE'), 2) if what != 'N' else None       # barrels for liquids, thousand cubic feet for gas
    c = first(r, 'MAP_EIGHT_CAUSE', 'CAUSE').upper()
    return [r['REPORT_NUMBER'], day(r['LOCAL_DATETIME']), what, named(r['NAME']), st, '', f, city, fluid, amt, num(r.get('RECOVERED_BBLS'), 2) if what == 'L' else None,
            int(yes('SIGNIFICANT')), num(r.get('FATAL')) or 0, num(r.get('INJURE')) or 0, num(first(r, 'TOTAL_COST', 'TOTAL_COST_CURRENT')) or 0,
            2 if yes('EXPLODE_IND') else int(yes('IGNITE_IND')), num(r.get('NUM_PUB_EVACUATED')) or 0, next((v for k, v in CAUSE.items() if c.startswith(k)), 'O'), int(yes('WATER_CONTAM_IND'))]


def trim(inc_zip, gas_zip, find, out):
    st, where, rows, ops = defaultdict(int), defaultdict(set), [], []
    with zipfile.ZipFile(inc_zip) as z:
        made = max(i.date_time for i in z.infolist() if i.filename.endswith('.xlsx'))
        for stem, what in FILES.items():
            for r in sheet(z, stem):
                x = incident(r, what, find)
                st['incidents'] += 1
                st['no_county'] += x[6] is None
                st['no_name'] += x[3] is None
                rows.append(x)
                ops.append(r['OPERATOR_ID'])
                if x[4]:
                    where[r['OPERATOR_ID']].add(x[4])
        for stem in OLDER:
            for r in sheet(z, stem):
                for k, v in r.items():
                    if v in STATES and re.search(r'STATE', k) and not re.match(r'OP|OFFICE|HQ|PREPARER', k) and r['OPERATOR_ID']:
                        where[r['OPERATOR_ID']].add(v)
    systems = []
    with zipfile.ZipFile(gas_zip) as z:
        fn = max(n for n in z.namelist() if re.fullmatch(r'annual_gas_distribution_\d{4}\.xlsx', n))
        head, by = None, {}
        for r in nuclear.xlsx(z.read(fn)):
            if head is None:
                head = r if 'STOP' in r and 'OPERATOR_ID' in r else None
                continue
            r = dict(zip(head, r))
            if r['STOP'] not in STATES:
                continue
            where[r['OPERATOR_ID']].add(r['STOP'])
            nm = named(r['OPERATOR_NAME'])
            if nm:                                             # one operator can file one report per state and kind of gas
                t = by.setdefault((r['OPERATOR_ID'], nm, r['STOP']), [0, 0])
                t[0] += float(r['MMILES_TOTAL'] or 0)
                t[1] += int(float(r['NUM_SRVCS_TOTAL'] or 0))
        systems = [[o, nm, s, round(m), n] for (o, nm, s), (m, n) in sorted(by.items())]
    for x, o in zip(rows, ops):
        if not x[4]:
            x[5] = ' '.join(sorted(where.get(o, ())))
    rows.sort(key=lambda x: (x[1], x[0]))

    def note(p):
        with open(p, 'rb') as fh:
            b = fh.read()
        return {'file': os.path.basename(p), 'bytes': len(b), 'sha256': hashlib.sha256(b).hexdigest()}
    import datetime as dt
    d = {'as_of': '%d-%02d-%02d' % made[:3], 'pulled': dt.datetime.fromtimestamp(os.path.getmtime(inc_zip), dt.timezone.utc).isoformat(timespec='seconds'), 'gas_year': int(re.search(r'\d{4}', fn)[0]),
         'raw': {'phmsa_inc': note(inc_zip), 'phmsa_gas': note(gas_zip)}, 'cols': INC, 'rows': rows, 'states': {k: ' '.join(sorted(v)) for k, v in sorted(where.items())}, 'systems': systems}
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'wb') as raw, gzip.GzipFile(fileobj=raw, mode='wb', mtime=0, filename='') as fh:
        fh.write(json.dumps(d, separators=(',', ':'), ensure_ascii=False).encode('utf-8'))
    return dict(st, systems=len(systems), operators=len(where), as_of=d['as_of'], bytes=os.path.getsize(out))


# ------------------------------------------------------------------ building ----
def read_cases(path):
    with open(path, encoding='cp1252', newline='') as fh:
        return list(csv.DictReader(fh, delimiter='\t'))


def build(inc, cases):
    """inc: the trimmed file; cases: rows of the enforcement file. -> (rows by county, company rows, counts, stats)"""
    st, listed, out, counts = defaultdict(int), defaultdict(list), [], {}
    zero = dict.fromkeys(ALL_COLS, 0)
    for r in inc['rows']:
        x = dict(zip(INC, r))
        st['incidents'] += 1
        st['killed'] += x['killed']
        st['hurt'] += x['hurt']
        st['names_withheld'] += not x['name']
        bbl = (x['amt'] or 0) if x['what'] == 'L' else 0
        st['bbl'] += bbl
        if x['name']:
            out.append([dict(zero, **{k: v for k, v in x.items() if k in ALL_COLS}, viol=int(bool(x['sig'] or x['killed'] or x['hurt'])), spills=1, bbl=bbl, open=0)[k] for k in ALL_COLS])
        if not x['fips']:
            st['no_county'] += 1
            continue
        c = counts.setdefault(x['fips'], dict.fromkeys(COUNTS, 0))
        for k, v in zip(COUNTS, (1, x['sig'], x['killed'], x['hurt'], x['what'] == 'L', bbl, x['rec'] or 0, x['cost'], not x['name'])):
            c[k] += v
        listed[x['fips']].append([x[k] for k in COLS])
    for v in listed.values():
        v.sort(key=lambda r: (r[1], r[0]), reverse=True)
    for c in counts.values():
        for k in COUNTS:
            c[k] = round(c[k], 1) if k in ('pipe_bbl', 'pipe_rec') else int(c[k])
    for r in cases:
        if (r['Region_Withdrawn_Date'] or '').strip():
            st['cases_withdrawn'] += 1
            continue
        st['cases'] += 1
        nm = named(r['Operator_Name'])
        if not nm:
            st['case_names_withheld'] += 1
            continue
        t = CASE.get(r['Case_Type'].strip())
        st['case_kind_unknown'] += t is None
        fine, sts = num(r['Assessed_Penalties']) or 0, inc['states'].get(r['Operator_ID'].strip(), '')
        st['fines'] += fine
        st['cases_no_state'] += not sts
        out.append([dict(zero, id=r['CPF_Number'].strip(), date=day(r['Opened_Date']), viol=int(t in ('V', 'O', 'S') or fine > 0), name=nm, state='', states=sts, fips=None, what='C' + (t or ''), fluid=None, amt=None, cause=None,
                         cases=1, proposed=num(r['Proposed_Penalties']) or 0, fine=fine, open=int(r['Case_Status'].strip().upper() == 'OPEN'))[k] for k in ALL_COLS])
    for o, nm, s, miles, services in inc['systems']:
        out.append([dict(zero, id=f'gas-{o}-{s}', date='', name=nm, state=s, states='', fips=None, what='S', fluid=None, amt=None, cause=None, miles=miles, services=services)[k] for k in ALL_COLS])
    st.update(listed=sum(map(len, listed.values())), company_rows=len(out), counties=len(counts), systems=len(inc['systems']), bbl=round(st['bbl']))
    return dict(listed), out, counts, dict(st)


def fresh(cache, age):
    """-> (listed, named, counts, stats, sources, raw file paths)"""
    with gzip.open(TRIMMED, 'rt', encoding='utf-8') as fh:
        inc = json.load(fh)
    p, m = N.download('phmsa_enf', N.SOURCES['phmsa_enf'][1], cache, age)
    listed, out, counts, st = build(inc, read_cases(p))
    st.update(as_of=inc['as_of'], gas_year=inc['gas_year'], first=min(r[1] for r in inc['rows'] if r[1])[:4])
    if st['incidents'] < 9000 or st['cases'] < 4500 or st['fines'] < 5e7 or st['no_county'] > 600 or st.get('case_kind_unknown', 0) > 20 or st['names_withheld'] > 500:
        raise RuntimeError(f'the pipeline files look incomplete: {st}')
    src = {'phmsa_enf': dict(m, api=m['url'], url=CASES_PAGE)}
    for k, url in (('phmsa_inc', PAGE), ('phmsa_gas', GAS_PAGE)):
        src[k] = dict(inc['raw'][k], title=N.SOURCES[k][0].format(year=inc['gas_year']), url=url, pulled=inc['pulled'], raw_published=False)
    return listed, out, counts, st, src, [p]


def main(argv):
    cache = argv[argv.index('--cache') + 1]
    if argv[1] == 'trim':
        import coal_permits
        yr = int(N.TODAY[:4])
        _, cty, _ = O.places(cache)
        N.log('Pipelines, trimmed copy:', trim(argv[2], argv[3], homes.county_finder(cty, coal_permits.county_areas(cache, [yr, yr - 1, yr - 2])), TRIMMED))
        return
    listed, out, counts, st, src, _ = O.fresh_or_last(fresh, cache, 'pipe', ALL_COLS, COLS)
    size = O.publish(argv[1], cache, 'pipe', 'pi', listed, out, counts, COLS, ALL_COLS, {'pipe_total': 0}, src, st,
                     'Pipeline spills and accidents reported to PHMSA since 2010, one row per report. Amounts are barrels (42 gallons) for liquids and thousand cubic feet for gas, as the operator reported them. '
                     'Costs are the operator\'s own estimate in the dollars of the day. Contacts, addresses and coordinates are left out, and the town too for lines to homes and businesses.')
    N.log('Pipelines:', st, f'{size / 1e6:.2f} MB')


if __name__ == '__main__':
    main(sys.argv)
