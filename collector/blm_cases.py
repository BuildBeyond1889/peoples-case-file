"""Federal land cases from the Bureau of Land Management: mining plans, exploration notices and coal leases (MLRS).

Source: three public BLM layers. BLM asks to be cited and says the data are "as is" and not legal documents. One row per case.

Who is shown: only a holder BLM lists in a holder's role (operator, claimant, lessee, applicant ...). Government offices, agents
and former holders are never shown as the holder. A name that may be an individual, a family, a trust or an estate is withheld,
and so is the title of that case; a title with no holder shown is kept only if it plainly names a mine, a project or a company.
Not listed, only counted: split-estate consents (they name the people who own the surface) and closed cases with no holder given.
Placed in a county by the middle of the case's largest mapped area; BLM can't map every case, and those have a state only.
"""
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coal_permits as K  # noqa: E402
import national as N  # noqa: E402

HUB = 'https://nlsdbpubgis.blm.gov/arcgishub/rest/services/HUB/BLM_Natl_MLRS_{}/FeatureServer'
ITEM = 'https://www.arcgis.com/home/item.html?id='
SETS = {       # source key: (kind, layer name, fewest records believed, title, public page)
    'blm_plans': ('plan', 'Locatable_Plans_Of_Operations', 500, 'BLM MLRS: Locatable Plans of Operations', ITEM + '2ba74f2e88934c988b80c3e6772ca099'),
    'blm_notices': ('notice', 'Locatable_Notices', 500, 'BLM MLRS: Locatable Notices', ITEM + '77fdce23b54d4e259e1d2735c639838c'),
    'blm_coal': ('coal', 'Coal_Cases', 2000, 'BLM MLRS: Coal Cases', ITEM + '42fddf0138da4c46bc47ff470cb97776'),
}
FIELDS = ('OBJECTID', 'CSE_NR', 'GEO_STATE', 'CSE_TYPE_NR', 'BLM_PROD', 'CSE_DISP', 'CSE_DISP_DT', 'CSE_NAME', 'CMMDTY', 'EFF_DT', 'EXP_DT',
          'CUST_NM_SEC', 'INT_REL_SEC', 'RCRD_ACRS')
COLS = ['case', 'state', 'kind', 'type', 'name', 'withheld', 'role', 'title', 'mineral', 'status', 'since', 'start', 'end', 'acres', 'lon', 'lat']
STATUS = {'Authorized': 'authorized', 'Pending': 'pending', 'Interim': 'interim', 'Closed': 'closed'}
ORDER = {'pending': 0, 'authorized': 1, 'interim': 2, 'closed': 3}
HOLDER = {'Operator', 'Claimant', 'Applicant', 'Lessee', 'Sublessee', 'Licensee', 'Permittee', 'Owner', 'Proponent', 'All Interest', 'Corporation', 'Not Applicable'}
NO_ROLE = {'All Interest', 'Corporation', 'Not Applicable'}         # says nothing a reader can use
SPLIT_ESTATE = '342701'
FAMILY = re.compile(r'\b(trust|trustees?|estate|family|heirs|et ?al|et ?ux)\b', re.I)
FORM = re.compile(r'\b(llc|l\.l\.c|inc|corp|corporation|ltd|limited|lp|llp|company|bank)\b', re.I)
PROJECT = re.compile(r'\b(mines?|pit|pits|quarry|project|mill|millsite|exploration|expansion|drilling|plan of operations)\b', re.I)
TYPES = {'NON-REG COMP COAL LEASE-LBA': 'Coal lease by application', 'REGIONAL COAL LEASE COMP': 'Regional competitive coal lease',
         'COAL LEASE PREFERENCE RIGHT': 'Preference-right coal lease'}      # BLM's shorthand, spelled out
NO_VALUE = {'', 'NONE', 'TO BE DEFINED', 'N/A', 'NA', 'NULL'}
PAGE_SIZE = 1000


def _get(url, params, tries=4):
    u = url + '?' + urllib.parse.urlencode(dict(f='json', **params))
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': N.UA}), timeout=120) as r:
                d = json.load(r)
            if 'error' in d:
                raise RuntimeError(f"BLM answered with an error ({d['error'].get('code')})")
            return d
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(5 * (i + 1))


