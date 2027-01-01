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

EGRID_URL = 'https://www.epa.gov/egrid/download-data'      # the page; collector/plants.py finds the newest workbook on it
SOURCES = {
    'echo': ('EPA ECHO Exporter (national)', 'https://echo.epa.gov/files/echodownloads/echo_exporter.zip'),
    'msha_mines': ('MSHA Mines', 'https://arlweb.msha.gov/OpenGovernmentData/DataSets/Mines.zip'),
    'msha_history': ('MSHA Controller/Operator History', 'https://arlweb.msha.gov/OpenGovernmentData/DataSets/ControllerOperatorHistory.zip'),
    'msha_viol': ('MSHA Violations', 'https://arlweb.msha.gov/OpenGovernmentData/DataSets/Violations.zip'),
    'tri': ('EPA TRI Basic Data File (national)', 'https://data.epa.gov/efservice/downloads/tri/mv_tri_basic_download/{year}_US/csv'),
    'sdwa': ('EPA ECHO drinking water (SDWA) national download', 'https://echo.epa.gov/files/echodownloads/SDWA_latest_downloads.zip'),
    'gaz': ('Census Gazetteer, counties', 'https://www2.census.gov/geo/docs/maps-data/data/gazetteer/{year}_Gazetteer/{year}_Gaz_counties_national.zip'),
    'cenpop': ('Census 2020 centers of population, block groups', 'https://www2.census.gov/geo/docs/reference/cenpop2020/blkgrp/CenPop2020_Mean_BG.txt'),
    'acs_c17002': ('Census ACS 5-year, C17002 ratio of income to poverty level (block groups)', 'https://www2.census.gov/programs-surveys/acs/summary_file/{year}/table-based-SF/data/5YRData/acsdt5y{year}-c17002.dat'),
    'npdes_eff': ('EPA ICIS-NPDES effluent violations (national discharge readings over limits)', 'https://echo.epa.gov/files/echodownloads/npdes_eff_downloads.zip'),
    'npdes': ('EPA ICIS-NPDES permits (national water-discharge permits: status and dates)', 'https://echo.epa.gov/files/echodownloads/npdes_downloads.zip'),
    'cws_areas': ('EPA community water system service area boundaries (national)', 'https://services.arcgis.com/cJ9YHowT8TU7DUyn/arcgis/rest/services/Water_System_Boundaries/FeatureServer/0/query'),
    'epa_cases': ('EPA enforcement cases (ICIS federal enforcement and compliance)', 'https://echo.epa.gov/files/echodownloads/case_downloads.zip'),
    'osha_insp': ('OSHA inspections (Department of Labor open data)', 'https://data.dol.gov/data-catalog/OSHA/inspection/OSHA_inspection.zip'),
    'osha_viol': ('OSHA violations and penalties (Department of Labor open data)', 'https://data.dol.gov/data-catalog/OSHA/violation/OSHA_violation.zip'),
    'osha_inj': ('OSHA accident investigations: injuries and deaths (Department of Labor open data)', 'https://data.dol.gov/data-catalog/OSHA/accident_injury/OSHA_accident_injury.zip'),
    'whd': ('Wage and hour cases (Department of Labor open data)', 'https://data.dol.gov/data-catalog/WHD/enforcement/WHD_enforcement.zip'),
    'nh_info': ('Medicare: nursing homes, ratings and legal names', 'https://data.cms.gov/provider-data/dataset/4pq5-n9py'),
    'nh_own': ('Medicare: nursing home ownership', 'https://data.cms.gov/provider-data/dataset/y2hd-n93e'),
    'nh_fine': ('Medicare: nursing home fines and payment denials', 'https://data.cms.gov/provider-data/dataset/g6vv-u9sr'),
    'nh_cite': ('Medicare: nursing home health citations', 'https://data.cms.gov/provider-data/dataset/r5ix-sfxw'),
    'eia860': ('EIA: form 860, power plant owners and shares, {year}', 'https://www.eia.gov/electricity/data/eia860/xls/eia860{year}.zip'),
    'phmsa_enf': ('PHMSA: pipeline safety enforcement cases since 2002', 'https://primis.phmsa.dot.gov/enforcement-documents/PHMSA%20Pipeline%20Enforcement%20Raw%20Data.txt'),
    'phmsa_inc': ('PHMSA: pipeline incident reports, 1986 to now', 'https://www.phmsa.dot.gov/'),      # downloaded by a person: collector/pipelines.py
    'phmsa_gas': ('PHMSA: gas distribution annual reports, {year}', 'https://www.phmsa.dot.gov/'),
    'fra_acc': ('FRA: train accidents and incidents (form 54)', 'https://data.transportation.gov/d/85tf-25kj'),           # the query is in collector/rail.py
    'fra_cross': ('FRA: highway-rail crossing collisions (form 57)', 'https://data.transportation.gov/d/7wn6-i5b9'),
    'fra_cas': ('FRA: people hurt or killed on railroads (form 55a)', 'https://data.transportation.gov/d/rash-pd2d'),
    'fmcsa_crash': ('FMCSA: truck and bus crash file', 'https://data.transportation.gov/d/aayw-vxb3'),           # the queries are in collector/truck.py
    'fmcsa_census': ('FMCSA: company census (registered carriers)', 'https://data.transportation.gov/d/az4n-8mr2'),
    'fmcsa_oos': ('FMCSA: orders to stop operating', 'https://data.transportation.gov/d/p2mt-9ige'),
    'fmcsa_insp': ('FMCSA: roadside inspections', 'https://data.transportation.gov/d/fx4q-ay7w'),
    'egrid': ('EPA eGRID: power plant output and air pollution, {year}', EGRID_URL),
    'hc_own_h': ('Medicare: hospital owners', 'https://data.cms.gov/provider-characteristics/hospitals-and-other-facilities/hospital-all-owners'),
    'hc_enr_h': ('Medicare: hospital enrollments', 'https://data.cms.gov/provider-characteristics/hospitals-and-other-facilities/hospital-enrollments'),
    'hc_own_a': ('Medicare: home health agency owners', 'https://data.cms.gov/provider-characteristics/hospitals-and-other-facilities/home-health-agency-all-owners'),
    'hc_enr_a': ('Medicare: home health agency enrollments', 'https://data.cms.gov/provider-characteristics/hospitals-and-other-facilities/home-health-agency-enrollments'),
    'hc_own_s': ('Medicare: hospice owners', 'https://data.cms.gov/provider-characteristics/hospitals-and-other-facilities/hospice-all-owners'),
    'hc_enr_s': ('Medicare: hospice enrollments', 'https://data.cms.gov/provider-characteristics/hospitals-and-other-facilities/hospice-enrollments'),
    'hc_price': ('Medicare: hospital price transparency enforcement', 'https://data.cms.gov/provider-characteristics/hospitals-and-other-facilities/hospital-price-transparency-enforcement-activities-and-outcomes'),
    'hc_rate_h': ('Medicare: hospital star ratings', 'https://data.cms.gov/provider-data/dataset/xubh-q36u'),
    'hc_rate_a': ('Medicare: home health star ratings', 'https://data.cms.gov/provider-data/dataset/6jpm-sxkc'),
    'hc_hac': ('Medicare: hospitals paid less for infections and injuries (HAC program)', 'https://data.cms.gov/provider-data/dataset/yq43-i98g'),
    'cpsc': ('Consumer Product Safety Commission: product recalls', 'https://www.cpsc.gov/Recalls'),
    'nhtsa': ('National Highway Traffic Safety Administration: vehicle and equipment recalls', 'https://www.nhtsa.gov/nhtsa-datasets-and-apis'),
    'cpsc_fines': ('Consumer Product Safety Commission: civil penalty settlements (Federal Register)', 'https://www.federalregister.gov/agencies/consumer-product-safety-commission'),
    'ftc_orders': ('Federal Trade Commission: proposed consent orders (Federal Register)', 'https://www.federalregister.gov/agencies/federal-trade-commission'),
    'state_tx': ('Texas Commission on Environmental Quality: administrative orders', 'https://data.texas.gov/d/u66a-qggj'),
    'state_txj': ('Texas Commission on Environmental Quality: civil judgments', 'https://data.texas.gov/d/7ift-kbgd'),
    'state_ct': ('Connecticut Department of Energy and Environmental Protection: enforcement cases since October 2021', 'https://data.ct.gov/d/t2bf-45ba'),
    'state_ct1': ('Connecticut Department of Energy and Environmental Protection: enforcement cases to September 2021', 'https://data.ct.gov/d/tvbr-6b6t'),
    'state_de': ('Delaware Department of Natural Resources and Environmental Control: enforcement orders', 'https://data.delaware.gov/d/2aud-x7q8'),
    'seccase_l': ('Securities and Exchange Commission: litigation releases', 'https://www.sec.gov/enforcement-litigation/litigation-releases'),
    'seccase_a': ('Securities and Exchange Commission: administrative proceedings', 'https://www.sec.gov/enforcement-litigation/administrative-proceedings'),
    'fsis_mpi': ('USDA Food Safety and Inspection Service: meat, poultry and egg product inspection directory', 'https://www.fsis.usda.gov/inspection/establishments/meat-poultry-and-egg-product-inspection-directory'),
    'fsis_more': ('USDA Food Safety and Inspection Service: establishment demographic data', 'https://www.fsis.usda.gov/science-data/data-sets-visualizations'),
    'fda_food': ('FDA: food recalls (openFDA enforcement reports)', 'https://open.fda.gov/apis/food/enforcement/'),
    'fda_drug': ('FDA: drug recalls (openFDA enforcement reports)', 'https://open.fda.gov/apis/drug/enforcement/'),
    'fda_device': ('FDA: medical device recalls (openFDA enforcement reports)', 'https://open.fda.gov/apis/device/enforcement/'),
    'fda_letters': ('FDA: warning letters', 'https://www.fda.gov/inspections-compliance-enforcement-and-criminal-investigations/compliance-actions-and-activities/warning-letters'),
    'oig': ('HHS inspector general: companies barred from federal health programs', 'https://oig.hhs.gov/exclusions/exclusions_list.asp'),
    'sam': ('SAM.gov: companies barred from federal contracts and grants', 'https://sam.gov/data-services/Exclusions'),
    'irs_eo': ('IRS: active tax-exempt organizations', 'https://www.irs.gov/charities-non-profits/exempt-organizations-business-master-file-extract-eo-bmf'),
    'irs_990': ('IRS: figures from Form 990', 'https://www.irs.gov/statistics/soi-tax-stats-annual-extract-of-tax-exempt-organization-financial-data'),
    'irs_gone': ('IRS: organizations that lost their tax exemption', 'https://www.irs.gov/charities-non-profits/tax-exempt-organization-search-bulk-data-downloads'),
    'fjc': ('Federal Judicial Center: civil cases in federal court', 'https://www.fjc.gov/research/idb/civil-cases-filed-terminated-and-pending-sy-1988-present'),           # downloaded by hand; collector/courts.py
    'sec_formd': ('SEC: private fundraising (Form D)', 'https://www.sec.gov/data-research/sec-markets-data/form-d-data-sets'),
    'fdic': ('FDIC: active insured banks', 'https://banks.data.fdic.gov/docs/'),
    'occ': ('OCC: enforcement actions against banks', 'https://apps.occ.gov/EASearch/'),
    'fed': ('Federal Reserve: enforcement actions', 'https://www.federalreserve.gov/supervisionreg/enforcementactions.htm'),
    'cfpb_act': ('CFPB: enforcement actions', 'https://www.consumerfinance.gov/enforcement/actions/'),
    'cfpb_talk': ('CFPB: consumer complaint totals', 'https://www.consumerfinance.gov/data-research/consumer-complaints/'),
    'nlrb': ('National Labor Relations Board: unfair labor practice charges', 'https://www.nlrb.gov/advanced-search'),           # read by collector/labor_pull.py
    'gaz_place': ('Census Gazetteer, places', 'https://www2.census.gov/geo/docs/maps-data/data/gazetteer/{year}_Gazetteer/{year}_Gaz_place_national.zip'),
    'gaz_cousub': ('Census Gazetteer, county subdivisions', 'https://www2.census.gov/geo/docs/maps-data/data/gazetteer/{year}_Gazetteer/{year}_Gaz_cousubs_national.zip'),
    'gaz_zcta': ('Census Gazetteer, ZIP code areas', 'https://www2.census.gov/geo/docs/maps-data/data/gazetteer/{year}_Gazetteer/{year}_Gaz_zcta_national.zip'),
    'acs_b01001': ('Census ACS 5-year, B01001 sex by age (block groups)', 'https://www2.census.gov/programs-surveys/acs/summary_file/{year}/table-based-SF/data/5YRData/acsdt5y{year}-b01001.dat'),
}
# Raw files with person-contact columns: SHA-256 is published, the file is not (collector/privacy.py CONTACT_FILES).
# The only raw files that go in the public monthly archive (raw_archive.sh). Everything else gets its SHA-256 only: many of those files name people,
# or give employers' addresses or injured people's ages. Add a source here only after reading what its file holds.
PUBLISHED_RAW = {'gaz', 'gaz_zcta', 'echo', 'msha_mines', 'msha_history', 'msha_viol', 'tri', 'cenpop', 'acs_c17002', 'acs_b01001', 'cws_areas', 'npdes', 'npdes_eff', 'egrid'}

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
            'informal_5y', 'status', 'history', 'water_health_5y', 'last_informal', 'last_penalty', 'exceed_13q', 'permits', 'dmr']      # dmr stays last
