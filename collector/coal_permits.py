"""Coal mining permits, every coal state that reports to the federal surface-mining office (OSMRE GeoMine).

Source: Surface Coal Mine Operation Permit Boundaries, a federal layer refreshed from the state programs. Its metadata says
"No limitations on public access" and that states update at different speeds, so every permit is shown "as OSMRE lists it".

One row per permit number and state program (a permit can have many mapped areas). Not used, because the values can't be
trusted: the application type (decades-old Ohio permits are marked "pending") and most areas in acres (some states give one
figure per pit). Rows without a permit number are counted, not listed. A name with no company word may be an individual: it is
never kept, only marked. Placed in a county by the map point of the permit's largest area (Census county boundaries).
"""
import datetime as dt
import hashlib
import json
import os
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import national as N  # noqa: E402

LAYER = 'https://geodata.osmre.gov/arcgis/rest/services/GeoMine/AllCoalmineOperations/MapServer/0'
PAGE = 'https://catalog.data.gov/dataset/surface-coal-mine-operation-permit-boundaries'
CB = 'https://www2.census.gov/geo/tiger/GENZ{year}/shp/cb_{year}_us_county_500k.zip'
FIELDS = ('objectid', 'permittee', 'company', 'coalmine_op_status', 'mine_name', 'permit_id', 'msha_id', 'calculated_area',
          'permit_approval_date', 'edit_date', 'contact')
COLS = ['permit', 'state', 'name', 'withheld', 'operator', 'mine', 'msha', 'status', 'approved', 'updated', 'lon', 'lat']
STATUS = {1: 'active', 2: 'inactive', 3: 'abandoned', 4: 'none', 5: 'revoked', 6: 'interim', 7: 'released'}   # OSMRE's codes
ORDER = {'active': 0, 'inactive': 1, 'revoked': 2, 'abandoned': 3, 'none': 4, 'interim': 5, 'released': 6}
NO_ID = {'', 'UNKNOWN', 'NA', 'N/A', 'NONE', 'NULL', '0'}
PAGE_SIZE = 2000
PROGRAM_STATE = {4: 'TN'}      # Tennessee's map points in the federal file are wrong (they fall outside the US): no county, state only


def tls():
    """OSMRE's server leaves its intermediate certificate out of the chain (Windows fetches it by itself, Linux does not). The
    missing link is kept in certs/ (DigiCert's public file, valid to March 2031). The chain is still checked up to a trusted root."""
    c = ssl.create_default_context()
    c.load_verify_locations(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'certs', 'digicert-global-g2-tls-rsa-sha256-2020-ca1.pem'))
    return c


def _get(params, tries=4):
    u = LAYER + '/query?' + urllib.parse.urlencode(dict(f='json', **params))
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': N.UA}), timeout=120, context=tls()) as r:
                d = json.load(r)
            if 'error' in d:
                raise RuntimeError(f"OSMRE answered with an error ({d['error'].get('code')})")
            return d
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(5 * (i + 1))


