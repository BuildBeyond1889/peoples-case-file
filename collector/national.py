#!/usr/bin/env python3
"""National federal layer (docs/NATIONWIDE.md, Phase A).

Downloads each national file once, builds everything nationally, then writes one small JSON per county
plus a county index, a company search index and a meta file:

    <out>/meta.json            sources (URL, bytes, SHA-256, pulled), counts, rules, column lists
    <out>/counties.json        one row per county: FIPS, name, state, centre, counts
    <out>/c/<FIPS>.json        that county's EPA sites, mines, toxic-release reporters, water systems
    <out>/search.json          companies: MSHA operators/controllers (organizations only), TRI parent companies

Joins use official IDs only (FRS registry ID, MSHA mine ID, TRI facility ID, PWSID, county FIPS).
Privacy: only whitelisted columns are read from each file. No person-contact field (names of contacts,
e-mails, phones, mailing addresses) is ever read; MSHA controllers who are individuals appear only as listed by
MSHA, labelled as individuals, and are left out of the search index.

Usage: python collector/national.py OUT_DIR [--cache DIR]
The cache holds the downloaded national files (outside the site). Files already in the cache and younger than
NAT_MAX_AGE_DAYS (default 6) are reused.
"""
import csv, datetime as dt, hashlib, io, json, math, os, re, sys, time, urllib.parse, urllib.request, zipfile
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import privacy  # noqa: E402  (D6 suppressions: applied to every county file before it is written)

csv.field_size_limit(10 ** 9)
TODAY = dt.date.today().isoformat()
UA = 'PeoplesCaseFile/0.3 (public-records research; https://github.com/BuildBeyond1889/peoples-case-file)'
CUT5 = str(int(TODAY[:4]) - 5) + TODAY[4:]

SOURCES = {
    'echo': ('EPA ECHO Exporter (national)', 'https://echo.epa.gov/files/echodownloads/echo_exporter.zip'),
    'msha_mines': ('MSHA Mines', 'https://arlweb.msha.gov/OpenGovernmentData/DataSets/Mines.zip'),
    'msha_history': ('MSHA Controller/Operator History', 'https://arlweb.msha.gov/OpenGovernmentData/DataSets/ControllerOperatorHistory.zip'),
    'msha_viol': ('MSHA Violations', 'https://arlweb.msha.gov/OpenGovernmentData/DataSets/Violations.zip'),
    'tri': ('EPA TRI Basic Data File (national)', 'https://data.epa.gov/efservice/downloads/tri/mv_tri_basic_download/{year}_US/csv'),
    'sdwa': ('EPA ECHO drinking water (SDWA) national download', 'https://echo.epa.gov/files/echodownloads/SDWA_latest_downloads.zip'),
    'gaz': ('Census Gazetteer, counties', 'https://www2.census.gov/geo/docs/maps-data/data/gazetteer/{year}_Gazetteer/{year}_Gaz_counties_national.zip'),
}
# Raw files with person-contact columns: SHA-256 is published, the file is not (collector/privacy.py CONTACT_FILES).
WITHHELD_RAW = {'sdwa'}

FLAG_LABELS = {
    'serious_no_enforcement': 'Serious noncompliance, no formal enforcement',
    'violations_no_penalty': 'Repeated violations, no enforcement response on record',
    'warnings_only': 'Repeated violations, warning letters only',
    'not_inspected': 'Problems on record, not inspected in over 5 years',
    'no_inspection_record': 'Problems on record, no inspection on record',
}
PROGRAMS = (('AIR_FLAG', 'A'), ('NPDES_FLAG', 'W'), ('SDWIS_FLAG', 'D'), ('RCRA_FLAG', 'H'), ('TRI_FLAG', 'T'), ('GHG_FLAG', 'G'))
PROGRAM_LABELS = {'A': 'Air', 'W': 'Water discharge', 'D': 'Drinking water', 'H': 'Hazardous waste', 'T': 'Toxic releases', 'G': 'Greenhouse gas'}

FAC_COLS = ['frs', 'name', 'lon', 'lat', 'city', 'active', 'major', 'programs', 'qtrs_nc', 'formal_5y', 'penalties_5y',
            'last_inspection', 'last_formal', 'snc', 'flags', 'level', 'naics', 'loc_ok', 'county_from',
            'informal_5y', 'status', 'history', 'water_health_5y', 'last_informal', 'last_penalty']
MINE_COLS = ['id', 'name', 'lon', 'lat', 'kind', 'type', 'status', 'status_date', 'operator', 'operator_id', 'controller',
             'controller_id', 'controller_person', 'operators_ever', 'citations', 'sig_sub', 'last5', 'proposed', 'paid',
             'first_citation', 'last_citation', 'loc_ok', 'county_from', 'operator_person']
TRI_COLS = ['tri', 'frs', 'name', 'lon', 'lat', 'city', 'parent', 'foreign_parent', 'year', 'lbs', 'air', 'water',
            'chemicals', 'carcinogen_lbs', 'pfas', 'loc_ok', 'county_from']
