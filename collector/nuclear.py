"""Nuclear plants: who runs and owns them, how closely the regulator is watching, and serious enforcement actions (no key needed).

    python collector/nuclear.py <nat> --cache <cache> [--drop-raw]

Runs after homes.py and before families.py. Writes
  <nat>/nu/<FIPS>.json          power plants (running or being taken apart) and nuclear fuel plants in the county
  <nat>/c/<FIPS>.json           adds counts
  <cache>/nuke_rows.json.gz     one row per plant and company, and one per enforcement action that names a company, for the company pages

Sources: the Nuclear Regulatory Commission (NRC): list of reactors, action matrix (how much oversight each reactor gets this quarter) and escalated
enforcement actions since 1996. Energy Information Administration (EIA), form 860: owners and their shares, as the plants report them each year.

Reactor actions are listed by plant, so they stay with the plant: today's owner may not have been the licensee then. Actions against fuel plants and other
licence holders (radiographers, hospitals, builders with density gauges) name the company and go to its page; the pages give a state at most, no county.
People: actions against individuals are a separate list the NRC keeps, and we don't read it. A licensee is named only if plainly a company; the NRC's
descriptions, which can mention people, are not copied, only linked.
"""
import html, io, json, os, re, sys, time, urllib.error, urllib.request, zipfile
import datetime as dt
import hashlib
import xml.etree.ElementTree as ET
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_companies as EC  # noqa: E402
import epa_owners  # noqa: E402
import homes  # noqa: E402
import national as N  # noqa: E402
import osha as O  # noqa: E402

NRC = 'https://www.nrc.gov'
UNITS = NRC + '/facilities-safety/operating-reactors/list-power-reactor-units'
DECOM = NRC + '/facilities-safety/facility-finder/decommissioning/power-reactor'
FUEL = NRC + '/facilities-safety/facility-finder/fc'
MATRIX_PAGE = NRC + '/facilities-safety/operating-reactors/reactor-oversight-process-rop/action-matrix'
MATRIX = NRC + '/sites/default/files/doc_library/cdn/data/performance-indicators/'
ACTIONS = NRC + '/documents-reports/document-collections/enforcement-documents/significant-enforcement-actions/'
LISTS = {'reactor': 'reactor-licensees/', 'fuel': 'fuel-cycle-facilities/', 'materials': 'materials-licensees/escalated-enforcement-actions-issued-to-materials-licensees---'}
EIA_PAGE = 'https://www.eia.gov/electricity/data/eia860/'

# EIA plant code -> (plant, docket numbers without the leading 050-0). The docket ties the NRC's lists to the plant; EIA has none.
POWER = {
    1715: ('Palisades', '255'), 1729: ('Fermi', '341 016'), 1922: ('Monticello', '263'), 1925: ('Prairie Island', '282 306'), 204: ('Clinton', '461'), 210: ('Wolf Creek', '482'),
    2410: ('Salem', '272 311'), 2589: ('Nine Mile Point', '220 410'), 3166: ('Peach Bottom', '277 278 171'), 3251: ('H.B. Robinson', '261'), 3265: ('Oconee', '269 270 287'), 371: ('Columbia Generating Station', '397'),
    3806: ('Surry', '280 281'), 4046: ('Point Beach', '266 301'), 4270: ('Waterford', '382'), 46: ('Browns Ferry', '259 260 296'), 566: ('Millstone', '336 423 245'), 6000: ('Donald C. Cook', '315 316'),
    6001: ('Farley', '348 364'), 6008: ('Palo Verde', '528 529 530'), 6011: ('Calvert Cliffs', '317 318'), 6014: ('Brunswick', '324 325'), 6015: ('Shearon Harris', '400'), 6020: ('Perry', '440'),
    6022: ('Braidwood', '456 457'), 6023: ('Byron', '454 455'), 6026: ('LaSalle', '373 374'), 6036: ('Catawba', '413 414'), 6038: ('McGuire', '369 370'), 6040: ('Beaver Valley', '334 412'),
    6045: ('St. Lucie', '335 389'), 6051: ('Hatch', '321 366'), 6072: ('Grand Gulf', '416'), 6099: ('Diablo Canyon', '275 323'), 6103: ('Susquehanna', '387 388'), 6105: ('Limerick', '352 353'),
    6110: ('James A. FitzPatrick', '333'), 6115: ('Seabrook', '443'), 6118: ('Hope Creek', '354'), 6122: ('R.E. Ginna', '244'), 6127: ('V.C. Summer', '395'), 6145: ('Comanche Peak', '445 446'),
    6149: ('Davis-Besse', '346'), 6152: ('Sequoyah', '327 328'), 6153: ('Callaway', '483'), 6168: ('North Anna', '338 339'), 621: ('Turkey Point', '250 251'), 6251: ('South Texas Project', '498 499'),
    6462: ('River Bend', '458'), 649: ('Vogtle', '424 425 5225 5226'), 7722: ('Watts Bar', '390 391'), 8011: ('Three Mile Island / Crane Clean Energy Center', '289 320'), 8036: ('Cooper', '298'),
    8055: ('Arkansas Nuclear One', '313 368'), 869: ('Dresden', '237 249 010'), 880: ('Quad Cities', '254 265')}
