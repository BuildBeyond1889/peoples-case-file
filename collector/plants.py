"""Power plants of one megawatt or more: fuel, size, who runs and owns them, what is planned, coal ash ponds and air pollution (no key needed).

    python collector/plants.py <nat> --cache <cache> [--drop-raw]

Runs after nuclear.py (it reads the same EIA file) and before families.py. Writes
  <nat>/pp/<FIPS>.json          one row per plant that can run or is planned in the county
  <nat>/c/<FIPS>.json           adds counts
  <cache>/plant_rows.json.gz    one row per plant and company, for the company pages

Sources: Energy Information Administration (EIA), form 860, which every US plant of 1 megawatt or more has to file each year; and EPA's
eGRID, which has each plant's yearly output and air pollution. Both use EIA's plant code, so nothing is matched by name or place.

Names: some small plants belong to a person or a family farm. A name is published only if it is plainly a company's or a government's
(epa_owners.company_name), if EIA itself files it as a city, state, federal or cooperative utility, or if it has a power-industry word, no
first name, and 100 megawatts or more. BIG was read by hand. The rest are counted, and those plants' own names are left out too, under 100 megawatts.
Street addresses and contacts in the EIA file are never read into the output.
"""
import json, os, re, sys, urllib.error, zipfile
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_owners  # noqa: E402
import homes  # noqa: E402
import national as N  # noqa: E402
import nuclear  # noqa: E402
import osha as O  # noqa: E402

EGRID_PAGE = 'https://www.epa.gov/egrid/download-data'
FUELS = {'coal': r'coal', 'gas': r'natural gas', 'oil': r'petroleum', 'nuclear': r'nuclear', 'hydro': r'hydro', 'wind': r'wind', 'solar': r'solar', 'battery': r'batter|flywheel',
         'geothermal': r'geothermal', 'biomass': r'wood|biomass|landfill|municipal solid'}          # EIA's technology -> kind; coal is looked for first
BUILDING = {'U', 'V', 'TS'}                    # under construction, or built and being tested; the rest are only planned
TYPED = 'MCPSF'                                # EIA's entity types that can't be a person: municipal, cooperative, political subdivision, state, federal
BIG_MW = 100
# Operators and owners of 100 MW or more whose names have no company or power word. Read by hand 2026-12-25; none is a person.
BIG = {'Fermi America', 'Engie North America', 'Linden Combined Cycle', 'CPV Basin Ranch', 'Luminant Miami Fort', 'Arevon Asset Management', 'ProEnergy Services', 'NRG Renew', 'Strata Manager, LLC',
       'Fengate Asset Management', 'SunStrong Management', 'Southern California P P A', 'Sol Systems', 'Pasadena Statutory Trust', 'Smarr EMC', 'KKR/GA', 'CAMS (Georgia) AL Sandersville', 'RISEC Operating Services',
       'Odyssey Operating Services', 'Olin Blue Cube Operations', 'KOSPO USA', 'EGCO Tower', 'MEC North', 'MEC South', 'Wheelabrator Environmental Systems', 'Birch Creek Development', 'Exus New Mexico',
       'Orsted Onshore North America', 'Enbridge', 'Masspower', 'AL Sandersville', 'Cleveland Cliffs', 'Rye Development', 'Heartland Divide II', 'IPC-Mansfield Mill', 'Sierra Pacific Industries', "Luminant Dick's Creek",
       'Loraine Windpower Project', 'GCF - Columbus Mill', 'Invista', 'Nevada Gold Mines', 'Westlake Chemical Natrium Plant', 'Rayonier Advanced Materials', 'Sappi Fine Paper North America-Somerset',
       'WestRock-West Point Mill', 'Terraform Arcadia', 'PacifiCorp', 'AES Indiana', 'Evergy Missouri West', 'PNM Resources', 'Contour Global', 'Fermi Nuclear', 'Tupper Lake', 'Safe Harbor', 'Swoose II',
       'Padua 2', 'Padua 3', 'Tidwell Prairie', 'Ford Ridge', 'Limon', 'Aqua', 'Sky Ranch Bess II', 'Flint', 'Flower Valley II', 'OE_TN1', 'Orange Grove', 'Clear Fork', 'Ash Creek'}
FULL_NAME = re.compile(r"(?:" + epa_owners.FIRST + r")(?: [a-z]\.?)? [a-z'-]{3,}", re.I)
COLS = ['plant', 'title', 'name', 'otype', 'fuels', 'mw', 'since', 'idle_mw', 'retire', 'new', 'new_mw', 'owners', 'ash', 'mwh', 'co2', 'so2', 'nox']
ALL_COLS = ['id', 'date', 'viol', 'name', 'title', 'roles', 'share', 'fuels', 'state', 'fips', 'mw', 'new_mw', 'run', 'own', 'run_mw', 'own_mw', 'co2']
COUNTS = ('plant_sites', 'plant_total', 'plant_planned', 'plant_mw', 'plant_fossil_mw', 'plant_new_mw', 'plant_ash', 'plant_co2', 'plant_so2', 'plant_nox', 'plant_private')
FOSSIL = ('coal', 'gas', 'oil')