WATER_COLS = ['pwsid', 'name', 'population', 'source', 'violations', 'health', 'last5', 'health_last5', 'lead_copper',
              'open', 'latest']


def log(*a):
    print(*a, file=sys.stderr, flush=True)


# ------------------------------------------------------------------ download ----
def download(key, url, cache, max_age_days):
    name = urllib.parse.urlparse(url).path.rstrip('/').rsplit('/', 1)[-1]
    if name == 'csv':                                    # TRI: .../2024_US/csv
        name = url.rstrip('/').rsplit('/', 2)[-2] + '.csv'
    path = os.path.join(cache, name)
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < max_age_days * 86400:
        log(f'{key}: reusing {path}')
    else:
        log(f'{key}: downloading {url}')
        req = urllib.request.Request(url, headers={'User-Agent': UA})
        tmp = path + '.part'
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=600) as r, open(tmp, 'wb') as f:
                    while b := r.read(1 << 22):
                        f.write(b)
                break
            except Exception as e:
                log(f'  attempt {attempt + 1} failed: {e!r}')
                if attempt == 3:
                    raise
                time.sleep(20 * (attempt + 1))
        os.replace(tmp, path)
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 22), b''):
            h.update(b)
    return path, {'title': SOURCES[key][0], 'url': url, 'file': name, 'bytes': os.path.getsize(path), 'sha256': h.hexdigest(),
                  'pulled': dt.datetime.fromtimestamp(os.path.getmtime(path), dt.timezone.utc).isoformat(timespec='seconds'),
                  'raw_published': key not in WITHHELD_RAW}


def first_available(key, years, cache, max_age):
    last = None
    for y in years:
        try:
            p, m = download(key, SOURCES[key][1].format(year=y), cache, max_age)
            if os.path.getsize(p) > 10000:
                m['year'] = y
                return p, m
        except Exception as e:
            last = e
            log(f'{key} {y}: not available ({e!r})')
    raise RuntimeError(f'{key}: no year available ({last!r})')


def zip_rows(path, member_pred, delimiter=',', encoding='latin-1'):
    z = zipfile.ZipFile(path)
    name = next(n for n in z.namelist() if member_pred(n))
    with z.open(name) as raw:
        rd = csv.reader(io.TextIOWrapper(raw, encoding=encoding, newline=''), delimiter=delimiter)
        head = [h.strip().upper() for h in next(rd)]
        for rec in rd:
            yield dict(zip(head, (x.strip() for x in rec)))


# ------------------------------------------------------------------ helpers ----
def num(v):
    try:
        return float(str(v).replace('$', '').replace(',', ''))
    except (TypeError, ValueError):
        return None


def inum(v):
    x = num(v)
    return int(x) if x is not None else None


def iso(s):
    """ISO date, or None. Dates before 1970 or after today are typing errors in the source (EPA has inspection
    dates in the year 1016) and are treated as unknown rather than shown."""
    s = (s or '').strip()
    for fmt in ('%m/%d/%Y', '%Y-%m-%d', '%m/%d/%Y %H:%M:%S', '%Y%m%d'):
        try:
            d = dt.datetime.strptime(s[:19], fmt).date().isoformat()
        except ValueError:
            continue
        return d if '1970-01-01' <= d <= TODAY else None
    return None


def lonlat(lat, lon, flip=False):
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if flip and lo > 0:
        lo = -lo                                          # MSHA sometimes stores US longitudes without the minus sign
    if not (-15 < la < 72 and (-180 <= lo < -60 or 140 < lo <= 180)):   # US states and territories (Guam: +144)
        return None
    return round(lo, 5), round(la, 5)


def km(a, b):
    rlat = math.radians((a[1] + b[1]) / 2)
    return math.hypot((a[0] - b[0]) * 111.32 * math.cos(rlat), (a[1] - b[1]) * 110.57)


EMAIL_RX = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
PHONE_RX = re.compile(r'(?<!\d)(?:\(\d{3}\)\s?|\d{3}[-.\s])\d{3}[-.\s]\d{4}(?!\d)')   # same as check_national.PHONE


def clean(s, blank=None):
    """Names as filed, minus contact details typed into them: an e-mail address or a phone-shaped number is
    replaced (an agency field sometimes holds a contact instead of a name). A name that was only a contact
    becomes `blank`."""
    if not s:
        return s or None
    s2 = PHONE_RX.sub('[number withheld]', EMAIL_RX.sub('[e-mail withheld]', s)).strip()
    if s2 != s and not re.sub(r'\[(e-mail|number) withheld\]|[\s,;:/()-]', '', s2):
        return blank
    return s2


# Same list as site/app.js CO_WORDS: a name without any of these is treated as an individual's.
CO_WORDS = re.compile(r'\b(inc|llc|l\.l\.c|co|corp|corporation|company|companies|ltd|limited|lp|llp|plc|holdings?|group|energy|coal|mining|minerals?|resources?|trust|partners|partnership|fuels?|industries|enterprises?|associates|development|properties|land|bank|capital|investments?|ventures?|international|america|usa|services|contracting|construction|trucking|natural|power|steel|materials|global|commodities|operations)\b', re.I)