# plants that are shut for good and not in EIA's list of plants that can run: (plant, dockets, county, state)
SHUT = {'crystal-river': ('Crystal River', '302', '12017', 'FL'), 'duane-arnold': ('Duane Arnold', '331', '19113', 'IA'), 'fort-calhoun': ('Fort Calhoun', '285', '31177', 'NE'),
        'vallecitos': ('Vallecitos (GE ESADA)', '183', '06001', 'CA'), 'indian-point': ('Indian Point', '003 247 286', '36119', 'NY'), 'kewaunee': ('Kewaunee', '305', '55061', 'WI'),
        'ns-savannah': ('Nuclear Ship Savannah', '238', '24510', 'MD'), 'oyster-creek': ('Oyster Creek', '219', '34029', 'NJ'), 'pilgrim': ('Pilgrim', '293', '25023', 'MA'),
        'san-onofre': ('San Onofre', '206 361 362', '06073', 'CA'), 'vermont-yankee': ('Vermont Yankee', '271', '50025', 'VT')}
# fuel plants by docket: (county, state, how the enforcement list writes the licensee)
FUELS = {'04003392': ('17127', 'IL', r'honeywell|allied'), '07003103': ('35025', 'NM', r'louisiana energy|urenco'), '07007004': ('39131', 'OH', r'american centrifuge'), '07007038': ('47145', 'TN', None),
         '07007016': ('37129', 'NC', r'global laser'), '07000027': ('51031', 'VA', r'\bbwx|babcock'), '07000143': ('47171', 'TN', r'nuclear fuel services'), '07007027': ('47145', 'TN', r'triso'),
         '07001257': ('53005', 'WA', r'(areva|framatome|siemens).*\bwa\b'), '07001113': ('37129', 'NC', r'global nuclear fuel'), '07001151': ('45079', 'SC', r'westinghouse'), '04009086': ('35025', 'NM', r'international isotopes')}
STATES = {'alabama': 'AL', 'alaska': 'AK', 'arizona': 'AZ', 'arkansas': 'AR', 'california': 'CA', 'colorado': 'CO', 'connecticut': 'CT', 'delaware': 'DE', 'florida': 'FL', 'georgia': 'GA', 'hawaii': 'HI', 'idaho': 'ID',
          'illinois': 'IL', 'indiana': 'IN', 'iowa': 'IA', 'kansas': 'KS', 'kentucky': 'KY', 'louisiana': 'LA', 'maine': 'ME', 'maryland': 'MD', 'massachusetts': 'MA', 'michigan': 'MI', 'minnesota': 'MN', 'mississippi': 'MS',
          'missouri': 'MO', 'montana': 'MT', 'nebraska': 'NE', 'nevada': 'NV', 'new hampshire': 'NH', 'new jersey': 'NJ', 'new mexico': 'NM', 'new york': 'NY', 'north carolina': 'NC', 'north dakota': 'ND', 'ohio': 'OH',
          'oklahoma': 'OK', 'oregon': 'OR', 'pennsylvania': 'PA', 'rhode island': 'RI', 'south carolina': 'SC', 'south dakota': 'SD', 'tennessee': 'TN', 'texas': 'TX', 'utah': 'UT', 'vermont': 'VT', 'virginia': 'VA',
          'washington': 'WA', 'west virginia': 'WV', 'wisconsin': 'WI', 'wyoming': 'WY', 'puerto rico': 'PR', 'guam': 'GU', 'virgin islands': 'VI', 'district of columbia': 'DC'}
