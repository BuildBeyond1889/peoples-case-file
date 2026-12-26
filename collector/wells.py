"""Oil and gas wells: who runs them, and how many are active, idle, orphaned or plugged (no key needed).

    python collector/wells.py <nat> --cache <cache> [--drop-raw]

Runs after nuclear.py and before families.py. Writes
  <nat>/we/<FIPS>.json          one row per company with wells in the county
  <nat>/c/<FIPS>.json           adds counts
  <cache>/well_rows.json.gz     the same rows, for the company pages

There is no national file. These are the states whose own well file is free and whose terms allow this use (docs/NATIONWIDE.md has the ones left out, and why).
Each state's wells are added up by company and county; no single well is published. Lease and well names are often a landowner's and are never read.
Status words differ by state. RULES turns each state's own word into one of seven kinds, from the state's own definitions; what they don't settle is 'other'.
People: an operator is named only if plainly a company. The rest are counted, never named, and never written to the cache either.
"""
import csv, gzip, hashlib, json, os, re, shutil, struct, sys, time, urllib.parse, urllib.request, zipfile
import datetime as dt
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_owners  # noqa: E402
import homes  # noqa: E402
import national as N  # noqa: E402
import osha as O  # noqa: E402

KINDS = ('active', 'idle', 'orphan', 'plugged', 'new', 'other')          # X: a permit that never became a well, or a well the state looked for and did not find; not counted
COLS = ['name', 'wells', *KINDS]
ALL_COLS = ['id', 'name', 'state', 'fips', 'wells', *KINDS, 'first', 'viol', 'date']
COUNTS = ('well_total', *('well_' + k for k in KINDS), 'well_none', 'well_private')
FIRST = {'KY'}                       # the file names whoever drilled the well, not who runs it now
ARC = '/query'
HUB = 'https://hub.arcgis.com/api/download/v1/items/{}/csv?layers=0'
SRC = {
    'CA': ('California (CalGEM): oil and gas wells', 'https://gis-cnra.hub.arcgis.com/datasets/ef53080fdf894761858dd1728610b9a0_0', HUB.format('ef53080fdf894761858dd1728610b9a0'), 200000),
    'CO': ('Colorado Energy and Carbon Management Commission: wells', 'https://ecmc.state.co.us/data2.html', 'https://ecmc.state.co.us/documents/data/downloads/gis/WELLS_SHP.ZIP', 110000),
    'KS': ('Kansas Geological Survey: oil and gas wells', 'https://www.kgs.ku.edu/PRS/petroDB.html', HUB.format('514428df866b46c893b6834ff0bf303d'), 450000),
    'KY': ('Kentucky Geological Survey: oil and gas wells', 'https://kygs.uky.edu/data/oilgas', 'https://kgs.uky.edu/ogdata/kyog_dd.zip', 140000),
    'MI': ('Michigan Department of Environment, Great Lakes, and Energy: oil and gas wells', 'https://gis-egle.hub.arcgis.com/search?q=oil%20gas%20mineral%20well%20surface%20locations',
           'https://gisagoegle.state.mi.us/arcgis/rest/services/EGLE/GrmdOpenData/MapServer/10', 80000),
    'ND': ('North Dakota Oil and Gas Division: wells', 'https://gis.dmr.nd.gov/gisdownload.asp', 'https://gis.dmr.nd.gov/downloads/oilgas/shapefile/OGD_Wells.zip', 38000),
    'NM': ('New Mexico Oil Conservation Division: wells', 'https://ocd-hub-nm-emnrd.hub.arcgis.com/datasets/387f397ebf164c7aa6a752aac7d22b17_0',
           'https://gis.emnrd.nm.gov/arcgis/rest/services/OCDView/Wells_Public/FeatureServer/0', 125000),
    'OH': ('Ohio Division of Oil and Gas Resources Management: wells', 'https://gis.ohiodnr.gov/arcgis/rest/services/DOG_Services/Oilgas_Wells_public/MapServer',
           'https://gis.ohiodnr.gov/arcgis/rest/services/DOG_Services/Oilgas_Wells_public/MapServer/0', 220000),
    'OK': ('Oklahoma Corporation Commission: wells', 'https://oklahoma.gov/occ/divisions/oil-gas/oil-gas-data.html',
           'https://oklahoma.gov/content/dam/ok/en/occ/documents/og/ogdatafiles/rbdms-wells.csv', 400000),
    'UT': ('Utah Division of Oil, Gas and Mining: wells (through UGRC, CC BY 4.0)', 'https://gis.utah.gov/products/sgid/energy/oil-gas-wells/',
           'https://services.arcgis.com/ZzrwjTRez6FJiOq4/arcgis/rest/services/viewAGRC_WellData_Surf/FeatureServer/0', 36000),
    'WV': ('West Virginia Department of Environmental Protection: oil and gas wells', 'https://dep.wv.gov/oil-and-gas/databaseinfo/Pages/default.aspx',
           'https://tagis.dep.wv.gov/arcgis/rest/services/WVDEP_enterprise/oil_gas/MapServer/7', 105000),
    'WY': ('Wyoming State Geological Survey: Oil and Gas Conservation Commission wells', 'https://portal.wsgs.wyo.gov/ags/rest/services/OilGas/Data_layers/MapServer',
           'https://portal.wsgs.wyo.gov/ags/rest/services/OilGas/Data_layers/MapServer', 180000),
}
NAME = {'CA': 'California', 'CO': 'Colorado', 'KS': 'Kansas', 'KY': 'Kentucky', 'MI': 'Michigan', 'OH': 'Ohio', 'WV': 'West Virginia', 'ND': 'North Dakota', 'NM': 'New Mexico', 'OK': 'Oklahoma', 'UT': 'Utah', 'WY': 'Wyoming'}