def is_person(name, mtype=None):
    """MSHA type PERSON, or a name with no company word (MSHA marks some individuals' names as COMPANY)."""
    return (mtype or '').upper().startswith('P') or not CO_WORDS.search(name or '')


def norm(s):
    return re.sub(r'\s+', ' ', re.sub(r'[^A-Z0-9 ]', ' ', (s or '').upper())).strip()


COUNTY_WORDS = re.compile(r'\b(COUNTY|PARISH|BOROUGH|CENSUS AREA|MUNICIPALITY|CITY AND BOROUGH|MUNICIPIO|CITY)\b')


def county_key(state, name):
    return state, COUNTY_WORDS.sub('', norm(name).replace('SAINT', 'ST')).replace(' ', '')


# ------------------------------------------------------------------ counties ----
def counties(gaz_path):
    out, by_name, st_fips = {}, {}, {}
    z = zipfile.ZipFile(gaz_path)
    name = next(n for n in z.namelist() if n.lower().endswith('.txt'))
    text = z.read(name).decode('utf-8-sig')
    rd = csv.reader(io.StringIO(text), delimiter='|' if '|' in text.split('\n', 1)[0] else '\t')
    head = [h.strip().upper() for h in next(rd)]
    for rec in rd:
        r = dict(zip(head, (x.strip() for x in rec)))
        fips = r['GEOID']
        area_km2 = (float(r.get('ALAND') or 0) + float(r.get('AWATER') or 0)) / 1e6
        out[fips] = {'fips': fips, 'name': r['NAME'], 'state': r['USPS'],
                     'center': [round(float(r['INTPTLONG']), 4), round(float(r['INTPTLAT']), 4)],
                     'radius_km': round(math.sqrt(area_km2 / math.pi), 1)}
        by_name[county_key(r['USPS'], r['NAME'])] = fips
        st_fips[r['USPS']] = fips[:2]
    log(f'counties: {len(out)}')
    return out, by_name, st_fips


_BY_STATE = {}


def nearest(cty, st2, xy):
    """County in state st2 (2-digit FIPS) whose centre is nearest xy. Used only when a record's county code is no
    longer current (Connecticut's 2022 planning regions, Alaska's 2019 split), never to override a valid code."""
    if not xy or not st2:
        return None
    if not _BY_STATE:
        for k, c in cty.items():
            _BY_STATE.setdefault(k[:2], []).append(c)
    pool = _BY_STATE.get(st2, []) if st2 else [c for v in _BY_STATE.values() for c in v]
    best = min(pool, key=lambda c: km(xy, c['center']), default=None)
    if not best:
        return None
    lim = max(3 * best['radius_km'], 60) if st2 else 1.2 * best['radius_km']   # no state known: only clearly inside
    return best['fips'] if km(xy, best['center']) <= lim else None


def place_county(cty, by_name, st_fips, code, state, county_name, xy):
    """County FIPS and how it was decided: 'code' (agency county code), 'name' (agency county name),
    'location' (nearest county to the record's coordinates, within its state when known)."""
    if code in cty:
        return code, 'code'
    f = by_name.get(county_key(state, county_name)) if county_name else None
    if f:
        return f, 'name'
    st2 = code[:2] if len(code or '') == 5 and any(k.startswith(code[:2]) for k in st_fips.values()) else st_fips.get(state)
    f = nearest(cty, st2, xy)
    return (f, 'location') if f else (None, None)


def loc_ok(cty, xy):
    """Coordinates inside (or near) their county. Coarse: distance from the county's internal point against the
    radius of a circle with the county's area. Far-off points are kept in the county list but not drawn on the map."""
    if not xy or not cty:
        return 0
    r = cty['radius_km']
    return 1 if km(xy, cty['center']) <= max(2.5 * r, r + 30) else 0


# ------------------------------------------------------------------ EPA sites ----
INSPECTED = set('AWH')     # air, water permits, hazardous waste (RCRA): programs whose inspections EPA's facility data carries