# ------------------------------------------------------------------ reading ----
def num(v):
    try:
        return float(str(v).replace(',', ''))
    except ValueError:
        return 0.0


def short(v):
    """Megawatts as published: one decimal, none when it is a whole number."""
    v = round(v, 1)
    return int(v) if v == int(v) else v


def fuel(tech):
    t = (tech or '').lower()
    return next((k for k, rx in FUELS.items() if re.search(rx, t)), 'other')


def read_eia(path):
    """The sheets we use, as lists of dicts with only the columns we use."""
    z = zipfile.ZipFile(path)

    def part(p):
        return z.read(next(n for n in z.namelist() if re.match(p, os.path.basename(n))))

    def rows(blob, keep, sheet=0):
        return [{k: r.get(k) or '' for k in keep} for r in nuclear.records(blob, sheet) if (r.get('Plant Code') or '').isdigit()]
    gen, own = part('3_1_Generator'), ('Utility ID', 'Utility Name', 'Plant Code', 'State', 'County', 'Generator ID', 'Technology', 'Ownership', 'Nameplate Capacity (MW)', 'Status')
    types, head = {}, None
    for r in nuclear.xlsx(part('1___Utility')):
        if head is None:
            head = r if 'Utility ID' in r else None
        else:
            d = dict(zip(head, r))
            types[d.get('Utility ID')] = d.get('Entity Type') or ''
    return {'running': rows(gen, own + ('Operating Year', 'Planned Retirement Year')), 'planned': rows(gen, own + ('Current Year',), 1),
            'plants': rows(part('2___Plant'), ('Plant Code', 'Plant Name', 'State', 'County', 'Latitude', 'Longitude', 'Ash Impoundment?', 'Ash Impoundment Status')),
            'owners': rows(part('4___Owner'), ('Plant Code', 'Generator ID', 'Owner Name', 'Ownership ID', 'Percent Owned')), 'types': types}


def read_egrid(path):
    """{plant code: (net generation MWh, CO2, SO2, NOx in US tons)}: what left the stack, before eGRID's adjustments for heat and plant fuels. None = not given."""
    with open(path, 'rb') as f:
        blob = f.read()
    names = re.findall(r'<sheet [^>]*name="([^"]+)"', zipfile.ZipFile(path).read('xl/workbook.xml').decode('utf-8'))
    head, out = None, {}
    for r in nuclear.xlsx(blob, next(i for i, s in enumerate(names) if re.fullmatch(r'PLNT\d\d', s))):
        if head is None:
            head = r if 'ORISPL' in r else None
            continue
        d = dict(zip(head, r))
        if (d.get('ORISPL') or '').isdigit():
            out[int(d['ORISPL'])] = tuple(num(d[k]) if d.get(k) not in ('', None) else None for k in ('PLNGENAN', 'UNCO2', 'UNSO2', 'UNNOX'))
    return out


# ------------------------------------------------------------------ building ----
def tidy(raw):
    v = re.sub(r'\s+-\s+\(?[A-Z]{2}\)?$', '', N.clean(raw) or '')              # EIA: 'City of Madelia - (MN)'
    return nuclear.FULL.get(v, v)


def namer(size, types):
    """size: {EIA name: MW it runs or owns}; types: {EIA name: entity type}. -> function: EIA name -> published name or None"""
    memo = {}

    def company(raw):
        if raw not in memo:
            v = tidy(raw)
            if not v or '\ufffd' in v or '[' in v:
                memo[raw] = None
            elif v in N.UTILITIES or v in BIG or types.get(raw, '') in tuple(TYPED):
                memo[raw] = v
            else:
                memo[raw] = epa_owners.company_name(v) or (v if size.get(raw, 0) >= BIG_MW and epa_owners.power_name(v) else None)
        return memo[raw]
    return company


def may_show(name, otype=None):
    """For check_national.py: the rule a published name has to pass, given the type published next to it."""
    return name in N.UTILITIES or name in BIG or (otype or '-') in TYPED or epa_owners.company_name(name) == name or epa_owners.power_name(name)