def say(**kinds):
    """active='A B' -> {'A': 'active', 'B': 'active'}; '|' separates words that have spaces."""
    return {w.strip(): k for k, v in kinds.items() for w in (v.split('|') if '|' in v else [v] if ' ' in v and v != v.upper() else v.split())}


# Oklahoma: the state's data dictionary. NE: inspectors "did not find a well at the location reported". SFAW, SFFO, STFD: on the list to be plugged with state money.
OK = say(active='AC ACRT', idle='TA SIFORDER', orphan='OR STFD SFAW SFFO', plugged='PA PAFF PASF PASUR PASURSF', new='DUC ND SP', X='EX NE')
# North Dakota: Well Status Designations Guide. AB: a year without production, must be plugged or restarted. PNC, PNS, EXP: permit cancelled, suspended, expired.
ND = say(active='A', idle='IA AB TA TAI TAO TASC TATD', plugged='PA DRY', new='LOC DRL NC NCW', X='PNC PNS EXP')
# Colorado: the commission's facility status codes. AL: a location given up before drilling. DA: dry and abandoned.
CO = say(active='AC IJ PR', idle='SI TA SO', plugged='PA DA AB', new='AP DG WO', X='AL EP XX')
# Ohio: the groups in the legend of the state's own map. "Unknown status", "Well Drilled" and "Historical Production Well" stay 'other'.
OH = say(active='Producing|Active Injection|Storage Well', idle='Shut in|Temporarily Abandoned|Drilled, Inactive|Temporary Inactive Well Status 1st Year|Temporary Inactive Well Status 2nd Year|Temporary Inactive Well Status 3rd Year',
         orphan='Orphan Well - Ready|Orphan Well - Pending', plugged='Plugged and Abandoned|Final Restoration|Lost Hole|Replugged Well|Dry and Abandoned', new='Well Permitted|Drilling', X='Expired Permit|Permit Expired|Field Inspected, Well Not Found')
MI = say(active='Producing|Active', idle='Shut_In|Temporarily Abandoned|Injection Suspended|Suspended Operations', orphan='Orphan|', plugged='Plugging Approved|Plugging Completed', new='Well Completed|Drilling Completed|Permitted Well', X='Terminated Permit|')
# West Virginia: "Abandoned Well" is one that has not produced for a year and is not plugged
WV = say(active='Active Well|', idle='Shutin|Future Use|Abandoned Well', plugged='Plugged|', new='Permit Issued|Under Construction', X='Permit Application|Never Drilled|Never Issued|Unlocatable|Duplicate API|Reverted Mine Vent')
RANK = {k: i for i, k in enumerate(('active', 'orphan', 'idle', 'new', 'plugged', 'other', 'X'))}
# Wyoming: the legend of the state survey's map
WY = say(active='AI FL PG PO PR PS PL GL GS', idle='SI TA DR SO NI DW', plugged='PA SR DH', new='AP WP SP DP', X='EP NO WD ND')
WY_ORPHAN = re.compile(r'^(?:[A-Z]O|O[DGI])$')
CA = say(active='Active|', idle='Idle|', plugged='Plugged|PluggedOnly', new='New|', X='Canceled|')
NM = say(active='Active|', idle='Temporary Abandonment|Temporary Abandonment (expired)', orphan='Reclamation Fund Approved|Reclamation Fund Pending', plugged='Plugged (site released)|Plugged (not released)|Dry Hole',
         new='New|', X='Cancelled|Never Drilled')
