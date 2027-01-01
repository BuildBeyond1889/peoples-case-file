"""OSHA workplace inspections, violations, penalties and deaths (Department of Labor open data; whole files, no key needed).

    python collector/osha.py <nat> --cache <cache> [--drop-raw]

Runs after national.py and before families.py. Writes
  <nat>/os/<FIPS>.json          the county's inspections of the last YEARS years that found violations or followed a death or catastrophe
  <nat>/c/<FIPS>.json           adds counts (every inspection, clean ones too)
  <cache>/osha_rows.json.gz     every inspection whose employer can be named, for the company pages (families.osha_link)

What a row is: one inspection number. Violations OSHA deleted are left out. Amounts are the current ones, which can change while a case is
contested. State programs (29 or so states and territories run their own) send in their inspections; 'by' says who did it.
Deaths: people the accident file records as killed, tied to that inspection. OSHA adds them only when it has finished with an accident, so the
last year or two are far from complete. A death on record is not a finding that the employer caused it.

People: an employer is named only if the name is plainly a company or government body (epa_owners.company_name): many small contractors work
under their own name. Street addresses, ZIP codes and mailing addresses are never kept (a worksite can be a home), nor anything about an injured
person: they are only counted. The accident descriptions are not read.
Place: OSHA gives no county. A ZIP code is put in the county its Census centre lies in (about 96% right, tested on EPA sites), and only if that
county is in the state OSHA gives. The rest have no county and appear on company pages only.
"""
import csv, datetime as dt, gzip, io, json, os, re, sys, zipfile
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import national as N  # noqa: E402
import epa_owners  # noqa: E402
import privacy  # noqa: E402

YEARS = 10
KEEP_DAYS = 45      # how old the last good build may be when the files can't be read
COLS = ['insp', 'name', 'city', 'date', 'type', 'by', 'naics', 'viol', 'serious', 'willful', 'repeat', 'open', 'contested', 'penalty', 'initial', 'closed', 'deaths']
ALL_COLS = COLS + ['fips', 'state']
FILES = ('osha_insp', 'osha_viol', 'osha_inj')
FILE_NO = re.compile(r'^(?=(?:[A-Z]*\d){4})[A-Z0-9]{5,20} - (?=\S)')      # ten state programs write their own file number before the name
CITY = re.compile(r"[A-Za-z][A-Za-z .'\-]{1,39}")


def rows(path):
    """Every row of every part of one download, as (column index, row)."""
    z = zipfile.ZipFile(path)
    for m in sorted(n for n in z.namelist() if n.lower().endswith('.csv')):
        with z.open(m) as raw:
            rd = csv.reader(io.TextIOWrapper(raw, encoding='utf-8-sig', errors='replace', newline=''))
            h = {c.strip().lower(): i for i, c in enumerate(next(rd))}
            for r in rd:
                if len(r) == len(h):
                    yield h, r


def day(v, today):
    """'2024-05-01 00:00:00+00:00' -> '2024-05-01'. OSHA writes 'NaT' or 'nan' for no date; a future date is a typing error."""
    v = (v or '')[:10]
    return v if re.fullmatch(r'\d{4}-\d{2}-\d{2}', v) and '1970' < v <= today else None


def amount(v):
    try:
        return round(float(v or 0)) if float(v or 0) == float(v or 0) else 0
    except ValueError:
        return 0


def zip_counties(gaz, areas, cty):
    """{ZIP: county FIPS} by where the ZIP area's own centre lies."""
    z = zipfile.ZipFile(gaz)
    text = z.read(next(n for n in z.namelist() if n.lower().endswith('.txt'))).decode('utf-8-sig')
    out = {}
    for r in csv.DictReader(io.StringIO(text), delimiter='|' if '|' in text.split('\n', 1)[0] else '\t'):
        r = {k.strip(): (v or '').strip() for k, v in r.items() if k}
        hit = sorted(f for f in areas.containing(float(r['INTPTLONG']), float(r['INTPTLAT'])) if f in cty)
        if hit:
            out[r['GEOID']] = hit[0]
    return out