# EIA cuts names short; written out, or as the NRC writes the same licensee
FULL = {'Constellation Nuclear': 'Constellation Energy Generation, LLC', 'Indiana/Michigan Power Co.': 'Indiana Michigan Power Co.', 'Duke Energy Progress': 'Duke Energy Progress, LLC', 'Evergy Metro': 'Evergy Metro, Inc.', 'Energy Northwest- Columbia': 'Energy Northwest',
        'Kansas Electric Power Coop Inc': 'Kansas Electric Power Cooperative, Inc.', 'Allegheny Electric Coop Inc': 'Allegheny Electric Cooperative, Inc.', 'Old Dominion Electric Coop': 'Old Dominion Electric Cooperative',
        'Southern California P P A': 'Southern California Public Power Authority', 'North Carolina Mun Power Agny #1': 'North Carolina Municipal Power Agency #1', 'Orlando Utilities Comm': 'Orlando Utilities Commission',
        'Massachusetts Mun Wholes Electric Co': 'Massachusetts Municipal Wholesale Electric Company', 'Municipal Electric Authority': 'Municipal Electric Authority of Georgia', 'Piedmont Municipal Power Agny': 'Piedmont Municipal Power Agency', 'Florida Municipal Power Agency (FL)': 'Florida Municipal Power Agency'}
COLS = ['site', 'title', 'kind', 'place', 'name', 'named_on', 'units', 'column', 'owners', 'actions', 'serious', 'fined', 'acts']
ALL_COLS = ['id', 'site', 'viol', 'name', 'title', 'roles', 'pct', 'kind', 'state', 'fips', 'column', 'actions', 'fined', 'date', 'type', 'sev', 'fine', 'counted', 'link']
COUNTS = ('nuke_sites', 'nuke_running', 'nuke_actions', 'nuke_fined', 'nuke_watched')
ID = re.compile(r'\(?\b(?:EA[A-Z]?|E[A-Z]?A|EF[A-Z]?)s?[-\s]*(?:[A-Za-z]{2,4}-)?\d{2,4}-\d{3,4}(?:-[A-Z])?\b(?:\s*[;,/&]?\s*(?:and\s+)?(?:EAF?[-\s])?(?:[A-Z]{2,4}-)?\d{2,4}-\d{3,4}\b)*\)?')


# ------------------------------------------------------------------ reading ----
def text(s):
    s = html.unescape(re.sub(r'<[^>]+>', ' ', s)).translate({0x2010: '-', 0x2011: '-', 0x2013: '-', 0x2014: '-', 0x2019: "'", 0xa0: ' '})
    return re.sub(r'\s+', ' ', s).strip()


def main_part(s):
    m = re.search(r'(?s)<main.*?</main>', s)
    return m[0] if m else s


def tables(s):
    """[(text just before the table, [[cell html, ...], ...]), ...]; a cell that spans rows is repeated in each."""
    out, at = [], 0
    s = main_part(s)
    for t in re.finditer(r'(?s)<table.*?</table>', s):
        grid, hang = [], {}
        for r in re.findall(r'(?s)<tr.*?</tr>', t[0]):
            row, c = [], 0
            cells = re.findall(r'(?s)<t[dh]\b.*?</t[dh]>', r)
            while cells or c in hang:
                if c in hang:
                    x, left = hang[c]
                    row.append(x)
                    hang[c] = (x, left - 1)
                    if left <= 1:
                        del hang[c]
                else:
                    x = cells.pop(0)
                    row.append(x)
                    m = re.match(r'<t[dh][^>]*rowspan="?(\d+)', x)
                    if m and int(m[1]) > 1:
                        hang[c] = (x, int(m[1]) - 1)
                c += 1
            grid.append(row)
        out.append((text(s[at:t.start()])[-160:], grid))
        at = t.end()
    return out


def docket(s):
    """'050-00313', '05000313', '50-423' -> '313'; Vogtle's '052-0026' -> '5226'. The form POWER and SHUT use."""
    m = re.fullmatch(r'0?(5[02]0?)-?(\d{2,5})', s)
    if not m:
        return None
    n = m[2][-3:].zfill(3)
    return n if m[1][:2] == '50' else '52' + n[-2:]


