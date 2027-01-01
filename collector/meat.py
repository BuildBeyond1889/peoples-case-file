"""Meat, poultry and egg plants under federal inspection, with their size and Salmonella grades (USDA Food Safety and Inspection Service).

    python collector/meat.py <nat> --cache <cache>

Runs after stateorders.py and before families.py. Writes
  <nat>/mp/<FIPS>.json         one row per plant in the county whose owner can be named
  <nat>/c/<FIPS>.json          adds counts
  <cache>/meat_rows.json.gz    the same rows, for the company pages

USDA's site turns programs away, so its two files (the plant directory and the establishment demographic data) are downloaded by hand, reduced
by `--pack` and kept in data/usda/. The county is USDA's own; where it gives none, the one the plant's coordinates are in. A plant whose name may
be a person's is counted, never named. Addresses, phone numbers, trade names and coordinates are not kept.

    python collector/meat.py --pack <directory csv> <demographic csv> data/usda/plants.json.gz --cache <cache>

Salmonella grade: USDA's category for the 52 weeks it names, per product. 1: at most half the share of positive samples its standard allows.
2: more than that, within the standard. 3: over the standard. NA: USDA gives no grade.
"""
import csv, gzip, hashlib, json, os, re, sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_owners  # noqa: E402
import national as N  # noqa: E402
import osha as O  # noqa: E402
from raises import STATES  # noqa: E402

PACKED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'usda', 'plants.json.gz')
GRADES = {'C': 'young_chicken_carcasses_category', 'P': 'chicken_parts_category', 'G': 'comminuted_chicken_category', 'T': 'young_turkey_carcasses_category', 'U': 'comminuted_turkey_category'}
KEEP = ['id', 'name', 'city', 'state', 'fips', 'since', 'size', 'does', 'kills', 'makes', 'grades']
COLS = ['id', 'date', 'name', 'city', 'size', 'does', 'kills', 'makes', 'grades', 'worst']
# size: L 500 workers or more, S 10 to 499, V fewer than 10 (or under $2.5 million a year). does: letters, see DOES. kills: animals a year, class 1-5. makes: pounds of product a month, class 1-5
ALL_COLS = COLS + ['state', 'fips', 'viol', 'plants', 'slaughter', 'over']
COUNTS = ('meat_total', 'meat_slaughter', 'meat_large', 'meat_over', 'meat_graded', 'meat_private')
DOES = {'M': ('meat_slaughter', 'meat slaughter'), 'P': ('poultry_slaughter', 'poultry slaughter'), 'm': ('meat_processing', 'meat processing'), 'p': ('poultry_processing', 'poultry processing'), 'e': ('egg_processing', 'egg products'), 'f': ('siluriformes_processing', 'catfish processing')}
SIZE = {'Large': 'L', 'Small': 'S', 'Very Small': 'V'}


def pack(directory, more, cty, areas):
    """The two files as the rows this project keeps: {made.., rows: [KEEP]}"""
    with open(more, encoding='utf-8-sig', newline='') as fh:
        det = {r['establishment_id']: r for r in csv.DictReader(fh)}
    out, window = [], set()
    with open(directory, encoding='utf-8-sig', newline='') as fh:
        for r in csv.DictReader(fh):
            d = det.get(r['establishment_id']) or {}
            f = (r['fips_code'] or '').strip().zfill(5)
            if cty.get(f, {}).get('state') != r['state']:
                try:
                    f = next((f for f in areas.containing(float(r['longitude']), float(r['latitude'])) if cty.get(f, {}).get('state') == r['state']), None)
                except ValueError:
                    f = None
            name = epa_owners.company_name(N.clean(re.sub(r'\s+', ' ', r['establishment_name']).strip()))
            city = re.sub(r'\s+', ' ', r['city'] or '').strip()
            vol = lambda k: int(float(d[k])) if d.get(k) else None  # noqa: E731
            g = ''.join(k + d[c] for k, c in GRADES.items() if d.get(c) in ('1', '2', '3'))
            if g:
                window.add((d['category_start_date'][:10], d['category_end_date'][:10]))
            out.append([r['establishment_number'] if name else None, name, city if name and O.CITY.fullmatch(city) else None, r['state'], f, (r['grant_date'] or '')[:10] or None, SIZE.get(r['size']),
                        ''.join(k for k, (c, _) in DOES.items() if d.get(c) == 'Yes'), vol('slaughter_volume_category'), vol('processing_volume_category'), g])
    if len(window) != 1:
        raise RuntimeError(f'{len(window)} Salmonella windows, one expected')
    return out, *window.pop()