def build(paths, zips, cty, today=None):
    """-> (listed rows by county, every row with a named employer, counts by county, stats)"""
    today = today or N.TODAY
    cut = f'{int(today[:4]) - YEARS}{today[4:]}'
    got, st, names = {}, defaultdict(int), {}
    for h, r in rows(paths['osha_insp']):
        d = day(r[h['open_date']], today)
        if not d or d < cut:
            continue
        if r[h['insp_scope']].strip() == 'D':             # nobody inspected: out of business, not found, exempt ...
            st['no_inspection_made'] += 1
            continue
        raw = FILE_NO.sub('', N.clean(r[h['estab_name']]) or '')
        if raw not in names:
            names[raw] = epa_owners.company_name(raw)
        state, city = r[h['site_state']].strip().upper(), re.sub(r'\s+', ' ', r[h['site_city']]).strip()
        f = zips.get(r[h['site_zip']].strip()[:5])
        if f and cty[f]['state'] != state:
            f = None
        naics = r[h['naics_code']].strip()
        got[r[h['activity_nr']].strip()] = {
            'insp': int(r[h['activity_nr']]), 'name': names[raw], 'city': city if CITY.fullmatch(city) else None, 'date': d, 'type': r[h['insp_type']].strip() or None,
            'by': 'S' if r[h['reporting_id']].strip().zfill(7)[2] == '5' else 'F', 'naics': naics if re.fullmatch(r'[1-9]\d{5}', naics) else None,
            'viol': 0, 'serious': 0, 'willful': 0, 'repeat': 0, 'open': 0, 'contested': 0, 'penalty': 0, 'initial': 0,
            'closed': day(r[h['close_case_date']], today), 'deaths': 0, 'fips': f, 'state': state}
    for h, r in rows(paths['osha_viol']):
        x = got.get(r[h['activity_nr']].strip())
        if x is None:
            continue
        if r[h['delete_flag']].strip():
            st['violations_deleted'] += 1
            continue
        x['viol'] += 1
        k = {'S': 'serious', 'W': 'willful', 'R': 'repeat'}.get(r[h['viol_type']].strip())
        if k:
            x[k] += 1
        x['penalty'] += amount(r[h['current_penalty']])
        x['initial'] += amount(r[h['initial_penalty']])
        if not day(r[h['final_order_date']], '9999'):
            x['open'] += 1
            x['contested'] += 1 if day(r[h['contest_date']], '9999') else 0
    seen = set()
    for h, r in rows(paths['osha_inj']):
        x = got.get(re.sub(r'\.0$', '', r[h['rel_insp_nr']].strip()))
        who = (r[h['summary_nr']], r[h['injury_line_nr']], r[h['rel_insp_nr']])
        if x is not None and r[h['degree_of_inj']].strip() in ('1', '1.0') and who not in seen:
            seen.add(who)
            x['deaths'] += 1
    listed, named, counts = defaultdict(list), [], {}
    for x in sorted(got.values(), key=lambda x: (x['date'], x['insp']), reverse=True):
        st['inspections'] += 1
        st['violations'] += x['viol']
        st['cited'] += 1 if x['viol'] else 0
        st['deaths'] += x['deaths']
        st['name_withheld'] += 0 if x['name'] else 1
        st['by_state_program'] += x['by'] == 'S'
        f = x['fips']
        if x['name']:
            named.append([x[c] for c in ALL_COLS])
        if not f:
            st['no_county'] += 1
            continue
        c = counts.setdefault(f, dict.fromkeys(('osha_inspections', 'osha_cited', 'osha_violations', 'osha_serious', 'osha_willful', 'osha_repeat', 'osha_penalty', 'osha_fatal', 'osha_deaths'), 0))
        c['osha_inspections'] += 1
        c['osha_cited'] += 1 if x['viol'] else 0
        for k, v in (('violations', 'viol'), ('serious', 'serious'), ('willful', 'willful'), ('repeat', 'repeat'), ('penalty', 'penalty'), ('deaths', 'deaths')):
            c['osha_' + k] += x[v]
        fatal = x['type'] == 'M' or x['deaths'] > 0
        c['osha_fatal'] += fatal
        if x['viol'] or fatal:
            listed[f].append([x[c2] for c2 in COLS])
    st['listed'], st['since'] = sum(map(len, listed.values())), cut
    return dict(listed), named, counts, dict(st)


def places(cache):
    """-> ({ZIP: county FIPS}, counties, the ZIP file's source note)"""
    import coal_permits
    yr = int(N.TODAY[:4])
    p, src = N.first_available('gaz_zcta', [yr, yr - 1, yr - 2], cache, 60)
    p_gaz, _ = N.first_available('gaz', [yr, yr - 1, yr - 2], cache, 60)
    cty, _, _ = N.counties(p_gaz)
    return zip_counties(p, coal_permits.county_areas(cache, [yr, yr - 1, yr - 2]), cty), cty, src


def fresh(cache, age):
    """Download and build. -> (listed, named, counts, stats, sources, raw file paths)"""
    paths, src = {}, {}
    for k in FILES:
        paths[k], src[k] = N.download(k, N.SOURCES[k][1], cache, age)
    raw = list(paths.values())
    zips, cty, src['gaz_zcta'] = places(cache)
    listed, named, counts, st = build(paths, zips, cty)
    if st.get('inspections', 0) < 300000 or not st.get('violations') or not st.get('deaths'):
        raise RuntimeError(f'OSHA files look incomplete: {st}')
    return listed, named, counts, st, src, raw