def _one(key, cache, max_age_days):
    kind, layer, least, title, page_url = SETS[key]
    p, base = os.path.join(cache, key + '.json'), HUB.format(layer)
    if not (os.path.exists(p) and time.time() - os.path.getmtime(p) < max_age_days * 86400):
        q = f"{base}/{_get(base, {})['layers'][0]['id']}/query"
        ids = sorted(_get(q, {'where': '1=1', 'returnIdsOnly': 'true'})['objectIds'])
        rows = []
        for i in range(0, len(ids), PAGE_SIZE):
            a, b = ids[i], ids[min(i + PAGE_SIZE, len(ids)) - 1]
            for f in _get(q, {'where': f'OBJECTID>={a} and OBJECTID<={b}', 'outFields': ','.join(FIELDS), 'outSR': 4326, 'returnGeometry': 'true',
                              'maxAllowableOffset': 0.001, 'geometryPrecision': 5, 'resultRecordCount': PAGE_SIZE})['features']:
                c = K.center((f.get('geometry') or {}).get('rings'))
                rows.append([f['attributes'].get(k) for k in FIELDS] + [list(c) if c else None])
        if len({r[0] for r in rows}) != len(ids) or len(ids) < least:
            raise ValueError(f'{key}: {len(rows)} records received, the layer lists {len(ids)}')
        with open(p + '.part', 'w', encoding='utf-8') as f:
            json.dump(rows, f, separators=(',', ':'))
        os.replace(p + '.part', p)
    with open(p, 'rb') as f:
        b = f.read()
    return key, json.loads(b), {'title': title, 'url': page_url, 'api': base, 'file': os.path.basename(p), 'bytes': len(b),
                                'sha256': hashlib.sha256(b).hexdigest(), 'raw_published': False,
                                'pulled': dt.datetime.fromtimestamp(os.path.getmtime(p), dt.timezone.utc).isoformat(timespec='seconds')}


def download(cache, max_age_days=6):
    """({source key: rows}, {source key: meta}). All three or nothing, so a missing one is never read as "none here"."""
    with ThreadPoolExecutor(3) as ex:
        got = list(ex.map(lambda k: _one(k, cache, max_age_days), SETS))
    return {k: r for k, r, _ in got}, {k: m for k, _, m in got}


def text(v):
    v = N.clean((v or '').strip())
    return v if v and v.upper() not in NO_VALUE else None


def private(name):
    """May be an individual or a family, whatever other word is in the name."""
    return N.is_person(name) or bool(FAMILY.search(name)) and not FORM.search(name)


def tidy(v):
    """BLM writes the same thing in capitals or not: 'GOLD, LODE' -> 'Gold, lode'."""
    return v[:1].upper() + v[1:].lower() if v and v.isupper() else v


def build(sets, areas, cty, today=None):
    """({county: [row in COLS order, ...]}, [rows with a state but no county], stats)."""
    today = today or N.TODAY
    far = str(int(today[:4]) + 60) + today[4:]
    out, loose, stats, seen = defaultdict(list), [], defaultdict(int), set()
    for key, rows in sets.items():
        kind = SETS[key][0]
        for r in rows:
            x = dict(zip(FIELDS + ('at',), r))
            case, st = text(x['CSE_NR']), STATUS.get(x['CSE_DISP'])
            if not case or not st or case in seen:
                stats['unreadable'] += 1
                continue
            seen.add(case)
            if str(x['CSE_TYPE_NR']) == SPLIT_ESTATE:
                stats['split_estate_not_listed'] += 1
                continue
            role = x['INT_REL_SEC']
            name = text(x['CUST_NM_SEC']) if role in HOLDER else None
            hide = bool(name) and private(name)
            name = None if hide else name
            if st == 'closed' and not name:
                stats['closed_without_company'] += 1
                continue
            title = text(x['CSE_NAME'])
            if title and (hide or not name and not (N.CO_WORDS.search(title) or PROJECT.search(title)) or FAMILY.search(title)):
                title = None
                stats['titles_withheld'] += 1
            at = x['at']
            fips = next((f for f in sorted(areas.containing(at[0], at[1])) if f in cty), None) if at else None
            state = cty[fips]['state'] if fips else text(x['GEO_STATE'])
            if not state:
                stats['unreadable'] += 1
                continue
            row = [case, state, kind, (lambda t: TYPES.get((t or '').upper()) or tidy(t))(text(x['BLM_PROD'])), name, 1 if hide else 0, role if name and role not in NO_ROLE else None, title,
                   tidy(re.sub(r',? *\(U308 CONTENT\)', '', text(x['CMMDTY']) or '', flags=re.I) or None), st, K.day(x['CSE_DISP_DT'], today), K.day(x['EFF_DT'], today), K.day(x['EXP_DT'], far),
                   round(x['RCRD_ACRS']) if (x['RCRD_ACRS'] or 0) >= 1 else None, round(at[0], 4) if fips else None, round(at[1], 4) if fips else None]
            (out[fips] if fips else loose).append(row)
            stats['cases'] += 1
            stats[kind] += 1
            stats[f'{kind}_{st}'] += 1
            stats['names_withheld'] += hide
            stats['with_company'] += name is not None
            stats['no_county'] += not fips
    for v in out.values():
        v.sort(key=lambda r: (ORDER[r[9]], ('plan', 'coal', 'notice').index(r[2]), r[4] is None, r[4] or '', r[0]))
    stats['states'] = len({r[1] for v in [*out.values(), loose] for r in v})
    return dict(out), loose, dict(stats)


def counts(rows):
    return {'land_cases': len(rows), 'land_pending': sum(1 for r in rows if r[9] == 'pending')}