def build(eia, air, find):
    """-> (rows by county, company rows, counts by county, stats)"""
    st = defaultdict(int)
    where = {int(r['Plant Code']): r for r in eia['plants']}
    size, types, unit, plants = defaultdict(float), {}, {}, {}
    for kind in ('running', 'planned'):
        for r in eia[kind]:
            code, mw = int(r['Plant Code']), num(r['Nameplate Capacity (MW)'])
            size[r['Utility Name']] += mw
            types[r['Utility Name']] = eia['types'].get(r['Utility ID'], '')
            unit[code, r['Generator ID']] = mw
            p = plants.setdefault(code, {'running': [], 'planned': [], 'state': r['State'], 'county': r['County']})
            p[kind].append((r, mw))
    held = defaultdict(list)
    for r in eia['owners']:
        k = int(r['Plant Code']), r['Generator ID']
        if k in unit and r['Owner Name']:
            size[r['Owner Name']] += unit[k] * num(r['Percent Owned'])
            types.setdefault(r['Owner Name'], eia['types'].get(r['Ownership ID'], ''))
            held[k].append((r['Owner Name'], num(r['Percent Owned'])))
    company, listed, counts, named = namer(size, types), defaultdict(list), {}, []
    for code, p in sorted(plants.items()):
        g, w = p['running'] or p['planned'], where.get(code) or {}
        first = max(g, key=lambda x: x[1])[0]
        op = first['Utility Name']
        nm = company(op)
        mw, fuels, new = sum(x for _, x in p['running']), defaultdict(float), defaultdict(lambda: [0.0, None, False])
        for r, x in p['running']:
            fuels[fuel(r['Technology'])] += x
        for r, x in p['planned']:
            v = new[fuel(r['Technology'])]
            v[0] += x
            y = int(r['Current Year']) if r['Current Year'].isdigit() else None
            v[1] = max(filter(None, (v[1], y)), default=None)
            v[2] = v[2] or r['Status'] in BUILDING
        going = [(int(r['Planned Retirement Year']), x) for r, x in p['running'] if r['Planned Retirement Year'].isdigit()]
        since = [int(r['Operating Year']) for r, _ in p['running'] if r['Operating Year'].isdigit()]
        total, share = sum(x for _, x in g), defaultdict(float)
        for r, x in g:                                        # who owns it, weighted by the size of each unit; planned units only count for a plant that isn't running
            v = held.get((code, r['Generator ID'])) or ([(r['Utility Name'], 1.0)] if r['Ownership'] == 'S' else [])
            for o, part in v:
                share[o] += part * (x / total if total else 1 / len(g))
        owners, hidden, by_name = [], 0.0, {}
        for o, part in share.items():
            v = company(o)
            if v:
                t = by_name.setdefault(v, [v, 0.0, types.get(o) or None])
                t[1] += part
            else:
                hidden += part
        owners = sorted(([a, round(min(b, 1), 4), c] for a, b, c in by_name.values()), key=lambda o: (-o[1], o[0]))
        title = N.clean(w.get('Plant Name') or '') or None
        if title and total < BIG_MW and (not nm or FULL_NAME.match(title)):
            title = None                                      # named after a person, or run by what may be one (big old plants carry a founder's name)
            st['titles_withheld'] += 1
        # eGRID is a year or two behind: a plant that isn't running yet has nothing there, and a new one has no figures
        mwh, co2, so2, nox = air.get(code, (None,) * 4) if p['running'] else (None,) * 4
        f = find(p['state'], w.get('County') or p['county'], w.get('Longitude'), w.get('Latitude'))
        ash = w.get('Ash Impoundment Status') or 'Y' if w.get('Ash Impoundment?') == 'Y' else None
        order = lambda d: sorted(d, key=lambda k: -(d[k][0] if isinstance(d[k], list) else d[k]))
        x = {'plant': code, 'title': title, 'name': nm, 'otype': types.get(op) or None if nm else None, 'fuels': [[k, short(fuels[k])] for k in order(fuels)], 'mw': short(mw), 'since': min(since, default=None),
             'idle_mw': short(sum(x for r, x in p['running'] if r['Status'] in ('OS', 'OA'))), 'retire': [max(y for y, _ in going), short(sum(x for _, x in going))] if going else None,
             'new': [[k, short(new[k][0]), new[k][1], int(new[k][2])] for k in order(new)], 'new_mw': short(sum(v[0] for v in new.values())), 'owners': owners, 'ash': ash,
             'mwh': None if mwh is None else round(mwh), 'co2': None if co2 is None else round(co2), 'so2': None if so2 is None else round(so2, 1), 'nox': None if nox is None else round(nox, 1)}
        st['plants'] += 1
        st['running'] += bool(p['running'])
        st['planned_only'] += not p['running']
        st['mw'] += mw
        st['new_mw'] += x['new_mw']
        st['co2'] += x['co2'] or 0
        st['with_air'] += x['co2'] is not None
        st['names_withheld'] += not nm
        st['mw_withheld'] += 0 if nm else mw
        st['owner_part_withheld'] += hidden > 0.001
        st['no_owner'] += not share
        roles = defaultdict(lambda: ['', 0.0])
        if nm:
            roles[nm][0] = 'O'
        for o in owners:
            roles[o[0]][0] += 'W'
            roles[o[0]][1] = o[1]
        for v, (r, part) in sorted(roles.items()):
            named.append([str(code), '', 0, v, title, r, part if 'W' in r else None, x['fuels'], p['state'], f, x['mw'], x['new_mw'], int('O' in r and mw > 0), int('W' in r and mw > 0),
                          x['mw'] if 'O' in r else 0, short(mw * part), (x['co2'] or 0) if 'O' in r else 0])
        if not f:
            st['no_county'] += 1
            continue
        c = counts.setdefault(f, dict.fromkeys(COUNTS, 0))
        for k, v in zip(COUNTS, (bool(p['running']), 1, bool(p['planned']), mw, sum(fuels[k] for k in FOSSIL if k in fuels), x['new_mw'], bool(ash), x['co2'] or 0, x['so2'] or 0, x['nox'] or 0, not nm)):
            c[k] += v
        listed[f].append([x[k] for k in COLS])
    i, j = COLS.index('mw'), COLS.index('new_mw')
    for v in listed.values():
        v.sort(key=lambda r: (-r[i], -r[j], r[0]))
    for c in counts.values():
        for k in COUNTS:
            c[k] = short(c[k]) if k in ('plant_mw', 'plant_fossil_mw', 'plant_new_mw', 'plant_so2', 'plant_nox') else int(c[k])
    for k in ('mw', 'new_mw', 'mw_withheld'):
        st[k] = round(st[k])
    st.update(listed=sum(map(len, listed.values())), company_rows=len(named), counties=len(counts))
    return dict(listed), named, counts, dict(st)


