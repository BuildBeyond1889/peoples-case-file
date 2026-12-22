"""Phase B: inputs for the national map tiles (PMTiles), built from the checked county files.

    python collector/tiles.py prep  <nat> <workdir> --cache <cache>   # line-delimited GeoJSON per layer
    (tippecanoe turns those into <nat>/points.pmtiles, ej.pmtiles and water.pmtiles; see .github/workflows/national.yml)
    python collector/tiles.py stamp <nat>                             # record the tile files in meta.json

Only what the map needs to draw and to find the record again (county FIPS + record id); every card is still read
from the county file. Nothing about people: points carry ids and counts, neighborhoods carry their score.
Neighborhood shapes: Census cartographic boundary block groups (500k), the same vintage as the ACS estimates.
"""
import io, json, os, struct, sys, urllib.request, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import national as N  # noqa: E402

CB_URL = 'https://www2.census.gov/geo/tiger/GENZ{year}/shp/cb_{year}_us_bg_500k.zip'
PILOT = {'21095', '26049'}           # pilot counties draw their own richer layers (site/app.js)

# zoom at which each kind of point first appears (tippecanoe per-feature minzoom)
def fac_minzoom(level, active):
    return 3 if level == 2 else 5 if level == 1 else 8 if active else 10


def mine_minzoom(active, cites):
    return 5 if cites else 7 if active else 9


def point(lon, lat, props, minzoom):
    return {'type': 'Feature', 'tippecanoe': {'minzoom': minzoom},
            'geometry': {'type': 'Point', 'coordinates': [round(lon, 5), round(lat, 5)]}, 'properties': props}


def county_points(f, d, cols):
    """(layer, feature) for every drawable record of one county file."""
    if f in PILOT:
        return
    F, M, T = ({c: i for i, c in enumerate(cols[k])} for k in ('fac', 'mines', 'tri'))
    for x in d.get('fac') or []:
        if x[F['lon']] is None or not x[F['loc_ok']]:
            continue
        lv, act = x[F['level']] or 0, 1 if x[F['active']] else 0
        yield 'fac', point(x[F['lon']], x[F['lat']], {'f': f, 'k': x[F['frs']], 'level': lv, 'active': act}, fac_minzoom(lv, act))
    for x in d.get('mines') or []:
        if x[M['lon']] is None or not x[M['loc_ok']]:
            continue
        act, cites = 1 if x[M['status']] == 'Active' else 0, x[M['citations']] or 0
        yield 'mines', point(x[M['lon']], x[M['lat']], {'f': f, 'k': x[M['id']], 'active': act, 'cites': cites}, mine_minzoom(act, x[M['last5']]))
    for x in d.get('tri') or []:
        if x[T['lon']] is None or not x[T['loc_ok']]:
            continue
        yield 'tri', point(x[T['lon']], x[T['lat']], {'f': f, 'k': x[T['tri']], 'lbs': x[T['lbs']] or 0}, 5)


# ------------------------------------------------------------------ shapefile (polygons) ----
def dbf_field(raw, name):
    """Values of one field of a dBASE table, in record order."""
    nrec, hlen, rlen = struct.unpack('<IHH', raw[4:12])
    pos, off, fld = 32, 1, None
    while raw[pos] != 0x0D:
        fname = raw[pos:pos + 11].split(b'\0')[0].decode('ascii')
        flen = raw[pos + 16]
        if fname == name:
            fld = (off, flen)
        off += flen
        pos += 32
    if not fld:
        raise KeyError(name)
    return [raw[hlen + i * rlen + fld[0]: hlen + i * rlen + fld[0] + fld[1]].decode('latin-1').strip() for i in range(nrec)]


def ring_area(r):
    return sum(r[i - 1][0] * r[i][1] - r[i][0] * r[i - 1][1] for i in range(len(r))) / 2


def shp_polygons(raw):
    """Polygon shapes of a .shp file, in record order, as GeoJSON geometries (None for null shapes).
    Shapefile outer rings run clockwise and holes counter-clockwise; each hole joins the outer ring before it."""
    pos, out = 100, []
    while pos + 8 <= len(raw):
        clen = struct.unpack('>i', raw[pos + 4:pos + 8])[0] * 2
        rec = raw[pos + 8:pos + 8 + clen]
        pos += 8 + clen
        if struct.unpack('<i', rec[:4])[0] == 0:
            out.append(None)
            continue
        nparts, npts = struct.unpack('<ii', rec[36:44])
        parts = list(struct.unpack(f'<{nparts}i', rec[44:44 + 4 * nparts])) + [npts]
        xy = struct.unpack(f'<{2 * npts}d', rec[44 + 4 * nparts:44 + 4 * nparts + 16 * npts])
        polys = []
        for a, b in zip(parts, parts[1:]):
            ring = [[round(xy[2 * i], 5), round(xy[2 * i + 1], 5)] for i in range(a, b)]
            if len(ring) < 4:
                continue
            if ring_area(ring) < 0 or not polys:      # clockwise: a new outer ring
                polys.append([ring[::-1]])            # GeoJSON outer rings run counter-clockwise
            else:
                polys[-1].append(ring[::-1])
        out.append({'type': 'MultiPolygon', 'coordinates': polys} if polys else None)
    return out


def block_groups(path):
    z = zipfile.ZipFile(path)
    shp = next(n for n in z.namelist() if n.endswith('.shp'))
    geoms = shp_polygons(z.read(shp))
    ids = dbf_field(z.read(shp[:-4] + '.dbf'), 'GEOID')
    if len(ids) != len(geoms):
        raise RuntimeError(f'block groups: {len(ids)} ids, {len(geoms)} shapes')
    return dict(zip(ids, geoms))