def center(rings):
    """(lon, lat, size) of the middle of the box around the largest ring."""
    best = None
    for r in rings or ():
        xs, ys = [p[0] for p in r], [p[1] for p in r]
        a = (max(xs) - min(xs)) * (max(ys) - min(ys))
        if best is None or a > best[2]:
            best = ((max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, a)
    return best


def download(cache, max_age_days=6):
    """Every record with only FIELDS and one map point. A list that doesn't match the layer's own count is refused."""
    p = os.path.join(cache, 'osmre_coal_permits.json')
    if not (os.path.exists(p) and time.time() - os.path.getmtime(p) < max_age_days * 86400):
        ids = sorted(_get({'where': '1=1', 'returnIdsOnly': 'true'})['objectIds'])

        def page(i):
            a, b = ids[i], ids[min(i + PAGE_SIZE, len(ids)) - 1]
            out = []
            for f in _get({'where': f'objectid>={a} and objectid<={b}', 'outFields': ','.join(FIELDS), 'outSR': 4326,
                           'returnGeometry': 'true', 'maxAllowableOffset': 0.001, 'geometryPrecision': 5,
                           'resultRecordCount': PAGE_SIZE})['features']:
                c = center((f.get('geometry') or {}).get('rings'))
                out.append([f['attributes'].get(k) for k in FIELDS] + [list(c) if c else None])
            return out
        with ThreadPoolExecutor(3) as ex:
            rows = [r for x in ex.map(page, range(0, len(ids), PAGE_SIZE)) for r in x]
        if len({r[0] for r in rows}) != len(ids) or len(ids) < 50000:
            raise ValueError(f'coal permits: {len(rows)} records received, the layer lists {len(ids)}')
        with open(p + '.part', 'w', encoding='utf-8') as f:
            json.dump(rows, f, separators=(',', ':'))
        os.replace(p + '.part', p)
    with open(p, 'rb') as f:
        h = hashlib.sha256(f.read()).hexdigest()
    return p, {'title': 'OSMRE GeoMine: Surface Coal Mine Operation Permit Boundaries (from the state programs)', 'url': PAGE, 'api': LAYER,
               'file': os.path.basename(p), 'bytes': os.path.getsize(p), 'sha256': h, 'raw_published': False,
               'pulled': dt.datetime.fromtimestamp(os.path.getmtime(p), dt.timezone.utc).isoformat(timespec='seconds')}


def county_areas(cache, years):
    """Census county boundaries as a point lookup (national.Areas; the 'pwsid' it carries is the county FIPS here)."""
    import tiles
    import zipfile
    last = None
    for y in years:
        p = os.path.join(cache, f'cb_{y}_us_county_500k.zip')
        try:
            if not os.path.exists(p):
                with urllib.request.urlopen(urllib.request.Request(CB.format(year=y), headers={'User-Agent': N.UA}), timeout=300) as r, \
                        open(p + '.part', 'wb') as f:
                    f.write(r.read())
                os.replace(p + '.part', p)
            z = zipfile.ZipFile(p)
            shp = next(n for n in z.namelist() if n.endswith('.shp'))
            ids = tiles.dbf_field(z.read(shp[:-4] + '.dbf'), 'GEOID')
            return N.Areas([{'properties': {'PWSID': i}, 'geometry': g} for i, g in zip(ids, tiles.shp_polygons(z.read(shp))) if g])
        except Exception as e:
            last = e
    raise RuntimeError(f'county boundaries not available: {last!r}')


def day(ms, today):
    """Milliseconds since 1970 -> date. Dates before 1900 or in the future are typing errors: unknown."""
    if ms is None:
        return None
    try:
        d = (dt.datetime(1970, 1, 1) + dt.timedelta(milliseconds=ms)).date().isoformat()
    except OverflowError:
        return None
    return d if '1900' < d <= today else None


def msha(v):
    v = re.sub(r'\D', '', v or '')
    return v if len(v) == 7 and int(v) else None


def same(a, b):
    return N.norm(a) == N.norm(b)


def build(rows, areas, cty, today=None):
    """({county: [row in COLS order, ...]}, [rows with a state but no county], stats)."""
    today = today or N.TODAY
    stats, by = defaultdict(int), defaultdict(list)
    for r in rows:
        x = dict(zip(FIELDS + ('at',), r))
        x['permit_id'] = N.clean((x['permit_id'] or '').strip()) or ''
        if x['permit_id'].upper() in NO_ID:
            stats['without_permit_number'] += 1
            continue
        by[x['contact'], x['permit_id']].append(x)
    out, loose = defaultdict(list), []
    for (prog, pid), xs in by.items():
        xs.sort(key=lambda x: (ORDER.get(STATUS.get(x['coalmine_op_status'], 'none'), 9), -(x['at'] or [0, 0, 0])[2], x['objectid']))
        x = xs[0]                                  # the areas still open come first, then the largest
        fips = next((f for a in xs if a['at'] for f in sorted(areas.containing(a['at'][0], a['at'][1])) if f in cty), None)
        if not fips:
            stats['no_county'] += 1
            if prog not in PROGRAM_STATE:
                continue
        first = lambda k: next((N.clean(a[k].strip()) for a in xs if (a[k] or '').strip()), None)  # noqa: E731
        name, op, mine = first('permittee') or first('company'), first('company'), first('mine_name')
        hide = bool(name) and N.is_person(name)
        op = op if op and not hide and not N.is_person(op) and not same(op, name) else None
        at = next(a['at'] for a in xs if a['at']) if fips else (None, None)
        ids = {msha(a['msha_id']) for a in xs} - {None}
        st = STATUS.get(x['coalmine_op_status'], 'none')
        row = [pid, cty[fips]['state'] if fips else PROGRAM_STATE[prog], None if hide else name, 1 if hide else 0, op,
                          mine if mine and mine.upper() not in NO_ID else None, ids.pop() if len(ids) == 1 else None, st,
                          min(filter(None, (day(a['permit_approval_date'], today) for a in xs)), default=None),
                          max(filter(None, (day(a['edit_date'], today) for a in xs)), default=None), at[0] and round(at[0], 4), at[1] and round(at[1], 4)]
        (out[fips] if fips else loose).append(row)
        stats['permits'] += 1
        stats[st] += 1
        stats['names_withheld'] += hide
        stats['with_msha_id'] += row[6] is not None
    for v in out.values():
        v.sort(key=lambda r: (ORDER[r[7]], r[2] is None, r[2] or '', r[0]))
    stats['states'] = len({r[1] for v in [*out.values(), loose] for r in v})
    return dict(out), loose, dict(stats)


def counts(rows):
    return {'coal_permits': len(rows), 'coal_active': sum(1 for r in rows if r[7] == 'active'), 'coal_revoked': sum(1 for r in rows if r[7] == 'revoked')}