def silence_flags(r, water_health=None, today=None):
    """Silence detector (v2.1, 2026-12-19). A flag is a question worth asking, with its evidence, never an accusation.
    'Silence' means problems on record with NO response on record, so:
      - a warning letter (informal action), formal action or penalty counts as a response only if it falls inside the
        same 3-year window as the quarters out of compliance (EPA's counts cover 5 years; a letter from before the
        violations is not a response to them);
      - inspection flags only for programs whose inspections EPA's facility data carries (not drinking water:
        state sanitary surveys are reported unevenly, so a missing date there is a data gap, not evidence);
      - high priority needs a problem that is still open (EPA's current status is not 'No Violation Identified'),
        and, for drinking-water-only sites, at least one health-based violation (not only missed tests or reports);
      - an impossible date (before 1970 or in the future) is treated as unknown, never as evidence."""
    today = today or TODAY
    win = str(int(today[:4]) - 3) + today[4:]
    flags = []
    qnc = inum(r.get('FAC_QTRS_WITH_NC')) or 0
    snc = r.get('FAC_SNC_FLG') == 'Y'
    formal = inum(r.get('FAC_FORMAL_ACTION_COUNT')) or 0
    pen = num(r.get('FAC_TOTAL_PENALTIES')) or 0
    in_win = lambda k: (iso(r.get(k)) or '') >= win
    formal_w = formal and in_win('FAC_DATE_LAST_FORMAL_ACTION')
    pen_w = pen and in_win('FAC_DATE_LAST_PENALTY')
    informal_w = (inum(r.get('FAC_INFORMAL_COUNT')) or 0) and in_win('FAC_DATE_LAST_INFORMAL_ACTION')
    raw_last = (r.get('FAC_DATE_LAST_INSPECTION') or '').strip()
    last = iso(raw_last)
    days = (dt.date.fromisoformat(today) - dt.date.fromisoformat(last)).days if last else None
    progs = {c for k, c in PROGRAMS if r.get(k) == 'Y'}
    resolved = (r.get('FAC_COMPLIANCE_STATUS') or '').strip().startswith('No Violation')
    paperwork_only = progs == {'D'} and water_health == 0
    if snc and formal == 0:
        flags.append('serious_no_enforcement')
    if qnc >= 4 and not formal_w and not pen_w:
        flags.append('warnings_only' if informal_w else 'violations_no_penalty')
    if qnc >= 4 and progs & INSPECTED:
        if days is not None and days > 5 * 365:
            flags.append('not_inspected')
        elif not raw_last:                               # a date that exists but is impossible: unknown, not "none"
            flags.append('no_inspection_record')
    level = 0
    if flags:
        level = 1
        if not resolved and not paperwork_only and (
                'serious_no_enforcement' in flags or ('violations_no_penalty' in flags and qnc >= 8) or 'not_inspected' in flags):
            level = 2
    return flags, level


def epa_sites(path, cty, by_name, st_fips, water_health=None):
    water_health = water_health or {}
    by_county, frs_fips, stats = defaultdict(list), {}, Counter()
    for r in zip_rows(path, lambda n: n.upper().endswith('.CSV')):
        stats['rows'] += 1
        active = r.get('FAC_ACTIVE_FLAG') == 'Y'
        formal = inum(r.get('FAC_FORMAL_ACTION_COUNT')) or 0
        pen = num(r.get('FAC_TOTAL_PENALTIES')) or 0
        enf = formal or pen or (inum(r.get('FAC_PENALTY_COUNT')) or 0) or (inum(r.get('FAC_INFORMAL_COUNT')) or 0)
        f = (r.get('FAC_DERIVED_STCTY_FIPS') or r.get('FAC_FIPS_CODE') or '').strip()
        xy = lonlat(r.get('FAC_LAT'), r.get('FAC_LONG'))
        f, how = place_county(cty, by_name, st_fips, f, r.get('FAC_STATE'), r.get('FAC_COUNTY'), xy)
        stats['county_by_' + str(how)] += 1
        if not f:
            stats['no_county'] += 1
            continue
        frs = r.get('REGISTRY_ID')
        frs_fips[frs] = f
        if not active and not enf:
            stats['inactive_no_enforcement'] += 1
            by_county[f].append(None)                    # counted, not listed
            continue
        wh = None
        ids = (r.get('SDWA_IDS') or '').split()
        if ids and any(i in water_health for i in ids):
            wh = sum(water_health.get(i, 0) for i in ids)
        flags, level = silence_flags(r, wh) if active else ([], 0)
        naics = (r.get('FAC_NAICS_CODES') or '').split()
        by_county[f].append([
            frs, clean(r.get('FAC_NAME'), 'EPA-regulated site (name on record withheld: it held contact details)'), xy[0] if xy else None, xy[1] if xy else None, clean((r.get('FAC_CITY') or '').title()),
            1 if active else 0, 1 if r.get('FAC_MAJOR_FLAG') == 'Y' else 0,
            ''.join(c for k, c in PROGRAMS if r.get(k) == 'Y'),
            inum(r.get('FAC_QTRS_WITH_NC')) or 0, formal, round(pen), iso(r.get('FAC_DATE_LAST_INSPECTION')),
            iso(r.get('FAC_DATE_LAST_FORMAL_ACTION')), 1 if r.get('FAC_SNC_FLG') == 'Y' else 0, flags, level,
            naics[0] if naics else None, loc_ok(cty.get(f), xy), how[0],
            inum(r.get('FAC_INFORMAL_COUNT')) or 0, (r.get('FAC_COMPLIANCE_STATUS') or '').strip() or None,
            (r.get('FAC_3YR_COMPLIANCE_HISTORY') or '').replace(' ', '_') or None, wh,
            iso(r.get('FAC_DATE_LAST_INFORMAL_ACTION')), iso(r.get('FAC_DATE_LAST_PENALTY'))])
        stats['listed'] += 1
        stats['flagged'] += bool(flags)
        stats['high'] += level == 2
    log('EPA sites:', dict(stats))
    return by_county, frs_fips, dict(stats)