def cb_download(year, cache):
    url = CB_URL.format(year=year)
    path = os.path.join(cache, os.path.basename(url))
    if not os.path.exists(path):
        N.log(f'block-group shapes: downloading {url}')
        req = urllib.request.Request(url, headers={'User-Agent': N.UA})
        with urllib.request.urlopen(req, timeout=600) as r, open(path + '.part', 'wb') as f:
            while b := r.read(1 << 22):
                f.write(b)
        os.replace(path + '.part', path)
    return path, url


def water_areas(path, systems):
    """Service-area shapes (EPA) of the active community systems in the county files. systems: PWSID -> [county FIPS list,
    health-based violations in 5 years]. Bigger areas get a lower `o`, so a town drawn inside a county-wide district stays on top."""
    with open(path, encoding='utf-8') as fh:
        feats = json.load(fh)['features']
    for f in feats:
        p, g = f.get('properties') or {}, f.get('geometry') or {}
        s = systems.get(p.get('PWSID'))
        if not s or not g.get('coordinates'):
            continue
        polys = [g['coordinates']] if g['type'] == 'Polygon' else g['coordinates'] if g['type'] == 'MultiPolygon' else []
        size = sum(abs(ring_area(r[0])) for r in polys if r)
        if not size:
            continue
        props = {'k': p['PWSID'], 'f': ','.join(sorted(s[0])), 'hb': s[1], 'o': -round(size * 1e5)}
        if p.get('modeled') is not None:
            props['m'] = p['modeled']
        yield {'type': 'Feature', 'geometry': g, 'properties': props}


# ------------------------------------------------------------------ commands ----
def prep(nat, work, cache):
    os.makedirs(work, exist_ok=True)
    meta = json.load(open(os.path.join(nat, 'meta.json'), encoding='utf-8'))
    cols = meta['cols']
    outs = {k: open(os.path.join(work, k + '.ndjson'), 'w', encoding='utf-8') for k in ('fac', 'mines', 'tri')}
    counts = dict.fromkeys(outs, 0)
    ej = {}
    W = {c: i for i, c in enumerate(cols.get('water') or [])}
    systems = {}
    E = {c: i for i, c in enumerate(cols.get('ej') or [])}
    for name in sorted(os.listdir(os.path.join(nat, 'c'))):
        f = name[:-5]
        d = json.load(open(os.path.join(nat, 'c', name), encoding='utf-8'))
        for layer, feat in county_points(f, d, cols):
            outs[layer].write(json.dumps(feat, separators=(',', ':')) + '\n')
            counts[layer] += 1
        for r in (d.get('water') or []) if W else ():
            systems.setdefault(r[W['pwsid']], [set(), r[W['health_last5']] or 0])[0].add(f)
        if E and f not in PILOT:
            for r in d.get('ej') or []:
                ej[r[E['geoid']]] = (f, r[E['score']], r[E['p_score']])
    for o in outs.values():
        o.close()
    n_ej = 0
    if ej:
        acs = (meta['stats'].get('ej') or {}).get('acs_years', '')
        year = int(acs[-4:]) if acs[-4:].isdigit() else int(meta['built'][:4]) - 2
        path, url = cb_download(year, cache)
        shapes = block_groups(path)
        with open(os.path.join(work, 'ej.ndjson'), 'w', encoding='utf-8') as o:
            for g, (f, s, p) in ej.items():
                geom = shapes.get(g)
                if not geom:
                    continue
                o.write(json.dumps({'type': 'Feature', 'geometry': geom, 'properties': {'g': g, 'f': f, 'score': s, 'p': p}},
                                   separators=(',', ':')) + '\n')
                n_ej += 1
        json.dump({'url': url, 'year': year}, open(os.path.join(work, 'ej-source.json'), 'w'))
    areas = os.path.join(cache, 'cws_service_areas.geojson')
    if systems and os.path.exists(areas):
        with open(os.path.join(work, 'water.ndjson'), 'w', encoding='utf-8') as o:
            for feat in water_areas(areas, systems):
                o.write(json.dumps(feat, separators=(',', ':')) + '\n')
                counts['water'] = counts.get('water', 0) + 1
    counts['ej'] = n_ej
    counts['ej_no_shape'] = len(ej) - n_ej
    N.log('Tile inputs:', counts)
    json.dump(counts, open(os.path.join(work, 'counts.json'), 'w'))
    return counts


def stamp(nat, work=None):
    meta_p = os.path.join(nat, 'meta.json')
    meta = json.load(open(meta_p, encoding='utf-8'))
    tiles = {}
    for k in ('points', 'ej', 'water'):
        p = os.path.join(nat, k + '.pmtiles')
        if os.path.exists(p) and os.path.getsize(p) > 1000:
            tiles[k] = {'file': k + '.pmtiles', 'bytes': os.path.getsize(p)}
    if work and os.path.exists(os.path.join(work, 'counts.json')):
        tiles['features'] = json.load(open(os.path.join(work, 'counts.json')))
    if work and os.path.exists(os.path.join(work, 'ej-source.json')) and 'ej' in tiles:
        tiles['ej']['shapes'] = json.load(open(os.path.join(work, 'ej-source.json')))
    meta['tiles'] = tiles
    with open(meta_p, 'w', encoding='utf-8') as f:
        json.dump(meta, f, separators=(',', ':'), ensure_ascii=False)
    N.log('Tiles stamped:', {k: v.get('bytes') for k, v in tiles.items() if isinstance(v, dict) and 'bytes' in v})


if __name__ == '__main__':
    a = sys.argv
    if a[1] == 'prep':
        prep(a[2], a[3], a[a.index('--cache') + 1] if '--cache' in a else a[3])
    elif a[1] == 'stamp':
        stamp(a[2], a[3] if len(a) > 3 else None)