UT = say(active='Producing|Active|Producing oil or gas zone or lateral/Active Injection zone or lateral', idle='Shut-in|Inactive|Temporarily-abandoned', plugged='Plugged & Abandoned|',
         new='Approved Permit|New Permit|Drilling|Drilling Operations Suspended|Drilling Operations Suspended Conductor', X='Location Abandoned - APD rescinded|Returned APD (Unapproved)')
KS = say(active='Producing|Authorized Injection Well|Authorized Inj Well Split From Prior Dkt|Converted to Producing Well', idle='Inactive Well|', new='Approved Intent to Drill|Spudded',
         plugged='Plugged and Abandoned|KCC Fee Fund Plugging|Plugged with Federal Funds|Re-Plugged (non Fee-Fund)', X='Expired Intent to Drill (C-1)|Cancelled API Number')


def ks(status, kind, plugged):
    """Kansas keeps the last event as the status, so an old permit can still read 'approved' on a well its own type or plug date says is plugged."""
    return 'plugged' if plugged or kind.endswith('P&A') or kind == 'D&A' else KS.get(status, 'other')


def ky(result, plugged):
    """Kentucky says how a well was first completed, not how it stands now: only plugging is certain."""
    return 'plugged' if plugged or result == 'D&A' else 'X' if result == 'TRM' else 'other'


def wy(cls, status):
    k = WY.get((status or '').strip().upper(), 'other')
    return 'orphan' if WY_ORPHAN.match((cls or '').strip()) and k not in ('plugged', 'X') else k


# what a state writes when no operator is on record, or when the "operator" is its own plugging programme
NOBODY = re.compile(r'^\W*$|^HISTORIC OWNER|^UNREGISTERED OWNER|^OPERATOR UNKNOWN|OTC/OCC|^STATE FUND|PRE-ONGARD|^UNKNOWN|^NONE\b|^N/?A$|^NOT (?:ASSIGNED|AVAILABLE|LISTED|KNOWN)|^NO (?:OPERATOR|COMPANY|NAME|RECORD)|^UNAVAILABLE|^OPERATOR (?:UNKNOWN|NOT)|^CONFIDENTIAL$|^ORPHAN|^COMPANY NOT LICENSED', re.I)


WHERE = {'Dona Ana': 'Doña Ana'}


# ------------------------------------------------------------------ reading ----
def dbf(blob):
    n, head, size = struct.unpack('<IHH', blob[4:12])
    cols, o = [], 32
    while blob[o] != 13:
        cols.append((blob[o:o + 11].split(b'\0')[0].decode(), blob[o + 16]))
        o += 32
    for i in range(n):
        p, d = head + i * size + 1, {}
        for k, w in cols:
            d[k] = blob[p:p + w].decode('utf-8', 'replace').strip()
            p += w
        yield d


def shape(path):
    z = zipfile.ZipFile(path)
    return dbf(z.read(next(n for n in z.namelist() if n.lower().endswith('.dbf'))))


def table(path):
    with open(path, encoding='utf-8-sig', errors='replace', newline='') as f:
        for r in csv.DictReader(f):
            yield {k: (v or '').strip() for k, v in r.items() if k}


def pages(path):
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        for r in json.load(f):
            yield {k: '' if v is None else str(v).strip() for k, v in r.items()}


def once(rows):
    """(well, operator, county, kind): a well with several rows (one per permit, side hole or zone) counts once, as its most active one."""
    best = {}
    for i, (w, *r) in enumerate(rows):
        w = w or i
        if w not in best or RANK[r[2]] < RANK[best[w][2]]:
            best[w] = r
    return iter(best.values())