def dockets(s):
    return [d for d in map(docket, re.findall(r'\b0?5[02]0?-\d{2,5}\b|\b05[02]0\d{4}\b', s)) if d]


def day(s):
    """The first date in the cell, if it can be read for certain."""
    m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})(?!\d)', s)
    try:
        if m:
            y = int(m[3]) + (0 if len(m[3]) == 4 else 1900 if int(m[3]) > 90 else 2000)
            d = dt.date(y, int(m[1]), int(m[2]))
        else:
            m = re.match(r'[A-Z][a-z]+ \d{1,2}, \d{4}', s)
            d = dt.datetime.strptime(m[0], '%B %d, %Y').date() if m else None
    except ValueError:
        return None
    return d.isoformat() if d and '1990' < d.isoformat() <= N.TODAY else None


def action(kind, cells, before=None):
    """One row of an enforcement list -> dict, or None (a heading). A row without a name belongs to the one before it."""
    if len(cells) != 4 or cells[0].startswith('<th'):
        return None
    who, what, when = (text(x) for x in cells[:3])
    ids = re.findall(r'\b(?:(?!EAF?-)[A-Za-z]{2,4}-)?\d{2,4}-\d{3,4}\b', ' '.join(m[0] for m in ID.finditer(who)))
    if not ids and not (re.search(r'NOV|ORDER|WITHDR', what, re.I) and day(when) and (who or before)):        # not an action
        return None
    name = re.sub(r'\s+', ' ', ID.sub(' ', who)).strip(' ,;-/&')
    state = None
    m = re.search(r',\s*([A-Z]{2})\.?$', name) or re.search(r',\s*([A-Z][a-z]+(?: [A-Z][a-z]+){0,2})$', name)
    if m and (m[1] in STATES.values() or m[1].lower() in STATES):
        state = m[1] if len(m[1]) == 2 else STATES[m[1].lower()]
        name = name[:m.start()].strip(' ,')
    name = re.sub(r'\s*\((?:formerly|f/k/a|d/b/a|dba)[^)]*\)', '', name).strip(' ,')
    if not ids:                                            # the list gives no case number: name and date have to do
        if not who:
            name, state = before['name'], before['state']
        ids = ['none/' + hashlib.sha256(name.encode()).hexdigest()[:8] + '/' + day(when)]
    up = what.upper()
    gone = bool(re.search(r'^\W*WITHDRAW|ORDER WITHDRAW', up))
    if up.startswith('RELAX'):
        return None
    off = 'DRAW' in up
    money = [int(x.replace(',', '')) for x in re.findall(r'\$\s*(\d[\d,]*)', what)]
    sev = [w for w in ('Red', 'Yellow', 'White') if w.upper() in up]
    found = {'III' if x == '3' else x for x in re.findall(r'(?<![A-Z])(?:SL)?[\s-]*(IV|I{1,3})(?![A-Z])|SL[\s-]*(3)', up) for x in x if x}
    sev += [f'SL {x}' for x in ('I', 'II', 'III', 'IV') if x in found]
    link = next((h for c in (cells[1], cells[0], cells[3]) for h in re.findall(r'href="(?:https://www\.nrc\.gov)?(/[^"#]+)"', c)), None)
    return {'id': 'EA-' + ids[0], 'name': name, 'state': state, 'date': day(when), 'type': 'F' if 'CP' in up or money else 'O' if 'ORDER' in up or up.strip() == 'CO' else 'N',
            'sev': ', '.join(dict.fromkeys(sev)) or None, 'fine': 0 if off or not money else max(money) if 'CPORDER' in up else sum(money), 'off': off, 'gone': gone, 'link': html.unescape(link) if link else None, 'list': kind}