def build(rows, cty):
    """-> (rows by county, company rows, counts, stats)"""
    st, listed, out, counts = defaultdict(int), defaultdict(list), [], defaultdict(lambda: dict.fromkeys(COUNTS, 0))
    for r in rows:
        name = r['name'] and epa_owners.company_name(r['name'])
        f = r['fips'] if r['fips'] in cty else None
        worst = max((int(v) for v in re.findall(r'\d', r['grades'])), default=None)
        kills = bool(set(r['does']) & {'M', 'P'})
        x = dict(r, name=name, date=r['since'], worst=worst, fips=f, state=r['state'] if r['state'] in STATES else '', viol=int(worst == 3), plants=1, slaughter=int(kills), over=int(worst == 3))
        for k, v in (('plants', 1), ('slaughter', kills), ('over', worst == 3), ('graded', worst is not None), ('withheld', not name), ('no_county', not f)):
            st[k] += v
        if name:
            out.append([x[k] for k in ALL_COLS])
        if f:
            c = counts[f]
            for k, v in (('total', 1), ('slaughter', kills), ('large', r['size'] == 'L'), ('over', worst == 3), ('graded', worst is not None), ('private', not name)):
                c['meat_' + k] += int(v)
            if name:
                listed[f].append([x[k] for k in COLS])
    i = COLS.index
    for v in listed.values():
        v.sort(key=lambda r: (-(r[i('worst')] == 3), 'LSV'.find(r[i('size')] or 'V'), -(r[i('kills')] or 0), -(r[i('makes')] or 0), r[i('name')]))
    st.update(listed=sum(map(len, listed.values())), company_rows=len(out), counties=len(counts))
    return dict(listed), out, {k: dict(v) for k, v in counts.items()}, dict(st)


def fresh(cache, age):
    with open(PACKED, 'rb') as fh:
        blob = fh.read()
    d = json.loads(gzip.decompress(blob))
    _, cty, _ = O.places(cache)
    listed, out, counts, st = build((dict(zip(d['cols'], r)) for r in d['rows']), cty)
    st.update(as_of=d['made'], graded_from=d['from'], graded_to=d['to'])
    if st['plants'] < 6000 or st['no_county'] > 150:
        raise RuntimeError(f'the plant file looks incomplete: {st}')
    return listed, out, counts, st, {k: {'title': N.SOURCES[k][0], 'url': N.SOURCES[k][1], 'sha256': d['sha256'][k], 'pulled': d['made'], 'raw_published': False} for k in ('fsis_mpi', 'fsis_more')}, []


def main(argv):
    cache = argv[argv.index('--cache') + 1]
    if argv[1] == '--pack':
        import coal_permits
        _, cty, _ = O.places(cache)
        yr = int(N.TODAY[:4])
        rows, a, b = pack(argv[2], argv[3], cty, coal_permits.county_areas(cache, [yr, yr - 1, yr - 2]))
        sha = {k: hashlib.sha256(open(p, 'rb').read()).hexdigest() for k, p in zip(('fsis_mpi', 'fsis_more'), argv[2:4])}
        os.makedirs(os.path.dirname(os.path.abspath(argv[4])), exist_ok=True)
        with open(argv[4], 'wb') as raw, gzip.GzipFile(fileobj=raw, mode='wb', mtime=0, filename='') as fh:
            fh.write(json.dumps({'made': N.TODAY, 'from': a, 'to': b, 'sha256': sha, 'cols': KEEP, 'rows': rows}, separators=(',', ':'), ensure_ascii=False).encode())
        return N.log('Packed', len(rows), 'plants;', sum(not r[1] for r in rows), 'names withheld;', sum(not r[4] for r in rows), 'without a county;', os.path.getsize(argv[4]), 'bytes')
    listed, out, counts, st, src, _ = O.fresh_or_last(fresh, cache, 'meat', ALL_COLS, COLS)
    size = O.publish(argv[1], cache, 'meat', 'mp', listed, out, counts, COLS, ALL_COLS, {'meat_total': 0}, src, st,
                     'Meat, poultry and egg plants under active federal inspection, from USDA’s directory, in the county USDA gives. A plant whose name may be a person’s is counted but not listed.')
    N.log('Meat plants:', st, f'{size / 1e6:.1f} MB')


if __name__ == '__main__':
    main(sys.argv)