# ------------------------------------------------------------------ MSHA ----
def mines(p_mines, p_hist, p_viol, cty, st_fips, by_name):
    hist = defaultdict(list)
    ctype = {}
    for r in zip_rows(p_hist, lambda n: n.lower().endswith('.txt'), '|'):
        hist[r.get('MINE_ID')].append(r)
        if r.get('CONTROLLER_ID'):
            ctype[r['CONTROLLER_ID']] = r.get('CONTROLLER_TYPE') or ctype.get(r['CONTROLLER_ID'])
    tally = defaultdict(lambda: {'n': 0, 'ss': 0, 'l5': 0, 'prop': 0.0, 'paid': 0.0, 'first': '', 'last': ''})
    seen = 0
    for r in zip_rows(p_viol, lambda n: n.lower().endswith('.txt'), '|'):
        seen += 1
        if r.get('VACATE_DT') or 'contractor' in (r.get('VIOLATOR_TYPE_CD') or '').lower():
            continue                                     # vacated citations and contractor citations are not the operator's
        t = tally[r.get('MINE_ID')]
        day = iso(r.get('VIOLATION_ISSUE_DT')) or ''
        t['n'] += 1
        t['ss'] += (r.get('SIG_SUB') or '').upper() in ('Y', 'YES')
        t['l5'] += day >= CUT5
        t['prop'] += num(r.get('PROPOSED_PENALTY')) or 0
        t['paid'] += num(r.get('AMOUNT_PAID')) or 0
        if day:
            t['first'] = min(t['first'] or day, day)
            t['last'] = max(t['last'], day)
    log(f'MSHA violations: {seen:,} rows, {len(tally):,} mines with citations')
    by_county, ctl_counties, op_counties, stats = defaultdict(list), defaultdict(set), defaultdict(set), Counter()
    for m in zip_rows(p_mines, lambda n: n.lower().endswith('.txt'), '|'):
        stats['rows'] += 1
        st, cc = m.get('STATE'), (m.get('FIPS_CNTY_CD') or '').zfill(3)
        f = (st_fips.get(st) or '') + cc
        xy = lonlat(m.get('LATITUDE'), m.get('LONGITUDE'), flip=True)
        how = 'code'
        if f not in cty:
            f, how = place_county(cty, by_name, st_fips, '', st, m.get('FIPS_CNTY_NM'), xy)
        stats['county_by_' + str(how)] += 1
        if not f:
            stats['no_county'] += 1
            continue
        mid = m.get('MINE_ID')
        cid, op_id = m.get('CURRENT_CONTROLLER_ID'), m.get('CURRENT_OPERATOR_ID')
        person = 1 if cid and is_person(m.get('CURRENT_CONTROLLER_NAME'), ctype.get(cid)) else 0
        op_person = is_person(m.get('CURRENT_OPERATOR_NAME'))
        t = tally.get(mid)
        by_county[f].append([
            mid, clean(m.get('CURRENT_MINE_NAME')) or f'Mine {mid}', xy[0] if xy else None, xy[1] if xy else None,
            'coal' if m.get('COAL_METAL_IND') == 'C' else 'metal/nonmetal', m.get('CURRENT_MINE_TYPE') or None,
            m.get('CURRENT_MINE_STATUS') or None, iso(m.get('CURRENT_STATUS_DT')), clean(m.get('CURRENT_OPERATOR_NAME')), op_id or None,
            clean(m.get('CURRENT_CONTROLLER_NAME')), cid or None, person,
            len({h.get('OPERATOR_ID') for h in hist.get(mid, []) if h.get('OPERATOR_ID')}),
            t['n'] if t else 0, t['ss'] if t else 0, t['l5'] if t else 0, round(t['prop']) if t else 0, round(t['paid']) if t else 0,
            (t['first'] or None) if t else None, (t['last'] or None) if t else None, loc_ok(cty[f], xy), how[0], 1 if op_person else 0])
        stats['mines'] += 1
        stats['active'] += (m.get('CURRENT_MINE_STATUS') or '') == 'Active'
        if cid and not person:
            ctl_counties[(cid, clean(m.get('CURRENT_CONTROLLER_NAME')))].add(f)
        if op_id and not op_person:
            op_counties[(op_id, clean(m.get('CURRENT_OPERATOR_NAME')))].add(f)
    log('MSHA mines:', dict(stats))
    return by_county, ctl_counties, op_counties, dict(stats)