def xlsx(blob, sheet=0):
    """Rows of a worksheet as lists of text. Read with the standard library, a row at a time."""
    z = zipfile.ZipFile(io.BytesIO(blob))
    ns = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
    shared = []
    if 'xl/sharedStrings.xml' in z.namelist():
        for _, e in ET.iterparse(z.open('xl/sharedStrings.xml')):
            if e.tag == ns + 'si':
                shared.append(''.join(t.text or '' for t in e.iter(ns + 't')))
                e.clear()
    rel = {r.get('Id'): r.get('Target') for r in ET.parse(z.open('xl/_rels/workbook.xml.rels')).getroot()}
    s = ET.parse(z.open('xl/workbook.xml')).getroot().find(ns + 'sheets')[sheet]
    t = rel[s.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')].lstrip('/')
    for _, e in ET.iterparse(z.open(t if t.startswith('xl/') else 'xl/' + t)):
        if e.tag != ns + 'row':
            continue
        row = []
        for c in e.iter(ns + 'c'):
            i = 0
            for ch in re.match('[A-Z]+', c.get('r'))[0]:
                i = i * 26 + ord(ch) - 64
            v = c.find(ns + 'v')
            x = ''.join(t.text or '' for t in c.iter(ns + 't')) if c.get('t') == 'inlineStr' else '' if v is None else shared[int(v.text)] if c.get('t') == 's' else v.text
            row += [''] * (i - 1 - len(row)) + [(x or '').strip()]
        yield row
        e.clear()


def records(blob, sheet=0):
    """dicts, once the row that holds 'Plant Code' has been found."""
    head = None
    for r in xlsx(blob, sheet):
        if head is None:
            head = r if 'Plant Code' in r else None
        else:
            yield dict(zip(head, r))


def shares(path):
    """EIA-860 -> {plant code: {'state', 'county', 'lon', 'lat', 'units': {unit: MW}, 'owners': [(name, share, unit), ...]}} for nuclear plants that can run"""
    z = zipfile.ZipFile(path)

    def part(p):
        return z.read(next(n for n in z.namelist() if re.match(p, os.path.basename(n))))
    out, held = {}, {}
    for r in records(part('3_1_Generator')):
        if r.get('Technology') != 'Nuclear':
            continue
        code = int(r['Plant Code'])
        p = out.setdefault(code, {'state': r['State'], 'county': r['County'], 'lon': None, 'lat': None, 'units': {}, 'owners': []})
        p['units'][r['Generator ID']] = float(r['Nameplate Capacity (MW)'])
        held[code, r['Generator ID']] = r['Utility Name'], r['Ownership']
    for r in records(part('2___Plant')):
        if (r.get('Plant Code') or '').isdigit() and int(r['Plant Code']) in out:
            out[int(r['Plant Code'])].update(lon=r['Longitude'], lat=r['Latitude'])
    listed = set()
    for r in records(part('4___Owner')):
        k = (int(r['Plant Code']), r['Generator ID']) if (r.get('Plant Code') or '').isdigit() else None
        if k in held and r['Owner Name']:
            listed.add(k)
            out[k[0]]['owners'].append((r['Owner Name'], round(float(r['Percent Owned']), 4), k[1]))
    for (code, g), (utility, how) in held.items():
        if how == 'S' and (code, g) not in listed:           # single owner: the plant that reports
            out[code]['owners'].append((utility, 1.0, g))
    return out


# ------------------------------------------------------------------ building ----
def build(units, decom, fuel, matrix, pages, eia, find):
    """units, decom, fuel: html; matrix: the action matrix; pages: {'reactor'|'fuel'|'materials': [html, ...]}. -> (rows by county, company rows, counts, stats)"""
    st, names = defaultdict(int), {}

    def company(v):
        v = re.sub(r'\s+-\s+\([A-Z]{2}\)$', '', N.clean(v) or '')              # EIA: 'Duke Energy Progress - (NC)'
        v = FULL.get(v, v)
        if v in N.UTILITIES:
            return v
        if v not in names:
            names[v] = epa_owners.company_name(v) if v and '\ufffd' not in v else None
        return names[v]
    level = {}
    for r in matrix.get('ActionMatrixColumns') or []:
        for i, c in enumerate(('LicenseeResponse', 'RegulatoryResponse', 'DegradedPerformance', 'DegradedCornerstone', 'UnacceptablePerformance'), 1):
            if r.get(c):
                level[docket(r[c]['DocketNum'])] = i
    site_of, sites = {}, {}
    for code, (title, ds) in POWER.items():
        site_of.update(dict.fromkeys(ds.split(), code))
        p = eia.get(code)
        sites[code] = {'title': title, 'kind': 'P', 'fips': find(p['state'], p['county'], p['lon'], p['lat']) if p else None, 'state': p['state'] if p else None}
    for k, (title, ds, f, s) in SHUT.items():
        site_of.update(dict.fromkeys(ds.split(), k))
        sites[k] = {'title': title, 'kind': 'D', 'fips': f, 'state': s}
    for s in sites.values():
        s.update(place=None, run=[], units=[], acts={})
    for _, grid in tables(units):
        for c in grid:
            m = re.search(r'\b0(\d{7})$', text(c[0])) if len(c) >= 6 else None
            if not m:
                continue
            d = docket(m[0])
            if d not in site_of:
                st['reactors_unknown'] += 1
                continue
            s, link = sites[site_of[d]], re.search(r'href="(/[^"#]+)"', c[0])
            s['units'].append([text(c[0])[:m.start()].strip(), 'R', level.get(d), link[1] if link else None])
            s['place'] = s['place'] or text(c[3])
            s['run'] += [x for x in [company(text(c[4]))] if x and x not in s['run']]
            st['reactors'] += 1
    for _, grid in tables(decom):
        for c in grid:
            for d in dockets(text(c[2])) if len(c) == 6 else ():
                if d not in site_of:
                    st['reactors_unknown'] += 1
                    continue
                s, link = sites[site_of[d]], re.search(r'href="(/[^"#]+)"', c[0])
                s['units'].append([text(c[0]), 'D', None, link[1] if link else None])
                s['place'] = s['place'] or text(c[5])
                st['reactors_shut'] += 1
    for _, grid in tables(fuel):
        for c in grid:
            m = re.search(r'\((0\d{7})\)', text(c[0])) if len(c) == 3 else None
            if not m:
                continue
            if m[1] not in FUELS:
                st['fuel_unknown'] += 1
                continue
            f, state, _ = FUELS[m[1]]
            sites[m[1]] = {'title': text(c[0]).split(' [')[0], 'kind': 'F', 'fips': f, 'state': state, 'place': text(c[1]), 'run': [], 'units': [], 'acts': {}}
    named, seen, last = [], set(), {}
    gone = set()                                             # cases the NRC later withdrew are left out altogether
    for kind, hs in pages.items():
        for h in hs:
            for _, grid in tables(h):
                a = None
                for cells in grid:
                    a = action(kind, cells, a) or a
                    if a and a['gone']:
                        gone.add((a['id'], a['name']))
    for kind, hs in pages.items():
        for h in hs:
            for before, grid in tables(h):
                ds = dockets(before.split('Docket')[-1]) if 'Docket' in before else []
                a = None
                for cells in grid:
                    a, prev = action(kind, cells, a), a
                    if not a or (a['id'], a['name'], a['date'], a['type']) in seen:
                        a = a or prev
                        continue
                    seen.add((a['id'], a['name'], a['date'], a['type']))
                    if (a['id'], a['name']) in gone:
                        st['withdrawn'] += 1
                        continue
                    st['actions_' + kind] += 1
                    st['no_date'] += not a['date']
                    if kind == 'reactor':
                        k = next((site_of[d] for d in ds if d in site_of), None)
                        st['actions_elsewhere'] += k is None         # research reactors, and plants that are gone
                    else:
                        k = next((d for d, (_, _, rx) in FUELS.items() if kind == 'fuel' and rx and d in sites and re.search(rx, f"{a['name']} {a['state'] or ''}", re.I)), None)
                    row = [a['id'], a['date'], a['type'], a['sev'], a['fine'], a['link']]
                    if k is not None:
                        sites[k]['acts'].setdefault((a['id'], a['type'], a['date']), row)
                    nm = company(a['name']) if kind != 'reactor' else None
                    if kind != 'reactor':
                        st['names_withheld'] += not nm
                    if nm:
                        s = sites.get(k) or {}
                        if s and nm not in s['run'] and (a['date'] or '') > last.get(k, ''):
                            last[k], s['run'] = a['date'], [nm]          # the newest action has the licensee's full name
                        named.append(dict.fromkeys(ALL_COLS, None) | {'id': a['id'], 'viol': 1, 'site': 0, 'name': nm, 'kind': kind[0].upper(), 'state': a['state'] or s.get('state') or '', 'fips': s.get('fips'),
                                     'date': a['date'] or '', 'type': a['type'], 'sev': a['sev'], 'fine': a['fine'], 'counted': 0, 'link': a['link'], 'title': s.get('title'), 'actions': 0, 'fined': 0})
    top = {}                                                  # a fine proposed and then ordered is one fine
    for r in named:
        if r['fine'] > (top.get((r['name'], r['id'])) or {'fine': 0})['fine']:
            top[r['name'], r['id']] = r
    for r in top.values():
        r['counted'] = r['fine']
    listed, counts = defaultdict(list), {}
    for k, s in sites.items():
        if not s['units'] and s['kind'] != 'F':
            continue
        if s['kind'] == 'P' and all(u[1] == 'D' for u in s['units']):
            s['kind'] = 'D'
        own, same = defaultdict(dict), {EC.legal(x, ()) or x: x for x in s['run']}        # 'X, LLC' and 'X LLC' are one name
        for nm, pct, g in (eia.get(k) or {}).get('owners', []):
            nm = company(nm)
            if nm:
                own[same.setdefault(EC.legal(nm, ()) or nm, nm)][g] = pct
        n_units = len((eia.get(k) or {}).get('units', {}))
        owners = []
        for nm, by in own.items():
            v = sorted(set(by.values()))
            some = '' if len(by) == n_units else 'unit ' + ', '.join(sorted(by))
            owners.append([nm, 'W', f'{v[0]:.1%}'.replace('.0%', '%') if len(v) == 1 else f'{v[0]:.1%} to {v[-1]:.1%}'.replace('.0%', '%'), some or None, v[-1]])
        owners.sort(key=lambda o: (-o[4], o[0]))
        acts = sorted(s['acts'].values(), key=lambda a: a[1] or '', reverse=True)
        fines = defaultdict(int)
        for a in acts:                                        # a fine proposed and then ordered is one fine
            fines[a[0]] = max(fines[a[0]], a[4])
        col = max((u[2] or 0 for u in s['units']), default=0) or None
        x = {'site': str(k), 'title': s['title'], 'kind': s['kind'], 'place': s['place'], 'name': s['run'][0] if s['run'] else None, 'named_on': last.get(k) if s['kind'] == 'F' else None, 'units': s['units'], 'column': col, 'owners': [o[:4] for o in owners],
             'actions': len(acts), 'serious': sum(1 for a in acts if a[3] and re.search(r'Red|Yellow|SL I\b|SL II\b', a[3])), 'fined': sum(fines.values()), 'acts': acts}
        roles = defaultdict(str)
        for nm in s['run']:
            roles[nm] += 'L' if s['kind'] == 'F' else 'O'
        for o in owners:
            roles[o[0]] += 'W'
        pct = {o[0]: o[2] + (f' ({o[3]})' if o[3] else '') for o in owners}
        for nm, r in roles.items():
            named.append(dict.fromkeys(ALL_COLS, None) | {'id': 's-' + str(k), 'site': 1, 'viol': 0, 'name': nm, 'title': s['title'], 'roles': r, 'pct': pct.get(nm), 'kind': s['kind'], 'state': s['state'], 'fips': s['fips'],
                         'column': col, 'actions': len(acts), 'fined': x['fined'], 'date': '', 'fine': 0, 'counted': 0})
        st['sites'] += 1
        st['running'] += s['kind'] == 'P'
        st['site_actions'] += len(acts)
        st['site_fined'] += x['fined']
        st['watched'] += (col or 0) > 1
        st['no_owner'] += s['kind'] == 'P' and not owners
        if not s['fips']:
            st['no_county'] += 1
            continue
        c = counts.setdefault(s['fips'], dict.fromkeys(COUNTS, 0))
        for key, v in zip(COUNTS, (1, s['kind'] == 'P', len(acts), x['fined'], (col or 0) > 1)):
            c[key] += int(v)
        listed[s['fips']].append([x[c_] for c_ in COLS])
    for v in listed.values():
        v.sort(key=lambda r: ('PDF'.index(r[2]), r[1]))
    st.update(listed=sum(map(len, listed.values())), company_rows=len(named), actions=sum(st['actions_' + k] for k in LISTS), quarter=matrix.get('UpdatedDate'))
    return dict(listed), [[r[c] for c in ALL_COLS] for r in named], counts, dict(st)


def get(url):
    for wait in (5, 20, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': N.UA}), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404 or wait is None:
                raise
        except OSError:
            if wait is None:
                raise
        time.sleep(wait)


def eia_file(cache, age):
    """The newest yearly EIA-860 file: (path, source note)"""
    yr = int(N.TODAY[:4])
    for y in (yr, yr - 1, yr - 2):                            # for a year that isn't out, the site sends a web page, not an error
        try:
            ep, em = N.download('eia860', N.SOURCES['eia860'][1].format(year=y), cache, age)
        except urllib.error.HTTPError:
            continue
        if zipfile.is_zipfile(ep):
            em['year'] = y
            em['title'] = em['title'].format(year=y)
            return ep, em
        os.remove(ep)
    raise RuntimeError('no EIA-860 file found')


def fresh(cache, age):
    """Download and build. -> (listed, named, counts, stats, sources, raw file paths)"""
    keep = os.path.join(cache, 'nrc_pages.json')
    if not (os.path.exists(keep) and time.time() - os.path.getmtime(keep) < age * 86400):
        d = {k: get(u).decode('utf-8', 'replace') for k, u in (('units', UNITS), ('decom', DECOM), ('fuel_sites', FUEL))}
        q = json.loads(get(MATRIX + 'current-quarter.json').decode('utf-8-sig'))['actionmatrix']
        d['matrix'] = json.loads(get(f"{MATRIX}{q['Year']}{q['Abbreviation'].lower()}/action-matrix-summary.json").decode('utf-8-sig'))
        d['quarter'] = f"{q['Year']} {q['Abbreviation']}"
        for k, path in LISTS.items():
            d[k] = []
            for x in 'abcdefghijklmnopqrstuvwxyz':
                u = ACTIONS + path + x
                try:
                    d[k].append(get(u).decode('utf-8', 'replace'))
                except urllib.error.HTTPError:
                    if k != 'materials' or x != 'r':              # that one page has a different address
                        raise
                    d[k].append(get(ACTIONS + 'materials-licensees/r').decode('utf-8', 'replace'))
                time.sleep(0.3)
        with open(keep + '.part', 'w', encoding='utf-8') as f:
            json.dump(d, f)
        os.replace(keep + '.part', keep)
    with open(keep, 'rb') as f:
        b = f.read()
    d = json.loads(b)
    note = {'file': 'nrc_pages.json', 'bytes': len(b), 'sha256': hashlib.sha256(b).hexdigest(), 'pulled': dt.datetime.fromtimestamp(os.path.getmtime(keep), dt.timezone.utc).isoformat(timespec='seconds'), 'raw_published': False}
    yr = int(N.TODAY[:4])
    ep, em = eia_file(cache, age)
    src = {'nrc_list': dict(note, title='NRC: power reactors, plants being decommissioned and fuel plants', url=UNITS),
           'nrc_matrix': dict(note, title='NRC: action matrix, ' + d['quarter'], url=MATRIX_PAGE),
           'nrc_actions': dict(note, title='NRC: escalated enforcement actions since 1996', url=ACTIONS.rstrip('/')), 'eia860': dict(em, api=em['url'], url=EIA_PAGE)}
    _, cty, _ = O.places(cache)
    import coal_permits
    listed, named, counts, st = build(d['units'], d['decom'], d['fuel_sites'], d['matrix'], {k: d[k] for k in LISTS}, shares(ep), homes.county_finder(cty, coal_permits.county_areas(cache, [yr, yr - 1, yr - 2])))
    if st.get('reactors', 0) < 80 or st.get('watched') is None or st.get('actions_reactor', 0) < 600 or st.get('actions_materials', 0) < 1000 or st.get('no_owner', 0) > 5 or st.get('no_county', 0) > 3:
        raise RuntimeError(f'the nuclear files look incomplete: {st}')
    return listed, named, counts, st, src, [ep]


def main(argv):
    nat, cache = argv[1], argv[argv.index('--cache') + 1]
    listed, named, counts, st, src, raw = O.fresh_or_last(fresh, cache, 'nuke', ALL_COLS, COLS)
    size = O.publish(nat, cache, 'nuke', 'nu', listed, named, counts, COLS, ALL_COLS, {'nuke_sites': 0}, src, st,
                     'Power reactors that can run or are being decommissioned, and fuel plants, one row per site. Escalated enforcement actions since 1996 stay with the site, whoever held the licence then. A fine '
                     'proposed and then ordered counts once; withdrawn fines count as none. Owners and shares are as reported to EIA. Individuals are never named.')
    if '--drop-raw' in argv:
        for p in raw:
            os.remove(p)
    N.log('Nuclear:', st, f'{size / 1e6:.2f} MB')


if __name__ == '__main__':
    main(sys.argv)