def last_good(path, why, all_cols=None, cols=None):
    """The last good build, if it isn't too old; every name goes through today's rule again."""
    import time
    if not os.path.exists(path) or time.time() - os.path.getmtime(path) > KEEP_DAYS * 86400:
        raise why
    all_cols = all_cols or ALL_COLS
    N.log(os.path.basename(path), 'using the build from', dt.date.fromtimestamp(os.path.getmtime(path)).isoformat(), 'because the files could not be read:', repr(why))
    with gzip.open(path, 'rt', encoding='utf-8') as fh:
        d = json.load(fh)
    if d['cols'] != all_cols:
        raise why
    memo, i = {}, all_cols.index('name')

    def rule(x):
        if x and x not in memo:
            memo[x] = x if x in N.UTILITIES else epa_owners.company_name(x)
        return memo.get(x)
    for c, v in [(all_cols, d['named'])] + [(cols or all_cols, x) for x in d['listed'].values()]:
        at, own = [c.index(k) for k in ('name', 'trade') if k in c], c.index('owners') if 'owners' in c else None
        for r in v:
            for j in at:
                r[j] = rule(r[j])
            if own is not None:
                r[own] = [o for o in r[own] if rule(o[0]) == o[0]]
    return d['listed'], [r for r in d['named'] if r[i]], d['counts'], d['stats'], d['sources'], []


def fresh_or_last(fresh_, cache, sect, all_cols, cols=None):
    """A new build, kept for a day the files can't be read; or the last good one."""
    keep = os.path.join(cache, sect + '_build.json.gz')
    try:
        listed, named, counts, st, src, raw = fresh_(cache, float(os.environ.get('NAT_MAX_AGE_DAYS', 6)))
        with gzip.open(keep + '.part', 'wt', encoding='utf-8', compresslevel=4) as fh:
            json.dump({'cols': all_cols, 'listed': listed, 'named': named, 'counts': counts, 'stats': st, 'sources': src}, fh, separators=(',', ':'), ensure_ascii=False)
        os.replace(keep + '.part', keep)
        return listed, named, counts, st, src, raw
    except Exception as e:
        return last_good(keep, e, all_cols, cols)


def publish(nat, cache, sect, sub, listed, named, counts, cols, all_cols, none, src, st, rule):
    """Write the county lists (<nat>/<sub>/), the county counts, the rows for the company pages and the notes in meta.json. -> bytes written"""
    with open(os.path.join(nat, 'counties.json'), encoding='utf-8') as fh:
        cty = [r[0] for r in json.load(fh)['rows']]
    os.makedirs(os.path.join(nat, sub), exist_ok=True)      # a section that only shows on company pages has no county files, but the later steps read every folder
    items, sup = privacy.load_suppressions(), {}
    size = 0
    for f in cty:
        p = os.path.join(nat, 'c', f + '.json')
        with open(p, encoding='utf-8') as fh:
            d = json.load(fh)
        v = {sect: [dict(zip(cols, r)) for r in listed.get(f, [])]}
        for sid, c in privacy.apply_suppressions(v, 'county.json', items).items() if items else ():
            sup[sid] = sup.get(sid, 0) + c
        if v[sect]:
            size += N.write(os.path.join(nat, sub, f + '.json'), {'fips': f, sect: [[x.get(c) for c in cols] for x in v[sect]]})
        d['counts'] = dict({k: x for k, x in d['counts'].items() if not k.startswith(sect + '_')}, **counts.get(f, none))
        N.write(p, d)
    with gzip.open(os.path.join(cache, sect + '_rows.json.gz'), 'wt', encoding='utf-8', compresslevel=4) as fh:
        json.dump({'cols': all_cols, 'rows': named}, fh, separators=(',', ':'), ensure_ascii=False)
    with open(os.path.join(nat, 'meta.json'), encoding='utf-8') as fh:
        meta = json.load(fh)
    meta['cols'][sect] = cols
    meta['sources'].update(src)
    meta['stats'][sect] = st
    meta['bytes'][sect] = size
    for k, c in sup.items():
        meta['suppressions_applied'][k] = meta['suppressions_applied'].get(k, 0) + c
    meta['rules'][sect] = rule
    N.write(os.path.join(nat, 'meta.json'), meta)
    return size


def main(argv):
    nat, cache = argv[1], argv[argv.index('--cache') + 1]
    listed, named, counts, st, src, raw = fresh_or_last(fresh, cache, 'osha', ALL_COLS)
    size = publish(nat, cache, 'osha', 'os', listed, named, counts, COLS, ALL_COLS, {'osha_inspections': 0}, src, st,
                   f'Workplace inspections opened in the last {YEARS} years, by federal OSHA or a state program, one row per inspection number. Listed if violations were cited or it followed a '
                   'death or catastrophe; the others are counted. Violations OSHA deleted are left out. Penalties are the current amounts. Employers are named only when the name is plainly a '
                   'company or a government body. County estimated from the ZIP code. Deaths come from the accident file, which is far from complete for the last year or two.')
    if '--drop-raw' in argv:                             # 3.7 GB the rest of the run doesn't need
        for p in raw:
            os.remove(p)
    N.log('OSHA:', st, f'{size / 1e6:.1f} MB')


if __name__ == '__main__':
    main(sys.argv)