# ------------------------------------------------------------------ TRI ----
def tri(path, cty, by_name, frs_fips, st_fips):
    agg, stats = {}, Counter()
    with open(path, encoding='latin-1', newline='') as fh:
        rd = csv.reader(fh)
        head = [re.sub(r'^\d+\.\s*', '', h).strip().upper() for h in next(rd)]
        I = {h: i for i, h in enumerate(head)}

        def g(r, k):
            i = I.get(k)
            return r[i].strip() if i is not None and i < len(r) else ''
        for r in rd:
            stats['rows'] += 1
            fid = g(r, 'TRIFD')
            k = 1 / 453.59237 if g(r, 'UNIT OF MEASURE').lower().startswith('gram') else 1
            tot = (num(g(r, 'TOTAL RELEASES')) or ((num(g(r, 'ON-SITE RELEASE TOTAL')) or 0) + (num(g(r, 'OFF-SITE RELEASE TOTAL')) or 0))) * k
            a = agg.get(fid)
            if not a:
                parent = g(r, 'STANDARD PARENT CO NAME') or g(r, 'PARENT CO NAME')
                fparent = g(r, 'STANDARD FOREIGN PARENT CO NAME') or g(r, 'FOREIGN PARENT CO NAME')
                a = agg[fid] = {'frs': g(r, 'FRS ID') or None, 'name': clean(g(r, 'FACILITY NAME'), 'TRI facility (name on record withheld: it held contact details)'), 'city': clean(g(r, 'CITY').title()),
                                'st': g(r, 'ST'), 'county': g(r, 'COUNTY'), 'lat': g(r, 'LATITUDE'), 'lon': g(r, 'LONGITUDE'),
                                'parent': clean(parent) if parent not in ('', 'NA') else None,
                                'fparent': clean(fparent) if fparent not in ('', 'NA') else None, 'year': inum(g(r, 'YEAR')),
                                'lbs': 0.0, 'air': 0.0, 'water': 0.0, 'chems': set(), 'carc': 0.0, 'pfas': 0}
            a['lbs'] += tot
            a['air'] += ((num(g(r, '5.1 - FUGITIVE AIR')) or 0) + (num(g(r, '5.2 - STACK AIR')) or 0)) * k
            a['water'] += (num(g(r, '5.3 - WATER')) or 0) * k
            a['chems'].add(g(r, 'CHEMICAL'))
            if g(r, 'CARCINOGEN').upper() in ('YES', 'Y'):
                a['carc'] += tot
            if g(r, 'PFAS').upper() in ('YES', 'Y'):
                a['pfas'] = 1
    by_county, parent_counties = defaultdict(list), defaultdict(set)
    for fid, a in agg.items():
        xy = lonlat(a['lat'], a['lon'])
        if xy and xy[0] > 0 and a['st'] not in ('GU', 'MP'):
            xy = (-xy[0], xy[1])
        f, how = (frs_fips[a['frs']], 'code') if a['frs'] in frs_fips else place_county(cty, by_name, st_fips, '', a['st'], a['county'], xy)
        stats['county_by_' + str(how)] += 1
        if not f:
            stats['no_county'] += 1
            continue
        by_county[f].append([fid, a['frs'], a['name'], xy[0] if xy else None, xy[1] if xy else None, a['city'], a['parent'], a['fparent'],
                             a['year'], round(a['lbs']), round(a['air']), round(a['water']), len(a['chems']), round(a['carc']), a['pfas'],
                             loc_ok(cty.get(f), xy), how[0]])
        stats['facilities'] += 1
        if a['parent']:
            parent_counties[a['parent']].add(f)
    log('TRI:', dict(stats))
    return by_county, parent_counties, dict(stats)


# ------------------------------------------------------------------ drinking water ----
SDWA_SYSTEM_FIELDS = {'PWSID', 'PWS_NAME', 'PWS_ACTIVITY_CODE', 'PWS_TYPE_CODE', 'POPULATION_SERVED_COUNT', 'GW_SW_CODE'}  # never ADMIN/EMAIL/PHONE/ADDRESS