MINE_COLS = ['id', 'name', 'lon', 'lat', 'kind', 'type', 'status', 'status_date', 'operator', 'operator_id', 'controller',
             'controller_id', 'controller_person', 'operators_ever', 'citations', 'sig_sub', 'last5', 'proposed', 'paid',
             'first_citation', 'last_citation', 'loc_ok', 'county_from', 'operator_person']
TRI_COLS = ['tri', 'frs', 'name', 'lon', 'lat', 'city', 'parent', 'foreign_parent', 'year', 'lbs', 'air', 'water',
            'chemicals', 'carcinogen_lbs', 'pfas', 'loc_ok', 'county_from']
EJ_COLS = ['geoid', 'lon', 'lat', 'pop', 'low_income_pct', 'age_pct', 'sites', 'n_sites', 'n_high', 'tri_lbs', 'n_tri',
           'mine_cit', 'n_mines', 'p_sites', 'p_tri', 'p_mines', 'p_vuln', 'p_low_income', 'p_age', 'score', 'p_score',
           'exceed', 'n_exceed', 'p_exceed', 'water', 'n_water', 'water_ids', 'p_water']
# Default weights = the pilot's "Balanced" preset (site/app.js EJ_PRESETS), over the ingredients available nationally.
EJ_WEIGHTS = {'sites': 3, 'exceed': 3, 'tri': 2, 'mines': 2, 'water': 3, 'vuln': 3}
EJ_FULL_MI, EJ_HALF_MI = 1.0, 3.0
WATER_COLS = ['pwsid', 'name', 'population', 'source', 'violations', 'health', 'last5', 'health_last5', 'lead_copper',
              'open', 'latest',
              'area']   # mapped service area: [lon, lat, size in degrees, 1 modeled by EPA / 0 from the system or state / null not stated]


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
                if attempt == 3 or getattr(e, 'code', None) in (401, 403, 404):   # not published (yet): don't retry
                    raise
                time.sleep(20 * (attempt + 1))
        os.replace(tmp, path)
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 22), b''):
            h.update(b)
    return path, {'title': SOURCES[key][0], 'url': url, 'file': name, 'bytes': os.path.getsize(path), 'sha256': h.hexdigest(),
                  'pulled': dt.datetime.fromtimestamp(os.path.getmtime(path), dt.timezone.utc).isoformat(timespec='seconds'),
                  'raw_published': key in PUBLISHED_RAW}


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