def newest_egrid(page):
    """(data year, address) of the newest plant workbook on EPA's page; the metric copy is left alone."""
    hits = {(int(y), int(r or 0)): u for u, y, r in re.findall(r'href="([^"]*/egrid(\d{4})_data(?:_rev(\d+))?\.xlsx)"', page, re.I)}
    if not hits:
        raise RuntimeError('no eGRID workbook on the page')
    k = max(hits)
    return k[0], hits[k] if hits[k].startswith('http') else 'https://www.epa.gov' + hits[k]


def fresh(cache, age):
    """Download and build. -> (listed, named, counts, stats, sources, raw file paths)"""
    yr = int(N.TODAY[:4])
    ep, em = nuclear.eia_file(cache, age)
    ay, url = newest_egrid(nuclear.get(EGRID_PAGE).decode('utf-8', 'replace'))
    ap, am = N.download('egrid', url, cache, 60)
    am['title'] = am['title'].format(year=ay)
    _, cty, _ = O.places(cache)
    import coal_permits
    listed, named, counts, st = build(read_eia(ep), read_egrid(ap), homes.county_finder(cty, coal_permits.county_areas(cache, [yr, yr - 1, yr - 2])))
    st.update(year=em['year'], air_year=ay)
    if st['running'] < 12000 or st['mw'] < 1.1e6 or st['with_air'] < 2500 or st['co2'] < 1e9 or st.get('no_county', 0) > 100 or st['no_owner'] > 50 or st['names_withheld'] > st['plants'] / 5:
        raise RuntimeError(f'the power plant files look incomplete: {st}')
    return listed, named, counts, st, {'eia860': dict(em, api=em['url'], url=nuclear.EIA_PAGE), 'egrid': dict(am, api=am['url'], url=EGRID_PAGE)}, [ep]


def main(argv):
    nat, cache = argv[1], argv[argv.index('--cache') + 1]
    listed, named, counts, st, src, raw = O.fresh_or_last(fresh, cache, 'plant', ALL_COLS, COLS)
    size = O.publish(nat, cache, 'plant', 'pp', listed, named, counts, COLS, ALL_COLS, {'plant_sites': 0}, src, st,
                     'Power plants of 1 megawatt or more that can run or are planned, one row per EIA plant code. Capacity is nameplate megawatts. Owners and shares are as reported to EIA, weighted by unit size. '
                     'Pollution is what left the stack in the eGRID data year, in US tons, plant-fuel carbon dioxide included; blank means not given, not zero. Plants run under names that may be a person\'s are listed without a name.')
    if '--drop-raw' in argv:
        for p in raw:
            os.remove(p)
    N.log('Power plants:', st, f'{size / 1e6:.2f} MB')


if __name__ == '__main__':
    main(sys.argv)