def read(st, path):
    """(operator, county, kind) for every row of the state's file"""
    if st == 'OK':
        return ((r['OPERATOR'], r['COUNTY'], OK.get(r['WELLSTATUS'], 'other')) for r in table(path))
    if st == 'CA':
        return ((r['OperatorName'], r['CountyName'], CA.get(r['WellStatus'], 'other')) for r in table(path))
    if st == 'KS':
        return ((r['Current Operator'], r['County'], ks(r['Status'], r['Well Type'], r['Plug Date'])) for r in table(path))
    if st == 'ND':
        return ((r['operator'], r['County'], ND.get(r['status'], 'other')) for r in shape(path))
    if st == 'KY':
        return ((r['Org_Oper'], r['County'], ky(r['Org_Result'], r['Plug_Date'] or r['Plug_Afdvt'])) for r in shape(path))
    if st == 'NM':
        return ((r['ogrid_name'], r['county'], NM.get(r['status'], 'other')) for r in pages(path))
    if st == 'UT':
        return ((r['Operator'], r['County'], UT.get(r['WellStatus'], 'other')) for r in pages(path))
    if st == 'CO':
        return ((r['Operator'], '#' + r['API_County'].zfill(3), CO.get(r['Facil_Stat'], 'other')) for r in shape(path))
    if st == 'OH':
        return once((r['API_WELLNO'], r['CO_NAME'], r['WL_CNTY'], OH.get(r['WL_STATUS_DESC'], 'other')) for r in pages(path))
    if st == 'WV':
        return once((r['api'], r['respparty'], '#' + r['county'].zfill(3), WV.get(r['wellstatus'], 'other')) for r in pages(path))
    if st == 'MI':                                             # Part 625: test holes and brine or mineral wells, not oil and gas
        return once((r['PermitNumber'] or r['WellID'], r['CompanyName'], r['CountyName'], 'X' if r['WellType'].startswith('Part 625') else MI.get(r['TopWellStatus'].split(' - Part')[0].split('- Part')[0], 'other')) for r in pages(path))
    return ((r['COMPANY'], r['COUNTYTXT'], wy(r['WELL_CLASS'], r['STATUS'])) for r in pages(path))


FIELDS = {'MI': 'OBJECTID,WellID,PermitNumber,CompanyName,CountyName,WellType,TopWellStatus', 'OH': 'OBJECTID,API_WELLNO,CO_NAME,WL_CNTY,WL_STATUS_DESC', 'WV': 'objectid,api,respparty,county,wellstatus',
          'NM': 'OBJECTID,ogrid_name,county,status', 'UT': 'OBJECTID,Operator,County,WellStatus', 'WY': 'OBJECTID,COMPANY,COUNTYTXT,WELL_CLASS,STATUS'}
STEP = {'MI': 2000, 'OH': 1000, 'WV': 3000, 'NM': 6000, 'UT': 2000, 'WY': 30000}


def ask(url, **q):
    for wait in (5, 20, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(url + '?' + urllib.parse.urlencode(dict(q, f='json')), headers={'User-Agent': N.UA}), timeout=90) as r:
                d = json.load(r)
            if 'error' not in d:
                return d
            err = RuntimeError(str(d['error'])[:200])
        except (OSError, ValueError) as e:
            err = e
        if wait is None:
            raise err
        time.sleep(wait)


def layer(st, url, path):
    """A map service's rows, only the fields we use, three requests at a time. -> a note on the copy's date, or None"""
    note = None
    if st == 'WY':                                             # the layer's name has the date of the copy
        x = next(x for x in ask(url)['layers'] if re.search(r'\d{4} well download', x['name']))
        url, note = f"{url}/{x['id']}", re.match(r'(.*\d{4}) well', x['name'])[1]
    n, oid = ask(url + ARC, where='1=1', returnCountOnly='true')['count'], FIELDS[st].split(',')[0]

    def part(o):
        return [x['attributes'] for x in ask(url + ARC, where='1=1', outFields=FIELDS[st], returnGeometry='false', orderByFields=oid, resultOffset=o, resultRecordCount=STEP[st])['features']]
    with ThreadPoolExecutor(3) as p:
        rows = [r for v in p.map(part, range(0, n, STEP[st])) for r in v]
    if len({r[oid] for r in rows}) != n:
        raise RuntimeError(f'{st}: {len(rows)} rows of {n}')
    with gzip.open(path + '.part', 'wt', encoding='utf-8') as f:
        json.dump(rows, f)
    os.replace(path + '.part', path)
    return note