def water(path, cty, by_name):
    z = zipfile.ZipFile(path)
    names = z.namelist()

    def rows(word):
        name = next(n for n in names if word in n.upper())
        with z.open(name) as raw:
            yield from csv.DictReader(io.TextIOWrapper(raw, encoding='latin-1', newline=''))
    systems = {}
    for r in rows('PUB_WATER_SYSTEMS'):
        if r.get('PWS_ACTIVITY_CODE') == 'A' and r.get('PWS_TYPE_CODE') == 'CWS':      # active community systems (homes)
            systems[r['PWSID']] = {k: r.get(k) for k in SDWA_SYSTEM_FIELDS}
    served = defaultdict(set)
    for r in rows('GEOGRAPHIC_AREAS'):
        pid = r.get('PWSID')
        if pid not in systems:
            continue
        f = (r.get('ANSI_ENTITY_CODE') or '').strip()
        st = (r.get('STATE_SERVED') or pid[:2]).strip()
        cnty = r.get('COUNTY_SERVED')
        fips = None
        if cnty:
            fips = by_name.get(county_key(st, cnty))
        if not fips and len(f) == 3 and st:
            fips = next((k for k, c in cty.items() if c['state'] == st and k.endswith(f)), None)
        if fips:
            served[pid].add(fips)
    viol = defaultdict(dict)
    health_any = defaultdict(set)      # every system (schools, workplaces too): health-based violation ids, last 5 years
    for r in rows('VIOLATIONS'):
        pid = r.get('PWSID')
        vid = (r.get('VIOLATION_ID') or '').strip()
        if pid and vid and r.get('IS_HEALTH_BASED_IND') == 'Y' and (iso(r.get('COMPL_PER_BEGIN_DATE') or r.get('NON_COMPL_PER_BEGIN_DATE')) or '') >= CUT5:
            health_any[pid].add(vid)
        elif pid:
            health_any.setdefault(pid, set())
        if pid not in systems or not vid or vid in viol[pid]:
            continue
        viol[pid][vid] = (iso(r.get('COMPL_PER_BEGIN_DATE') or r.get('NON_COMPL_PER_BEGIN_DATE')) or '',
                          r.get('IS_HEALTH_BASED_IND') == 'Y', str(r.get('RULE_CODE')), r.get('VIOLATION_STATUS'))
    by_county, stats = defaultdict(list), Counter(systems=len(systems))
    for pid, s in systems.items():
        v = list(viol.get(pid, {}).values())
        rec = [x for x in v if x[0] >= CUT5]
        row = [pid, clean(s['PWS_NAME'], 'Community water system (name on record withheld: it held contact details)'), inum(s['POPULATION_SERVED_COUNT']), {'GW': 'groundwater', 'SW': 'surface water', 'GU': 'groundwater under surface influence'}.get(s['GW_SW_CODE'], s['GW_SW_CODE']),
               len(v), sum(1 for x in v if x[1]), len(rec), sum(1 for x in rec if x[1]), sum(1 for x in v if x[2] == '350'),
               sum(1 for x in v if x[3] in ('Unaddressed', 'Addressed')), max((x[0] for x in v if x[0]), default=None)]
        if not served.get(pid):
            stats['no_county'] += 1
        for f in served.get(pid, ()):
            by_county[f].append(row)
            stats['placed'] += 1
    log('Water:', dict(stats))
    return by_county, dict(stats), {k: len(v) for k, v in health_any.items()}


# ------------------------------------------------------------------ write ----
def shared_once(listed):
    """County penalty total with shared actions counted once. ECHO gives each site the full amount of every action
    that covers it, with no case number for state actions, so a $4.15M action on four permits shows as $4.15M four
    times. Sites with exactly the same 5-year penalty total and the same last formal-action date are treated as one
    shared action. Conservative: two unrelated sites with identical totals and dates would be counted once."""
    return sum({(x[10], x[12]) if x[12] else ('site', x[0]): x[10] for x in listed if x[10]}.values())


def write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
    return os.path.getsize(path)


def suppress(d, items, counts):
    """Apply active privacy suppressions (site/records/suppressions.json) to one county. Matches use the public
    file name 'county.json' (or '*') and a row key: frs, id (mine), tri or pwsid. Rows go back to arrays after."""
    if not items:
        return d
    cols = {'fac': FAC_COLS, 'mines': MINE_COLS, 'tri': TRI_COLS, 'water': WATER_COLS}
    view = {k: [dict(zip(cols[k], r)) for r in d[k]] for k in cols}
    for sid, c in privacy.apply_suppressions(view, 'county.json', items).items():
        counts[sid] = counts.get(sid, 0) + c
    for k in cols:
        d[k] = [[x.get(c) for c in cols[k]] for x in view[k]]
    return d