# Utilities that run or own nuclear plants (collector/nuclear.py) whose names have no company word. Checked by hand; none is a person.
UTILITIES = {'Energy Northwest', 'Dalton Utilities', 'Salt River Project', 'North Carolina Municipal Power Agency #1', 'Orlando Utilities Commission', 'Cooperative Energy', 'Austin Energy', 'Ameren UE',
             'Dominion Generation', 'Old Dominion Electric Cooperative', 'Allegheny Electric Cooperative, Inc.', 'Kansas Electric Power Cooperative, Inc.', 'Southern California Public Power Authority',
             'Massachusetts Municipal Wholesale Electric Company', 'Piedmont Municipal Power Agency'}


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


class Shapes:
    """The counties' real outlines (Census cartographic boundary file). SHAPES holds one while main() runs; without it
    (the file could not be read) positions are judged by the older, coarser circle around each county's centre."""
    LAND_KM, WATER_KM = 10, 30

    def __init__(self, areas):
        self.areas, self.parts, self.core = areas, defaultdict(list), {}
        for pid, _, rings in areas.parts:
            self.parts[pid].append(rings)

    def at(self, xy, st2=None):
        """The county that contains the point (in state st2, when given), or None."""
        got = [f for f in self.areas.containing(*xy) if not st2 or f[:2] == st2]
        return min(got) if got else None

    def km_outside(self, f, xy):
        """How far the point lies from the county's outline, 0 inside it. Flat-earth maths: fine at these distances."""
        if f in self.areas.containing(*xy):
            return 0.0
        return self.edge(f, xy)

    def edge(self, f, xy):
        x, y = xy
        k, best = math.cos(math.radians(y)), float('inf')
        for rings in self.parts[f]:
            for ring in rings:
                ax, ay = (ring[-1][0] - x) * k, ring[-1][1] - y
                for p in ring:
                    bx, by = (p[0] - x) * k, p[1] - y
                    dx, dy = bx - ax, by - ay
                    q = dx * dx + dy * dy
                    t = max(0.0, min(1.0, -(ax * dx + ay * dy) / q)) if q else 0.0
                    d = (ax + t * dx) ** 2 + (ay + t * dy) ** 2
                    if d < best:
                        best = d
                    ax, ay = bx, by
        return math.sqrt(best) * 111.2

    def ok(self, c, xy):
        """On land: within LAND_KM of its county. Over open water (platforms, islands, piers), where outlines stop at
        the shore: within WATER_KM."""
        f = c['fips']
        if f not in self.core:           # how far around the centre is certainly inside the county
            self.core[f] = 0.98 * self.edge(f, c['center']) if self.at(c['center'], None) == f else 0
        if km(xy, c['center']) < self.core[f]:
            return True
        here = self.areas.containing(*xy)
        return f in here or self.edge(f, xy) <= (self.LAND_KM if here else self.WATER_KM)


SHAPES = None


def nearest(cty, st2, xy):
    """County in state st2 (2-digit FIPS) that contains xy, else the one whose centre is nearest. Used only when a record's
    county code is no longer current (Connecticut's 2022 planning regions, Alaska's 2019 split), never to override a valid code."""
    if not xy or not st2:
        return None
    if SHAPES:
        f = SHAPES.at(xy, st2)
        if f in cty:
            return f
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
    """Coordinates inside (or near) their county, by its real outline. Far-off points are kept in the county list but not
    drawn on the map. Without outlines: distance from the county's centre against a circle with the county's area."""
    if not xy or not cty:
        return 0
    if SHAPES and cty['fips'] in SHAPES.parts:
        return 1 if SHAPES.ok(cty, xy) else 0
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


def epa_sites(path, cty, by_name, st_fips, water_health=None, eff=None, prm=None):
    water_health = water_health or {}
    prm = prm or {}
    eff = eff or {}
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
            iso(r.get('FAC_DATE_LAST_INFORMAL_ACTION')), iso(r.get('FAC_DATE_LAST_PENALTY')),
            inum(r.get('CWA_13QTRS_EFFLNT_EXCEEDANCES')) or 0,
            [prm[i] for i in dict.fromkeys((r.get('NPDES_IDS') or '').split()) if i in prm] or None,
            [eff[i] for i in (r.get('NPDES_IDS') or '').split() if i in eff] or None])
        stats['listed'] += 1
        stats['flagged'] += bool(flags)
        stats['high'] += level == 2
    log('EPA sites:', dict(stats))
    return by_county, frs_fips, dict(stats)


# ------------------------------------------------------------------ water-discharge permits ----
def permit_date(s, ahead=0):
    """ISO date, or None if unreadable, before 1970, or more than `ahead` years from now (end dates lie in the future)."""
    try:
        d = dt.datetime.strptime((s or '').strip()[:10], '%m/%d/%Y').date().isoformat()
    except ValueError:
        return None
    return d if '1970-01-01' <= d <= str(int(TODAY[:4]) + ahead) + TODAY[4:] else None


def newer_version(v, old):
    """EPA's permit file keeps every version of a permit: 0 is the current one; 1, 2, 3 ... are past ones, oldest first."""
    return old is None or (old != 0 and (v == 0 or v > old))


def permits(path):
    """Individual water-discharge permits (ICIS-NPDES type NPD) from EPA's national permit file, current version only:
    {permit ID: [ID, status, effective, end date]}. Status: EFF in force; ADC past its end date but kept in force while
    renewal is pending; EXP expired. Terminated, denied and pending ones are left out, and so is coverage under general
    permits. Permit names and addresses are not read."""
    z = zipfile.ZipFile(path)
    name = next(n for n in z.namelist() if n.upper().endswith('ICIS_PERMITS.CSV'))
    best, rows = {}, 0
    with z.open(name) as raw:
        rd = csv.reader(io.TextIOWrapper(raw, encoding='latin-1', newline=''))
        ix = {h.strip().upper(): i for i, h in enumerate(next(rd))}
        i_id, i_v, i_t, i_s, i_a, i_b = (ix[k] for k in ('EXTERNAL_PERMIT_NMBR', 'VERSION_NMBR', 'PERMIT_TYPE_CODE', 'PERMIT_STATUS_CODE',
                                                          'EFFECTIVE_DATE', 'EXPIRATION_DATE'))
        for r in rd:
            rows += 1
            if len(r) < len(ix) or not r[i_v].isdigit():
                continue
            v, was = int(r[i_v]), best.get(r[i_id])
            if newer_version(v, was and was[0]):
                best[r[i_id]] = (v, r[i_t], r[i_s], r[i_a], r[i_b])
    out = {k: [k, s, permit_date(a, 2), permit_date(b, 11)] for k, (v, t, s, a, b) in best.items() if t == 'NPD' and s in ('EFF', 'ADC', 'EXP')}
    st = Counter(p[1] for p in out.values())
    log(f'Water permits: {rows:,} rows; individual permits now: {dict(st)}')
    return out, {'rows': rows, 'permits': len(out), 'in_force': st['EFF'], 'continued': st['ADC'], 'expired': st['EXP']}