def fetch(st, d, age):
    """The state's file -> (path, note of the copy's date)"""
    url = SRC[st][2]
    p = os.path.join(d, st + ('.json.gz' if st in FIELDS else '.zip' if url.lower().endswith('.zip') else '.csv'))
    note = p + '.note'
    if not (os.path.exists(p) and time.time() - os.path.getmtime(p) < age * 86400):
        if st in FIELDS:
            v = layer(st, url, p)
            with open(note, 'w', encoding='utf-8') as f:
                f.write(v or '')
        else:
            for wait in (20, 60, None):                          # the map hub may first have to make the file
                try:
                    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': N.UA}), timeout=300) as r, open(p + '.part', 'wb') as f:
                        shutil.copyfileobj(r, f, 1 << 22)
                    if os.path.getsize(p + '.part') < 1e6:
                        raise RuntimeError(f'{st}: the file is not ready')
                    break
                except (OSError, RuntimeError):
                    if wait is None:
                        raise
                    time.sleep(wait)
            os.replace(p + '.part', p)
    return p, (open(note, encoding='utf-8').read() if os.path.exists(note) else '') or None


# ------------------------------------------------------------------ building ----
CODE = {'CO': '08', 'WV': '54'}                                 # these two files give a county's census code


def add_up(st, rows, find):
    """rows: (operator, county, kind). -> {'rows': [[fips, name or None, {kind: n}]], 'private': {fips: n}, 'none': {fips: n}, ...}"""
    by, private, none, stats, names, places = defaultdict(Counter), Counter(), Counter(), Counter(), {}, {}
    for op, county, kind in rows:
        stats['rows'] += 1
        if kind == 'X':
            stats['never_wells'] += 1
            continue
        if county not in places:
            places[county] = CODE[st] + county[1:] if county[:1] == '#' else find(st, WHERE.get(county) or re.sub(' Offshore$', '', county), None, None)      # California: 'Los Angeles Offshore' is the sea off that county
        f = places[county]
        if not f:
            stats['no_county'] += 1
            continue
        op = re.sub(r'\s+', ' ', op).strip()
        if op not in names:
            names[op] = '' if NOBODY.search(op) else epa_owners.company_name(N.clean(op) or '') if '\ufffd' not in op and not re.search(r'\b(trustees?|estate of|executor|et ?al)\b', op, re.I) else None
        nm = names[op]
        stats['wells'] += 1
        if not nm:
            (none if nm == '' else private)[f] += 1
            stats['no_operator' if nm == '' else 'names_withheld'] += 1
        by[f, nm or None][kind] += 1
    return {'rows': [[f, nm, dict(c)] for (f, nm), c in sorted(by.items(), key=lambda x: (x[0][0], x[0][1] or ''))], 'private': dict(private), 'none': dict(none), 'stats': dict(stats)}


def build(states):
    """{state: add_up's answer} -> (rows by county, company rows, counts by county, stats)"""
    listed, named, counts = defaultdict(list), [], {}
    st = {'by_state': {}, 'states': sorted(states)}
    for s, d in sorted(states.items()):
        tot = Counter()
        for f, nm, c in d['rows']:
            n = sum(c.values())
            k = counts.setdefault(f, dict.fromkeys(COUNTS, 0))
            k['well_total'] += n
            for x in KINDS:
                k['well_' + x] += c.get(x, 0)
                tot[x] += c.get(x, 0)
            tot['wells'] += n
            if not nm:
                continue
            v = [c.get(x, 0) for x in KINDS]
            listed[f].append([nm, n, *v])
            i = f + '-' + hashlib.sha256(nm.encode()).hexdigest()[:8]
            named.append([i, nm, s, f, *([0] * 7 + [n] if s in FIRST else [n, *v, 0]), 0, ''])
        for key in ('private', 'none'):
            for f, n in d[key].items():
                counts[f]['well_' + key] += n
        st['by_state'][s] = dict(d['stats'], **tot, date=d.get('date'))
    for v in listed.values():
        v.sort(key=lambda r: (-r[1], r[0]))
    for k in ('rows', 'wells', 'never_wells', 'no_county', 'no_operator', 'names_withheld'):
        st[k] = sum(x.get(k, 0) for x in st['by_state'].values())
    st.update(orphan=sum(x.get('orphan', 0) for x in st['by_state'].values()), listed=len(named), company_rows=len(named), counties=len(counts))
    return dict(listed), named, counts, st