def main(argv):
    out = argv[1]
    cache = argv[argv.index('--cache') + 1] if '--cache' in argv else os.path.join(out, '..', 'nat-cache')
    max_age = float(os.environ.get('NAT_MAX_AGE_DAYS', 6))
    os.makedirs(cache, exist_ok=True)
    yr = int(TODAY[:4])
    src = {}
    p = {}
    p['gaz'], src['gaz'] = first_available('gaz', [yr, yr - 1, yr - 2], cache, 60)
    for k in ('echo', 'msha_mines', 'msha_history', 'msha_viol'):
        p[k], src[k] = download(k, SOURCES[k][1], cache, max_age)
    p['tri'], src['tri'] = first_available('tri', [yr - 1, yr - 2, yr - 3], cache, max_age)
    try:
        p['sdwa'], src['sdwa'] = download('sdwa', SOURCES['sdwa'][1], cache, max_age)
    except Exception as e:
        log('SDWA download failed (water systems left out this run):', repr(e))

    cty, by_name, st_fips = counties(p['gaz'])
    wt, s_wt, water_health = water(p['sdwa'], cty, by_name) if 'sdwa' in p else ({}, {'error': 'not downloaded'}, {})
    fac, frs_fips, s_fac = epa_sites(p['echo'], cty, by_name, st_fips, water_health)
    mn, ctl_c, op_c, s_mn = mines(p['msha_mines'], p['msha_history'], p['msha_viol'], cty, st_fips, by_name)
    tr, par_c, s_tr = tri(p['tri'], cty, by_name, frs_fips, st_fips)

    rows, total = [], 0
    sup_items, sup_counts = privacy.load_suppressions(), {}
    for f, c in sorted(cty.items()):
        facs = fac.get(f, [])
        listed = [x for x in facs if x]
        m, t, w = mn.get(f, []), tr.get(f, []), wt.get(f, [])
        listed.sort(key=lambda x: (-x[15], -x[9], -(x[8] or 0), x[1] or ''))
        m.sort(key=lambda x: (x[6] != 'Active', -x[14], x[1] or ''))
        t.sort(key=lambda x: -(x[9] or 0))
        w.sort(key=lambda x: (-x[7], -x[5], -(x[2] or 0)))
        counts = {'epa_sites': len(facs), 'epa_listed': len(listed), 'epa_active': sum(1 for x in listed if x[5]),
                  'epa_flagged': sum(1 for x in listed if x[14]), 'epa_high': sum(1 for x in listed if x[15] == 2),
                  'epa_penalties_5y': shared_once(listed), 'epa_penalties_5y_site_sum': sum(x[10] for x in listed), 'mines': len(m), 'mines_active': sum(1 for x in m if x[6] == 'Active'),
                  'mine_citations': sum(x[14] for x in m), 'tri': len(t), 'tri_lbs': sum(x[9] for x in t),
                  'water_systems': len(w), 'water_health_last5': sum(x[7] for x in w)}
        total += write(os.path.join(out, 'c', f + '.json'), suppress({
            'fips': f, 'name': c['name'], 'state': c['state'], 'center': c['center'], 'as_of': TODAY, 'counts': counts,
            'fac': listed, 'mines': m, 'tri': t, 'water': w}, sup_items, sup_counts))
        rows.append([f, c['name'], c['state'], c['center'][0], c['center'][1], c['radius_km'], counts['epa_listed'], counts['epa_high'],
                     counts['mines'], counts['tri'], counts['water_systems']])
    search = {'cols': ['kind', 'id', 'name', 'counties'], 'rows':
              [['controller', k[0], k[1], sorted(v)] for k, v in ctl_c.items() if k[1]] +
              [['operator', k[0], k[1], sorted(v)] for k, v in op_c.items() if k[1]] +
              [['parent', None, k, sorted(v)] for k, v in par_c.items()]}
    s_size = write(os.path.join(out, 'search.json'), search)
    i_size = write(os.path.join(out, 'counties.json'), {'cols': ['fips', 'name', 'state', 'lon', 'lat', 'radius_km', 'epa', 'epa_high', 'mines', 'tri', 'water'], 'rows': rows})
    meta = {
        'built': TODAY, 'phase': 'A: national federal layer', 'sources': src,
        'cols': {'fac': FAC_COLS, 'mines': MINE_COLS, 'tri': TRI_COLS, 'water': WATER_COLS},
        'flags': FLAG_LABELS, 'programs': PROGRAM_LABELS,
        'suppressions_applied': sup_counts,
        'stats': {'epa': s_fac, 'mines': s_mn, 'tri': s_tr, 'water': s_wt, 'counties': len(cty)},
        'bytes': {'county_files': total, 'search': s_size, 'index': i_size},
        'rules': {
            'epa_listed': 'Active sites, plus inactive sites with any enforcement, penalty or informal action on record. Inactive sites with nothing on record are counted, not listed.',
            'flags': 'Flags are questions worth asking, with evidence, never accusations. Silence means problems on record with no response on record: warning letters and formal actions count as a response. Inspection flags only where there were problems to inspect (out of compliance 4+ of the last 12 quarters), and only for air, water-permit and hazardous-waste programs (EPA data does not reliably carry drinking-water site visits). High priority only while EPA still lists a violation, and for drinking-water-only sites only with a health-based violation.',
            'mines': 'Every mine MSHA lists. Citations: operator citations only, vacated citations excluded. Operators and controllers who are individuals (MSHA type PERSON, or a name with no company word) are shown only as named in MSHA records, labelled as individuals, and are not searchable.',
            'tri': 'Self-reported by the facility to EPA for the latest year available. Releases are legal unless they break a permit: amounts, not violations.',
            'water': 'Active community water systems, placed in each county they serve (EPA SDWIS). Violations by distinct violation ID.',
            'location': 'loc_ok = 0 when a record\'s coordinates are far outside its county; such records are listed but not drawn on the map.',
            'county_from': 'c = the agency\'s county code, n = the agency\'s county name, l = estimated: the nearest county to the record\'s coordinates (within its state when known).',
            'penalties': 'Site penalties are ECHO\'s 5-year totals; one action can cover several sites. County totals count sites with the same amount and the same last formal-action date once (an estimate).',
            'joins': 'Official IDs only: FRS, MSHA mine ID, TRI ID, PWSID, county FIPS.'},
    }
    write(os.path.join(out, 'meta.json'), meta)
    log(f'wrote {len(rows)} county files, {total / 1e6:.1f} MB; search {s_size / 1e6:.1f} MB; index {i_size / 1e6:.2f} MB')
    log(json.dumps(meta['stats'], indent=1))


if __name__ == '__main__':
    main(sys.argv)