def permit_counts(listed):
    """County totals; a permit shared by several sites counts once."""
    ps = {p[0]: p for x in listed for p in x[-2] or []}.values()
    year = (dt.date.fromisoformat(TODAY) + dt.timedelta(days=365)).isoformat()
    return {'permits': len(ps), 'permits_continued': sum(1 for p in ps if p[1] == 'ADC'), 'permits_expired': sum(1 for p in ps if p[1] == 'EXP'),
            'permits_ending_1y': sum(1 for p in ps if p[1] == 'EFF' and p[3] and TODAY <= p[3] <= year)}


# ------------------------------------------------------------------ discharge readings over limits ----
EFF_CODE = 'E90'          # EPA violation code: an effluent (discharge) value over its permit limit


def effluent(path, years=3, today=None):
    """Discharge readings over permit limits, per NPDES permit, from EPA's national effluent-violation file
    (ICIS-NPDES, the same Discharge Monitoring Reports as ECHO's effluent charts). Only E90 rows (a reported
    value over its limit) with EPA's exceedance %, in the last `years` years, counted once per reported value.
    Same shape as the pilot's permit 'exceed' record (collector/collect.py effluent)."""
    today = dt.date.fromisoformat(today or TODAY)
    cut = (today - dt.timedelta(days=365 * years)).isoformat()
    z = zipfile.ZipFile(path)
    name = next(n for n in z.namelist() if 'EFF_VIOLATIONS' in n.upper())
    per, rows, kept = {}, 0, 0
    with z.open(name) as raw:
        lines = io.TextIOWrapper(raw, encoding='latin-1', newline='')
        head = next(csv.reader([next(lines)]))
        ix = {h.strip().upper(): i for i, h in enumerate(head)}
        g = lambda r, k: r[ix[k]] if ix.get(k) is not None and ix[k] < len(r) else ''
        tag = f'"{EFF_CODE}"'
        for line in lines:
            rows += 1
            if tag not in line:                       # fast pre-filter: most rows are late or missing reports
                continue
            r = next(csv.reader([line]))
            if g(r, 'VIOLATION_CODE') != EFF_CODE:
                continue
            pct = num(g(r, 'EXCEEDENCE_PCT'))
            d = iso(g(r, 'MONITORING_PERIOD_END_DATE')) or ''
            if not pct or pct <= 0 or d < cut or d > today.isoformat():
                continue
            pid = g(r, 'NPDES_ID')
            key = g(r, 'DMR_VALUE_ID') or (g(r, 'PARAMETER_CODE'), d, g(r, 'STATISTICAL_BASE_CODE'), g(r, 'PERM_FEATURE_NMBR'))
            p = per.setdefault(pid, {'seen': set(), 'months': set(), 'params': {}})
            if key in p['seen']:
                continue
            p['seen'].add(key)
            p['months'].add(d[:7])
            kept += 1
            q = p['params'].setdefault(g(r, 'PARAMETER_DESC') or g(r, 'PARAMETER_CODE'), {'pcts': [], 'last': '', 'worst': None})
            q['pcts'].append(pct)
            q['last'] = max(q['last'], d)
            if not q['worst'] or pct > q['worst']['pct']:
                q['worst'] = {'pct': round(pct), 'date': d, 'value': g(r, 'DMR_VALUE_STANDARD_UNITS') or g(r, 'DMR_VALUE_NMBR'),
                              'limit': g(r, 'LIMIT_VALUE_STANDARD_UNITS'), 'unit': g(r, 'STANDARD_UNIT_DESC'),
                              'stat': g(r, 'STATISTICAL_BASE_SHORT_DESC'), 'outfall': g(r, 'PERM_FEATURE_NMBR')}
    out = {}
    for pid, p in per.items():
        plist = []
        for nm, q in p['params'].items():
            pc = sorted(q['pcts'])
            plist.append({'name': nm, 'count': len(pc), 'max_pct': round(pc[-1]), 'median_pct': round(pc[len(pc) // 2]),
                          'last': q['last'], 'worst': q['worst']})
        plist.sort(key=lambda x: (-x['count'], -x['max_pct']))
        out[pid] = {'id': pid, 'exceedances': len(p['seen']), 'months': len(p['months']), 'parameters': plist[:6],
                    'url': f'https://echo.epa.gov/trends/loading-tool/reports/effluent-charts#{pid}'}
    log(f'Discharge readings: {rows:,} violation rows read; {kept:,} readings over limits since {cut} at {len(out):,} permits')
    return out, {'rows': rows, 'readings_over_limits': kept, 'permits': len(out), 'since': cut}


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


def water(path, cty, by_name, st_fips=None, area_xy=None):
    """Active community water systems by county served. A system whose county on record no longer exists (Connecticut's
    2022 planning regions) is placed by its mapped service area instead (area_xy: PWSID -> a point of that area)."""
    area_xy = area_xy or {}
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
    served, served_by_area = defaultdict(set), set()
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
    for pid, s in systems.items():
        if not served.get(pid) and pid in area_xy:
            f = nearest(cty, (st_fips or {}).get(pid[:2]), area_xy[pid])
            if f:
                served[pid].add(f)
                served_by_area.add(pid)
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
    stats['placed_by_service_area'] = len(served_by_area)
    log('Water:', dict(stats))
    return by_county, dict(stats), {k: len(v) for k, v in health_any.items()}, set(systems)


# ------------------------------------------------------------------ Open EJ Score (national) ----
def pctile(values):
    """Percentile rank 0-100: the share of areas with a LOWER value (ties share a rank; zeros rank 0)."""
    import bisect
    xs = sorted(values)
    return lambda v: round(100 * bisect.bisect_left(xs, v) / max(1, len(xs)))


def acs_rows(path, table):
    """Block-group rows of one ACS table-based summary file: {GEOID12: {column: value}}."""
    out = {}
    with open(path, encoding='latin-1') as f:
        ix = {h: i for i, h in enumerate(f.readline().rstrip('\n').split('|'))}
        for line in f:
            if not line.startswith('1500000US'):
                continue
            c = line.rstrip('\n').split('|')
            v = lambda k: num(c[ix[k]]) or 0
            if table == 'c17002':
                out[c[0][9:]] = {'pov_universe': v('C17002_E001'), 'low_income': sum(v(f'C17002_E00{k}') for k in range(2, 8))}
            else:
                out[c[0][9:]] = {'pop': v('B01001_E001'), 'under5': v('B01001_E003') + v('B01001_E027'),
                                 'over64': sum(v(f'B01001_E0{k:02d}') for k in list(range(20, 26)) + list(range(44, 50)))}
    return out


def cenpop(path):
    """Census 2020 population-weighted center of every block group: {GEOID12: (lon, lat)}."""
    out = {}
    with open(path, encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            out[r['STATEFP'] + r['COUNTYFP'] + r['TRACTCE'] + r['BLKGRPCE']] = (float(r['LONGITUDE']), float(r['LATITUDE']))
    return out


class Grid:
    """Points bucketed into 0.05-degree cells, for 'what is within N km' lookups."""
    CELL = 0.05

    def __init__(self):
        self.cells = defaultdict(list)

    def add(self, lon, lat, item):
        self.cells[(int(math.floor(lon / self.CELL)), int(math.floor(lat / self.CELL)))].append((lon, lat, item))

    def near(self, lon, lat, km_max):
        dlat = km_max / 111.0
        dlon = km_max / max(1.0, 111.32 * math.cos(math.radians(lat)))
        cx0, cx1 = int(math.floor((lon - dlon) / self.CELL)), int(math.floor((lon + dlon) / self.CELL))
        cy0, cy1 = int(math.floor((lat - dlat) / self.CELL)), int(math.floor((lat + dlat) / self.CELL))
        for cx in range(cx0, cx1 + 1):
            for cy in range(cy0, cy1 + 1):
                for x, y, item in self.cells.get((cx, cy), ()):
                    d = km((lon, lat), (x, y))
                    if d <= km_max:
                        yield d, item


def ej_points(fac, mn, tr):
    """Grids of the records the score counts: flagged EPA sites (high = 2), discharge readings over permit limits
    (ECHO, last 13 quarters), TRI pounds, MSHA citations (5 yrs).
    Only records whose coordinates sit inside their county (loc_ok)."""
    F, M, T = ({c: i for i, c in enumerate(cols)} for cols in (FAC_COLS, MINE_COLS, TRI_COLS))
    g = {'sites': Grid(), 'exceed': Grid(), 'tri': Grid(), 'mines': Grid()}
    for rows in fac.values():
        for x in rows:
            if not x or x[F['lon']] is None or not x[F['loc_ok']]:
                continue
            if x[F['level']]:
                g['sites'].add(x[F['lon']], x[F['lat']], 2 if x[F['level']] == 2 else 1)
            if x[F['exceed_13q']]:
                g['exceed'].add(x[F['lon']], x[F['lat']], x[F['exceed_13q']])
    for rows in tr.values():
        for x in rows:
            if (x[T['lbs']] or 0) > 0 and x[T['lon']] is not None and x[T['loc_ok']]:
                g['tri'].add(x[T['lon']], x[T['lat']], x[T['lbs']])
    for rows in mn.values():
        for x in rows:
            if (x[M['last5']] or 0) > 0 and x[M['lon']] is not None and x[M['loc_ok']]:
                g['mines'].add(x[M['lon']], x[M['lat']], x[M['last5']])
    return g


MODELED = {'Modeled': 1, 'System Sourced': 0}      # EPA's own label for where a boundary comes from


def cws_areas_download(cache, max_age_days):
    """EPA's national community water system service-area boundaries, paged from its public feature service into
    one cached GeoJSON (PWSID, whether EPA modeled it, and the generalized
    shape only). Boundaries come from water systems and states where they publish them and
    from EPA's model elsewhere."""
    url = SOURCES['cws_areas'][1]
    path = os.path.join(cache, 'cws_service_areas.geojson')
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < max_age_days * 86400:
        log(f'cws_areas: reusing {path}')
    else:
        log(f'cws_areas: downloading {url}')
        feats, off = [], 0
        while True:
            q = urllib.parse.urlencode({'where': '1=1', 'outFields': 'PWSID,Symbology_Field', 'returnGeometry': 'true', 'outSR': 4326,
                                        'geometryPrecision': 5, 'maxAllowableOffset': 0.0005, 'orderByFields': 'OBJECTID',
                                        'resultOffset': off, 'resultRecordCount': 2000, 'f': 'geojson'})
            for attempt in range(4):
                try:
                    with urllib.request.urlopen(urllib.request.Request(url + '?' + q, headers={'User-Agent': UA}), timeout=300) as r:
                        page = json.load(r)
                    if 'features' not in page:
                        raise RuntimeError(f"no features: {str(page)[:200]}")
                    break
                except Exception as e:
                    log(f'  page {off}: attempt {attempt + 1} failed: {e!r}')
                    if attempt == 3:
                        raise
                    time.sleep(20 * (attempt + 1))
            got = page['features']
            feats += [{'type': 'Feature', 'properties': {'PWSID': (f.get('properties') or {}).get('PWSID'),
                       'modeled': MODELED.get((f.get('properties') or {}).get('Symbology_Field'))}, 'geometry': f['geometry']}
                      for f in got if f.get('geometry')]
            off += len(got)
            if not got or not (page.get('properties') or {}).get('exceededTransferLimit') and not page.get('exceededTransferLimit'):
                break
        if len(feats) < 1000:
            raise RuntimeError(f'cws_areas: only {len(feats)} areas')
        tmp = path + '.part'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({'type': 'FeatureCollection', 'features': feats}, f, separators=(',', ':'))
        os.replace(tmp, path)
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 22), b''):
            h.update(b)
    return path, {'title': SOURCES['cws_areas'][0], 'url': url, 'file': os.path.basename(path), 'bytes': os.path.getsize(path),
                  'sha256': h.hexdigest(), 'raw_published': True,
                  'pulled': dt.datetime.fromtimestamp(os.path.getmtime(path), dt.timezone.utc).isoformat(timespec='seconds')}


class Areas:
    """Polygons indexed by 0.1-degree cells, for 'which service areas contain this point'."""
    CELL = 0.1

    def __init__(self, features):
        self.parts, self.cells, self.modeled = [], defaultdict(list), {}
        for f in features:
            pid, g = (f.get('properties') or {}).get('PWSID'), f.get('geometry') or {}
            self.modeled[pid] = (f.get('properties') or {}).get('modeled')
            polys = g.get('coordinates') or []
            if g.get('type') == 'Polygon':
                polys = [polys]
            elif g.get('type') != 'MultiPolygon':
                continue
            for rings in polys:
                pts = [p for ring in rings for p in ring]
                if not pid or not pts:
                    continue
                bb = (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
                i = len(self.parts)
                self.parts.append((pid, bb, rings))
                for cx in range(int(math.floor(bb[0] / self.CELL)), int(math.floor(bb[2] / self.CELL)) + 1):
                    for cy in range(int(math.floor(bb[1] / self.CELL)), int(math.floor(bb[3] / self.CELL)) + 1):
                        self.cells[(cx, cy)].append(i)

    @staticmethod
    def inside(x, y, rings):
        """Even-odd ray test over every ring (outer ring and holes)."""
        c = False
        for ring in rings:
            n = len(ring)
            for k in range(n):
                x1, y1 = ring[k][0], ring[k][1]
                x2, y2 = ring[k - 1][0], ring[k - 1][1]
                if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                    c = not c
        return c

    def points(self):
        """PWSID -> centre of the bounding box of that system's largest mapped part."""
        best = {}
        for pid, bb, _ in self.parts:
            a = (bb[2] - bb[0]) * (bb[3] - bb[1])
            if pid not in best or a > best[pid][0]:
                best[pid] = (a, ((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2))
        return {k: v[1] for k, v in best.items()}

    def info(self):
        """PWSID -> [lon, lat, size, modeled]: centre and longest side of the box around the whole mapped area."""
        box = {}
        for pid, bb, _ in self.parts:
            b = box.get(pid)
            box[pid] = bb if b is None else (min(b[0], bb[0]), min(b[1], bb[1]), max(b[2], bb[2]), max(b[3], bb[3]))
        return {k: [round((b[0] + b[2]) / 2, 4), round((b[1] + b[3]) / 2, 4), round(max(b[2] - b[0], b[3] - b[1]), 4), self.modeled.get(k)]
                for k, b in box.items()}

    def containing(self, lon, lat):
        out = set()
        for i in self.cells.get((int(math.floor(lon / self.CELL)), int(math.floor(lat / self.CELL))), ()):
            pid, bb, rings = self.parts[i]
            if pid not in out and bb[0] <= lon <= bb[2] and bb[1] <= lat <= bb[3] and self.inside(lon, lat, rings):
                out.add(pid)
        return out


def ej(p_cen, p_c17, p_b01, fac, mn, tr, cty, areas=None, water_health=None):
    """Open EJ Score per Census block group, for every county. Our own open formula, NOT EPA's EJScreen.
    Records within 1 mile of the block group's 2020 population center count fully, 1-3 miles half.
    All percentiles compare block groups within the same state. An ingredient with no records anywhere in
    the state is 'not available' there, never a zero. Drinking water: health-based violations (last 5 years) of the
    community water systems whose service area contains the population center; a block group inside no mapped
    service area (private wells, unmapped systems) has no drinking-water value, never a zero."""
    water_health = water_health or {}
    cen = cenpop(p_cen)
    c17, b01 = acs_rows(p_c17, 'c17002'), acs_rows(p_b01, 'b01001')
    # Connecticut: 2020 centers use the old counties, ACS (2022 on) uses planning regions; match on tract + block group.
    ct = defaultdict(list)
    for gid, xy in cen.items():
        if gid[:2] == '09':
            ct[gid[5:]].append(xy)
    grids = ej_points(fac, mn, tr)
    full, half = EJ_FULL_MI * 1.609344, EJ_HALF_MI * 1.609344
    stats = defaultdict(int)
    bgs = []
    for gid, b in b01.items():
        if (b.get('pop') or 0) <= 0:
            stats['no_residents'] += 1
            continue
        xy = cen.get(gid) or (ct[gid[5:]][0] if gid[:2] == '09' and len(ct.get(gid[5:], ())) == 1 else None)
        if not xy:
            stats['no_center'] += 1
            continue
        if gid[:5] not in cty:
            stats['no_county'] += 1
            continue
        d = {'gid': gid, 'xy': xy, 'pop': b['pop']}
        c = c17.get(gid) or {}
        if c.get('pov_universe'):
            d['low_income_pct'] = c['low_income'] / c['pov_universe']
            d['age_pct'] = (b['under5'] + b['over64']) / b['pop']
            d['vuln'] = (d['low_income_pct'] + d['age_pct']) / 2
        for k, grid in grids.items():
            tot, n, nh = 0.0, 0, 0
            for dist, v in grid.near(xy[0], xy[1], half):
                tot += (1.0 if dist <= full else 0.5) * v
                n += 1
                nh += (k == 'sites' and v == 2)
            d[k], d['n_' + k] = tot, n
            if k == 'sites':
                d['n_high'] = nh
        served = sorted(pid for pid in areas.containing(xy[0], xy[1]) if pid in water_health) if areas else []
        d['water'] = float(sum(water_health[pid] for pid in served)) if served else None
        d['n_water'], d['water_ids'] = len(served), ' '.join(served[:5]) or None
        stats['water_matched'] += bool(served)
        bgs.append(d)
    by_state = defaultdict(list)
    for d in bgs:
        by_state[d['gid'][:2]].append(d)
    na_states = defaultdict(list)
    for st, ds in by_state.items():
        for k in ('sites', 'exceed', 'tri', 'mines', 'water'):
            have = [d for d in ds if d[k] is not None]
            if not any(d[k] for d in have):
                na_states[k].append(st)
                continue
            f = pctile([d[k] for d in have])
            for d in have:
                d['p_' + k] = f(d[k])
        vs = [d for d in ds if 'vuln' in d]
        if vs:
            for k, src in (('vuln', 'vuln'), ('low_income', 'low_income_pct'), ('age', 'age_pct')):
                f = pctile([d[src] for d in vs])
                for d in vs:
                    d['p_' + k] = f(d[src])
        for d in ds:
            got = [(w, d['p_' + k]) for k, w in EJ_WEIGHTS.items() if d.get('p_' + k) is not None]
            d['score'] = round(sum(w * v for w, v in got) / sum(w for w, _ in got)) if got else None
        f = pctile([d['score'] for d in ds if d['score'] is not None])
        for d in ds:
            d['p_score'] = f(d['score']) if d['score'] is not None else None
    out = defaultdict(list)
    r1_ = lambda v: None if v is None else round(v, 1)
    for d in bgs:
        out[d['gid'][:5]].append([
            d['gid'], round(d['xy'][0], 5), round(d['xy'][1], 5), int(d['pop']),
            r1_(100 * d['low_income_pct']) if 'low_income_pct' in d else None, r1_(100 * d['age_pct']) if 'age_pct' in d else None,
            r1_(d['sites']), d['n_sites'], d['n_high'], round(d['tri']), d['n_tri'], r1_(d['mines']), d['n_mines'],
            d.get('p_sites'), d.get('p_tri'), d.get('p_mines'), d.get('p_vuln'), d.get('p_low_income'), d.get('p_age'),
            d['score'], d['p_score'],
            r1_(d['exceed']), d['n_exceed'], d.get('p_exceed'), None if d['water'] is None else int(d['water']), d['n_water'], d['water_ids'], d.get('p_water')])
    si = EJ_COLS.index('score')
    for rows in out.values():
        rows.sort(key=lambda x: (x[si] is None, -(x[si] or 0)))
    stats.update({'block_groups': len(bgs), 'people': int(sum(d['pop'] for d in bgs)),
                  'not_available': {k: sorted(v) for k, v in na_states.items()}})
    return out, dict(stats)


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
    file name 'county.json' (or '*') and a row key: frs, id (mine), tri, pwsid, permit (coal) or case (federal land). Rows go back to arrays after."""
    if not items:
        return d
    cols = {'fac': FAC_COLS, 'mines': MINE_COLS, 'tri': TRI_COLS, 'water': WATER_COLS}
    if d.get('coal'):
        import coal_permits
        cols['coal'] = coal_permits.COLS
    if d.get('land'):
        import blm_cases
        cols['land'] = blm_cases.COLS
    if d.get('own') or d.get('cases'):
        import epa_owners
        cols.update({k: c for k, c in (('own', epa_owners.OWN_COLS), ('cases', epa_owners.CASE_COLS)) if d.get(k)})
    view = {k: [dict(zip(cols[k], r)) for r in d[k]] for k in cols}
    for sid, c in privacy.apply_suppressions(view, 'county.json', items).items():
        counts[sid] = counts.get(sid, 0) + c
    for k in cols:
        d[k] = [[x.get(c) for c in cols[k]] for x in view[k]]
    if d.get('cases'):
        epa_owners.drop_sites(d['cases'], {str(s['match']['value']) for s in items if s['match'].get('key') == 'frs' and s['scope'] == 'record'})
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
        p['cenpop'], src['cenpop'] = download('cenpop', SOURCES['cenpop'][1], cache, 365)
        p['acs_c17002'], src['acs_c17002'] = first_available('acs_c17002', [yr - 1, yr - 2, yr - 3], cache, 60)
        p['acs_b01001'], src['acs_b01001'] = first_available('acs_b01001', [src['acs_c17002']['year']], cache, 60)
    except Exception as e:
        log('Census downloads failed (Open EJ Score left out this run):', repr(e))
    try:
        p['cws_areas'], src['cws_areas'] = cws_areas_download(cache, 30)
    except Exception as e:
        log('Water service areas download failed (drinking water left out of the EJ score this run):', repr(e))
    try:
        p['npdes_eff'], src['npdes_eff'] = download('npdes_eff', SOURCES['npdes_eff'][1], cache, max_age)
    except Exception as e:
        log('Effluent download failed (discharge readings left out this run):', repr(e))
    try:
        p['npdes'], src['npdes'] = download('npdes', SOURCES['npdes'][1], cache, max_age)
    except Exception as e:
        log('Water permit download failed (permits left out this run):', repr(e))
    try:
        p['sdwa'], src['sdwa'] = download('sdwa', SOURCES['sdwa'][1], cache, max_age)
    except Exception as e:
        log('SDWA download failed (water systems left out this run):', repr(e))

    cty, by_name, st_fips = counties(p['gaz'])
    global SHAPES
    try:
        import coal_permits
        SHAPES = Shapes(coal_permits.county_areas(cache, [yr, yr - 1, yr - 2]))
    except Exception as e:
        SHAPES = None
        log('County outlines not available (positions judged by the coarser circle this run):', repr(e))
    coal, s_coal = {}, {'error': 'not downloaded'}
    try:
        import coal_permits
        p_coal, m_coal = coal_permits.download(cache, max_age)
        with open(p_coal, encoding='utf-8') as f:
            coal, loose, s_coal = coal_permits.build(json.load(f), coal_permits.county_areas(cache, [yr, yr - 1, yr - 2]), cty)
        write(os.path.join(cache, 'coal_no_county.json'), loose)       # for the company pages (families.py)
        src['osmre'] = m_coal
    except Exception as e:                       # left out this run; the site then says nothing about them
        coal = {}
        log('Coal permits not available (left out this run):', repr(e))
    land, s_land = {}, {'error': 'not downloaded'}
    try:
        import blm_cases
        import coal_permits
        sets, m_land = blm_cases.download(cache, max_age)
        land, loose, s_land = blm_cases.build(sets, coal_permits.county_areas(cache, [yr, yr - 1, yr - 2]), cty)
        write(os.path.join(cache, 'land_no_county.json'), loose)
        src.update(m_land)
    except Exception as e:
        land = {}
        log('Federal land cases not available (left out this run):', repr(e))
    areas = None
    if 'cws_areas' in p:
        with open(p['cws_areas'], encoding='utf-8') as f:
            areas = Areas(json.load(f)['features'])
        log(f'Water service areas: {len(areas.parts):,} polygons')
    wt, s_wt, water_health, cws = (water(p['sdwa'], cty, by_name, st_fips, areas.points() if areas else None) if 'sdwa' in p
                                   else ({}, {'error': 'not downloaded'}, {}, set()))
    where = areas.info() if areas else {}
    wt = {f: [row + [where.get(row[0])] for row in rows] for f, rows in wt.items()}
    if areas:
        s_wt['mapped_area'] = len(cws & set(where))
    eff, s_eff = effluent(p['npdes_eff']) if 'npdes_eff' in p else ({}, {'error': 'not downloaded'})
    prm, s_prm = {}, {'error': 'not downloaded'}
    if 'npdes' in p:
        try:
            prm, s_prm = permits(p['npdes'])
        except Exception as e:                   # an unreadable file leaves permits out, and the site then says nothing about them
            log('Water permit file not readable (permits left out this run):', repr(e))
            del src['npdes']
    fac, frs_fips, s_fac = epa_sites(p['echo'], cty, by_name, st_fips, water_health, eff, prm)
    own, s_own, cas, s_cas = {}, {'error': 'not downloaded'}, {}, {'error': 'not downloaded'}
    try:
        import epa_owners
        o_rows, s_own, m_own = epa_owners.owners_download(cache, max_age)
        own = epa_owners.owners(o_rows, {x[0] for rows in fac.values() for x in rows if x})
        s_own['listed_sites_with_owner'], src['frs_org'] = len(own), m_own
        del o_rows
    except Exception as e:
        own = {}
        log('EPA owners and operators not available (left out this run):', repr(e))
    try:
        import epa_owners
        p['epa_cases'], m_cas = download('epa_cases', SOURCES['epa_cases'][1], cache, max_age)
        cas, loose, s_cas = epa_owners.cases(p['epa_cases'], frs_fips)
        write(os.path.join(cache, 'cases_no_county.json'), loose)
        src['epa_cases'] = m_cas
    except Exception as e:
        cas = {}
        log('EPA enforcement cases not available (left out this run):', repr(e))
    s_prm['on_listed_sites'] = len({q[0] for rows in fac.values() for x in rows if x for q in x[-2] or []})
    s_fac['water_permits'] = s_prm
    s_fac['discharge_readings'] = s_eff
    s_fac['sites_with_readings_over_limits'] = sum(1 for rows in fac.values() for x in rows if x and x[-1])
    mn, ctl_c, op_c, s_mn = mines(p['msha_mines'], p['msha_history'], p['msha_viol'], cty, st_fips, by_name)
    tr, par_c, s_tr = tri(p['tri'], cty, by_name, frs_fips, st_fips)
    if 'acs_b01001' in p:
        ejr, s_ej = ej(p['cenpop'], p['acs_c17002'], p['acs_b01001'], fac, mn, tr, cty, areas,
                       {pid: water_health.get(pid, 0) for pid in cws})      # a system with no violations on record counts 0
        s_ej['acs_years'] = f"{src['acs_c17002']['year'] - 4}-{src['acs_c17002']['year']}"
    else:
        ejr, s_ej = {}, {'error': 'Census files not downloaded'}

    rows, total = [], 0
    sup_items, sup_counts = privacy.load_suppressions(), {}
    for f, c in sorted(cty.items()):
        facs = fac.get(f, [])
        listed = [x for x in facs if x]
        m, t, w, e = mn.get(f, []), tr.get(f, []), wt.get(f, []), ejr.get(f, [])
        listed.sort(key=lambda x: (-x[15], -x[9], -(x[8] or 0), x[1] or ''))
        m.sort(key=lambda x: (x[6] != 'Active', -x[14], x[1] or ''))
        t.sort(key=lambda x: -(x[9] or 0))
        w.sort(key=lambda x: (-x[7], -x[5], -(x[2] or 0)))
        counts = {'epa_sites': len(facs), 'epa_listed': len(listed), 'epa_active': sum(1 for x in listed if x[5]),
                  'epa_flagged': sum(1 for x in listed if x[14]), 'epa_high': sum(1 for x in listed if x[15] == 2),
                  'epa_over_limits': sum(1 for x in listed if x[-1]),
                  'epa_readings_over_limits': sum({e_['id']: e_['exceedances'] for x in listed if x[-1] for e_ in x[-1]}.values()),   # a permit shared by sites counts once
                  **(permit_counts(listed) if prm else {}), **(coal_permits.counts(coal.get(f, [])) if coal else {}),
                  **(blm_cases.counts(land.get(f, [])) if land else {}),
                  **({'epa_with_owner': sum(1 for x in listed if x[0] in own)} if own else {}), **({'epa_cases': len(cas.get(f, []))} if cas else {}),
                  'epa_penalties_5y': shared_once(listed), 'epa_penalties_5y_site_sum': sum(x[10] for x in listed), 'mines': len(m), 'mines_active': sum(1 for x in m if x[6] == 'Active'),
                  'mine_citations': sum(x[14] for x in m), 'tri': len(t), 'tri_lbs': sum(x[9] for x in t),
                  'water_systems': len(w), 'water_health_last5': sum(x[7] for x in w),
                  'ej_block_groups': len(e), 'ej_people': sum(x[3] for x in e),
                  'ej_top_fifth': sum(1 for x in e if (x[20] or 0) >= 80), 'ej_top_fifth_people': sum(x[3] for x in e if (x[20] or 0) >= 80)}
        total += write(os.path.join(out, 'c', f + '.json'), suppress({
            'fips': f, 'name': c['name'], 'state': c['state'], 'center': c['center'], 'as_of': TODAY, 'counts': counts,
            'fac': listed, 'mines': m, 'tri': t, 'water': w, 'ej': e, **({'coal': coal.get(f, [])} if coal else {}), **({'land': land.get(f, [])} if land else {}),
            **({'own': [r for x in listed for r in own.get(x[0], ())]} if own else {}), **({'cases': cas.get(f, [])} if cas else {})}, sup_items, sup_counts))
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
        'cols': {'fac': FAC_COLS, 'mines': MINE_COLS, 'tri': TRI_COLS, 'water': WATER_COLS, 'ej': EJ_COLS, **({'coal': coal_permits.COLS} if coal else {}), **({'land': blm_cases.COLS} if land else {}),
                 **({'own': epa_owners.OWN_COLS} if own else {}), **({'cases': epa_owners.CASE_COLS} if cas else {})},
        'ej_weights': EJ_WEIGHTS,
        'flags': FLAG_LABELS, 'programs': PROGRAM_LABELS,
        'suppressions_applied': sup_counts,
        'stats': {'epa': s_fac, 'mines': s_mn, 'tri': s_tr, 'water': s_wt, 'ej': s_ej, 'coal': s_coal, 'land': s_land, 'owners': s_own, 'cases': s_cas, 'counties': len(cty)},
        'bytes': {'county_files': total, 'search': s_size, 'index': i_size},
        'rules': {
            'epa_listed': 'Active sites, plus inactive sites with any enforcement, penalty or informal action on record. Inactive sites with nothing on record are counted, not listed.',
            'dmr': "Discharge readings over limits (fac column dmr): per water permit, the values the facility itself reported above its permit limit in the last 3 years (EPA ICIS-NPDES effluent violations, code E90), counted once per reported value, with EPA's exceedance %. Same Discharge Monitoring Reports as EPA's effluent charts.",
            'permits': "Water-discharge permits (fac column permits: ID, status, effective date, end date): individual NPDES permits only, current version, from EPA ICIS-NPDES. EFF = in force, ADC = past its end date but kept in force while renewal is pending, EXP = expired in EPA's record. Coverage under general permits is not listed. An end date is not a public notice.",
            'flags': 'Flags are questions worth asking, with evidence, never accusations. Silence means problems on record with no response on record: warning letters and formal actions count as a response. Inspection flags only where there were problems to inspect (out of compliance 4+ of the last 12 quarters), and only for air, water-permit and hazardous-waste programs (EPA data does not reliably carry drinking-water site visits). High priority only while EPA still lists a violation, and for drinking-water-only sites only with a health-based violation.',
            'mines': 'Every mine MSHA lists. Citations: operator citations only, vacated citations excluded. Operators and controllers who are individuals (MSHA type PERSON, or a name with no company word) are shown only as named in MSHA records, labelled as individuals, and are not searchable.',
            'tri': 'Self-reported by the facility to EPA for the latest year available. Releases are legal unless they break a permit: amounts, not violations.',
            'water': "Active community water systems, placed in each county they serve (EPA SDWIS). Where the county on record no longer exists (Connecticut's planning regions), placed by the system's mapped service area. Violations by distinct violation ID.",
            'coal': 'Coal mining permits as the federal surface-mining office (OSMRE) lists them from the state programs, one row per permit number, at whatever date each state last sent its data. Released = land reclaimed and bond returned; interim = a permit from the first years of the 1977 mining law or before; none = no status given. Names that may be individuals are withheld.',
            'land': 'Mining plans, exploration notices and coal cases on federal land as the Bureau of Land Management lists them, one row per case number, with the one holder BLM names. Names that may be individuals, and the titles of their cases, are withheld. Split-estate consents and closed cases with no company named are counted, not listed.',
            'own': 'Owners, operators and parent companies as reported to EPA programs or state agencies (FRS). They can be old, and one site ID can cover several businesses. Only names that are plainly a company or a government body are kept.',
            'cases': 'Formal enforcement cases EPA led, one row per case number. Amounts are for the whole case, which can cover many sites and name many parties: never add them up per site or per party. Parties that may be individuals are counted, not named, and case titles are not shown.',
            'location': ('loc_ok = 0 when a record\'s coordinates are more than 10 km outside its county\'s outline (30 km over open water); such records are listed but not drawn on the map.' if SHAPES else 'loc_ok = 0 when a record\'s coordinates are far outside its county; such records are listed but not drawn on the map.'),
            'county_from': 'c = the agency\'s county code, n = the agency\'s county name, l = estimated: the nearest county to the record\'s coordinates (within its state when known).',
            'penalties': 'Site penalties are ECHO\'s 5-year totals; one action can cover several sites. County totals count sites with the same amount and the same last formal-action date once (an estimate).',
            'joins': 'Official IDs only: FRS, MSHA mine ID, TRI ID, PWSID, county FIPS.',
            'ej': "Open EJ Score: our own open formula, not EPA's EJScreen. One row per Census block group with residents. Records within 1 mile of the block group's 2020 population center count fully, 1 to 3 miles half: flagged EPA sites (high priority counts double), discharge readings over permit limits (EPA ECHO, last 13 quarters), TRI pounds (latest year), MSHA citations (last 5 years). Drinking water: health-based violations in the last 5 years of the community water systems whose service area (EPA's national boundaries: state-provided where states publish them, EPA-modeled elsewhere) contains the population center; a block group inside no mapped service area has no drinking-water value. Vulnerability: share below twice the poverty line and share under 5 or over 64 (ACS 5-year estimates). Every percentile compares block groups in the same state. Score = weighted average of the available percentiles (weights in ej_weights); p_score = the score's percentile in the state. An ingredient with no value is left out of that block group's score, never counted as zero."},
    }
    write(os.path.join(out, 'meta.json'), meta)
    log(f'wrote {len(rows)} county files, {total / 1e6:.1f} MB; search {s_size / 1e6:.1f} MB; index {i_size / 1e6:.2f} MB')
    log(json.dumps(meta['stats'], indent=1))


if __name__ == '__main__':
    main(sys.argv)