def one(st, d, age, find):
    """One state: a new count, or its last good one if the state's site can't be read (at most O.KEEP_DAYS old)."""
    keep = os.path.join(d, st + '_sums.json.gz')
    try:
        p, note = fetch(st, d, age)
        x = add_up(st, read(st, p), find)
        if x['stats']['rows'] < SRC[st][3] or x['stats'].get('wells', 0) < x['stats']['rows'] / 2 or x['stats'].get('no_county', 0) > x['stats']['rows'] / 50:
            raise RuntimeError(f"{st}: the file looks incomplete: {x['stats']}")
        h = hashlib.sha256()
        with open(p, 'rb') as f:
            for b in iter(lambda: f.read(1 << 22), b''):
                h.update(b)
        x.update(date=note, source={'title': SRC[st][0] + (f', copy of {note}' if note else ''), 'url': SRC[st][1], 'api': SRC[st][2], 'file': os.path.basename(p), 'bytes': os.path.getsize(p), 'sha256': h.hexdigest(),
                                    'pulled': dt.datetime.fromtimestamp(os.path.getmtime(p), dt.timezone.utc).isoformat(timespec='seconds'), 'raw_published': False})
        with gzip.open(keep + '.part', 'wt', encoding='utf-8') as f:
            json.dump(x, f, ensure_ascii=False)
        os.replace(keep + '.part', keep)
        return x, [p]
    except Exception as e:
        if not os.path.exists(keep):
            N.log(f'wells: {st} left out: {e!r}')
            return None, []
        with gzip.open(keep, 'rt', encoding='utf-8') as f:
            x = json.load(f)
        if time.time() - dt.datetime.fromisoformat(x['source']['pulled']).timestamp() > O.KEEP_DAYS * 86400:
            N.log(f'wells: {st} left out, its last copy is too old: {e!r}')
            return None, []
        N.log(f"wells: {st} using the copy of {x['source']['pulled'][:10]}: {e!r}")
        for r in x['rows']:                                     # today's name rule, not the one it was saved under
            nm = r[1] and epa_owners.company_name(r[1])
            if r[1] and nm != r[1]:
                r[1] = None
                x['private'][r[0]] = x['private'].get(r[0], 0) + sum(r[2].values())
        return x, []


def fresh(cache, age):
    """Download and build. -> (listed, named, counts, stats, sources, raw file paths)"""
    d = os.path.join(cache, 'wells')
    os.makedirs(d, exist_ok=True)
    yr = int(N.TODAY[:4])
    p, _ = N.first_available('gaz', [yr, yr - 1, yr - 2], cache, 60)
    find = homes.county_finder(N.counties(p)[0])
    with ThreadPoolExecutor(4) as pool:
        got = dict(zip(SRC, pool.map(lambda s: one(s, d, age, find), SRC)))
    states = {s: x for s, (x, _) in got.items() if x}
    if len(states) < 4:
        raise RuntimeError(f'only {len(states)} states could be read')
    listed, named, counts, st = build(states)
    return listed, named, counts, st, {'wells_' + s.lower(): x['source'] for s, x in states.items()}, [q for _, v in got.values() for q in v]


def main(argv):
    nat, cache = argv[1], argv[argv.index('--cache') + 1]
    listed, named, counts, st, src, raw = O.fresh_or_last(fresh, cache, 'well', ALL_COLS, COLS)
    size = O.publish(nat, cache, 'well', 'we', listed, named, counts, COLS, ALL_COLS, {'well_total': 0}, src, st,
                     "Wells in each state's own oil and gas well file, added up by company and county. Status is the state's, put into seven kinds. Permits that never became a well are left out. "
                     'Kentucky names who first drilled a well, not who runs it now. Operators are named only when plainly a company; the others are counted.')
    if '--drop-raw' in argv:
        for p in raw:
            os.remove(p)
    N.log('Wells:', {k: v for k, v in st.items() if k != 'by_state'}, f'{size / 1e6:.2f} MB')


if __name__ == '__main__':
    main(sys.argv)
