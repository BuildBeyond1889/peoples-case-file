#!/usr/bin/env python3
"""Checks the national layer before it is published (docs/NATIONWIDE.md §6). Exit 1 blocks the upload.

    python collector/check_national.py NAT_DIR [PREVIOUS_META.json]

- every county file parses and has the columns meta.json declares
- no person-contact column, and no e-mail address or phone number anywhere in the published files
- no future dates (except water-permit end dates, at most 11 years ahead, and the day a ban on federal work ends); coordinates are numbers in range
- row counts did not drop more than 10% against the previous build (when its meta.json is given)
- active privacy suppressions are applied (a suppressed record or field is not present)
Prints counts and file names only, never record values.
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_companies  # noqa: E402
import osha_companies  # noqa: E402
import pipelines  # noqa: E402
import banks  # noqa: E402
import nonprofits  # noqa: E402
import rail  # noqa: E402
from sections import SUBS  # noqa: E402
import plants  # noqa: E402
import blm_cases
import county_index
import epa_owners
import national  # noqa: E402
import privacy  # noqa: E402

FORBIDDEN_COLS = re.compile(r'(?i)admin|email|e_mail|phone|fax|address|street|directions|contact|zip')
EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
PHONE = re.compile(r'(?<!\d)(?:\(\d{3}\)\s?|\d{3}[-.\s])\d{3}[-.\s]\d{4}(?!\d)')
DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
DROP_LIMIT = 0.10
WATCH = (('epa', 'listed'), ('mines', 'mines'), ('tri', 'facilities'), ('water', 'placed'), ('ej', 'block_groups'), ('osha', 'inspections'), ('wage', 'cases'), ('care', 'homes'), ('nuke', 'sites'), ('plant', 'plants'), ('pipe', 'incidents'), ('rail', 'trains'), ('truck', 'crashes'), ('labor', 'charges'), ('health', 'total'), ('recall', 'recalls'), ('bank', 'banks'), ('bank', 'occ'), ('ban', 'health'), ('nonprofit', 'total'), ('nonprofit', 'big'), ('raise', 'raises'), ('court', 'suits'), ('goods', 'recalls'), ('goods', 'cars'), ('trade', 'orders'), ('state', 'orders'), ('seccase', 'releases'), ('meat', 'plants'))


def strings(v):
    """Every string in a row, nested lists and dicts included (e.g. a site's discharge readings)."""
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from strings(x)
    elif isinstance(v, (list, tuple)):
        for x in v:
            yield from strings(x)


def drop_limit(was, now):
    """How far a count may fall: 10%, plus the years that left a section's fixed window. Each January 1 its oldest year goes all at once."""
    a, b, end = (str(x or '')[:4] for x in (was.get('first'), now.get('first'), now.get('as_of')))
    if not (a.isdigit() and b.isdigit() and end.isdigit()) or not a < b <= end:
        return DROP_LIMIT
    return DROP_LIMIT + min(1, int(b) - int(a)) / (int(end) - int(a) + 1)      # one year at most: more is no new year, and must be looked at


def check(nat, prev_meta=None, today=None):
    probs = []
    import datetime as dt
    today = today or dt.date.today().isoformat()
    try:
        meta = json.load(open(os.path.join(nat, 'meta.json'), encoding='utf-8'))
        idx = json.load(open(os.path.join(nat, 'counties.json'), encoding='utf-8'))
    except Exception as e:
        return [f'meta.json or counties.json unreadable: {e!r}']
    for kind, cols in meta['cols'].items():
        bad = [c for c in cols if FORBIDDEN_COLS.search(c)]
        if bad:
            probs.append(f'{kind}: person-contact column name(s) {bad}')
    if len(idx['rows']) < 3000:
        probs.append(f'only {len(idx["rows"])} counties in counties.json')
    probs += county_index.problems(nat, meta)
    items = privacy.load_suppressions()
    keys = {'fac': 'frs', 'mines': 'id', 'tri': 'tri', 'water': 'pwsid', 'ej': 'geoid', 'coal': 'permit', 'land': 'case', 'own': 'frs', 'cases': 'case'}
    totals = {k: 0 for k in keys}
    names = Names()
    hits = {'email': [], 'phone': [], 'future': [], 'coords': [], 'columns': [], 'permits': [], 'coal_names': [], 'land_names': [], 'epa_names': [], 'osha_place': []}
    files = 0
    for r in idx['rows']:
        p = os.path.join(nat, 'c', r[0] + '.json')
        try:
            d = json.load(open(p, encoding='utf-8'))
        except Exception as e:
            probs.append(f'c/{r[0]}.json unreadable: {e!r}')
            continue
        files += 1
        for kind, key in keys.items():
            cols = meta['cols'].get(kind)
            if cols is None:
                continue
            for row in d.get(kind, []):
                totals[kind] += 1
                if len(row) != len(cols):
                    hits['columns'].append(r[0])
                    break
                o = dict(zip(cols, row))
                for q in o.get('permits') or [] if kind == 'fac' else []:      # end dates may lie ahead, but only so far
                    if len(q) != 4 or q[1] not in ('EFF', 'ADC', 'EXP') or (q[3] or '') > str(int(today[:4]) + 11) + today[4:]:
                        hits['permits'].append(r[0])
                for v in strings([x for c, x in o.items() if c != 'permits'] if kind == 'fac' else [x for c, x in o.items() if c != 'end'] if kind == 'land' else row):
                    if isinstance(v, str):
                        if EMAIL.search(v):
                            hits['email'].append(r[0])
                        elif PHONE.search(v):
                            hits['phone'].append(r[0])
                        elif DATE.match(v) and v > today:
                            hits['future'].append(r[0])
                if kind == 'coal' and (o['withheld'] and o['name'] or any(o[c] and national.is_person(o[c]) for c in ('name', 'operator'))):
                    hits['coal_names'].append(r[0])
                if kind == 'land' and (o['withheld'] and (o['name'] or o['title']) or o['name'] and blm_cases.private(o['name'])):
                    hits['land_names'].append(r[0])
                if kind == 'own' and names.get(o['name'], 0) != o['name'] or kind == 'cases' and any(names.get(x, 0) != x for x in o['parties']):
                    hits['epa_names'].append(r[0])
                lon, lat = o.get('lon'), o.get('lat')
                if lon is not None and not (isinstance(lon, (int, float)) and -180 <= lon <= 180 and -90 <= lat <= 90):
                    hits['coords'].append(r[0])
        for s in items:
            m = s.get('match', {})
            if m.get('file') not in ('county.json', '*'):
                continue
            for kind in keys:
                cols = meta['cols'].get(kind) or []
                if m.get('key') not in cols:
                    continue
                i = cols.index(m['key'])
                for row in d.get(kind, []):
                    if str(row[i]) == str(m.get('value')):
                        o = dict(zip(cols, row))
                        if s['scope'] == 'record' or any(o.get(f) is not None for f in s.get('fields', [])):
                            probs.append(f'suppression {s["id"]} not applied in c/{r[0]}.json')
    try:
        srch = json.load(open(os.path.join(nat, 'search.json'), encoding='utf-8'))
        people = [r for r in srch.get('rows', []) if r[0] in ('controller', 'operator') and national.is_person(r[2])]
        if people:
            probs.append(f'search.json: {len(people)} MSHA name(s) that look like individuals are searchable')
        for row in srch.get('rows', []):
            if isinstance(row[2], str) and (EMAIL.search(row[2]) or PHONE.search(row[2])):
                hits['email' if EMAIL.search(row[2]) else 'phone'].append('search')
    except FileNotFoundError:
        probs.append('search.json missing')
    lp = os.path.join(nat, 'links.json')
    if os.path.exists(lp):            # the link index (collector/links.py): companies only, no contact details
        lk = json.load(open(lp, encoding='utf-8'))
        ids = {x['id'] for x in lk['nodes']}
        if any(x['id'][0] in 'co' and x['id'][1] == '-' and national.is_person(x['name']) for x in lk['nodes']):
            probs.append('links.json: an MSHA name that looks like an individual')
        if any(x['a'] not in ids or x['b'] not in ids for x in lk['edges']):
            probs.append('links.json: a link to a company that is not in it')
        for v in strings(lk):
            if EMAIL.search(v) or PHONE.search(v):
                hits['email' if EMAIL.search(v) else 'phone'].append('search')
                break
    for sect, sub in SUBS.items():       # OSHA inspections and wage cases (collector/osha.py, wage.py), one file per county that has any
        cols = meta['cols'].get(sect)
        if not cols:
            continue
        n_os = 0
        for fn in sorted(os.listdir(os.path.join(nat, sub))):
            at = f'{sub}/{fn}'
            with open(os.path.join(nat, sub, fn), encoding='utf-8') as fh:
                for row in json.load(fh)[sect]:
                    n_os += 1
                    o = dict(zip(cols, row))
                    if len(row) != len(cols):
                        hits['columns'].append(at)
                    if sect == 'plant':               # names EIA files as a utility's, or a big power company's, are allowed too
                        if any(x and not plants.may_show(x, t) for x, t in [(o['name'], o['otype']), *((x[0], x[2]) for x in o['owners'])]):
                            hits['epa_names'].append(at)
                    elif sect == 'pipe':              # gas boards and pipeline names without a legal form
                        if o['name'] and not pipelines.may_show(o['name']) or o['what'] == 'G' and o['city']:
                            hits['epa_names'].append(at)
                    elif sect == 'rail':              # railroads without a legal form; never the road at a private crossing
                        if any(x and not rail.may_show(x) for x in [o['name'], *(x[0] for x in o['owners'])]) or o['type'] == 'V' and (o['road'] or o['cross']):
                            hits['epa_names'].append(at)
                    elif sect == 'nonprofit':         # organizations without a legal form, never a family's
                        if not nonprofits.may_show(o['name']):
                            hits['epa_names'].append(at)
                    elif sect == 'bank':              # banks and their parents without a legal form
                        if any(o[k] and not banks.may_show(o[k]) for k in ('name', 'parent')):
                            hits['epa_names'].append(at)
                    elif sect == 'truck':             # [name, state] of each carrier
                        if any(names.get(x[0], 0) != x[0] for x in o['names']):
                            hits['epa_names'].append(at)
                    elif any(o.get(k) and o[k] not in national.UTILITIES and names.get(o[k], 0) != o[k] for k in ('name', 'trade')) or any(x[0] not in national.UTILITIES and names.get(x[0], 0) != x[0] for x in o.get('owners') or []):
                        hits['epa_names'].append(at)
                    if re.search(r'\d', o.get('city') or ''):
                        hits['osha_place'].append(at)
                    for v in strings(row):
                        if EMAIL.search(v) or PHONE.search(v):
                            hits['email' if EMAIL.search(v) else 'phone'].append(at)
                        elif DATE.match(v) and v > today and not (sect == 'ban' and v == o['until']):       # the day a ban ends
                            hits['future'].append(at)
        if n_os < 0.95 * meta['stats'][sect]['listed']:
            probs.append(f"{sub}/: {n_os} rows, meta.json says {meta['stats'][sect]['listed']}")
    fam = os.path.join(nat, 'fam')
    if os.path.isdir(fam):            # company family pages (collector/families.py)
        for fn in sorted(os.listdir(fam)):
            d = json.load(open(os.path.join(fam, fn), encoding='utf-8'))
            if d.get('kind') in ('controller', 'operator') and national.is_person(d.get('name')):
                probs.append(f'fam/{fn}: page for an MSHA name that looks like an individual')
            for v in strings(d):
                if EMAIL.search(v) or PHONE.search(v):
                    hits['email' if EMAIL.search(v) else 'phone'].append('fam/' + fn)
                    break
    eco, listed = os.path.join(nat, 'eco'), set()
    if os.path.isdir(eco):            # pages for names only EPA's records have (collector/epa_companies.py)
        for fn in sorted(os.listdir(eco)):
            with open(os.path.join(eco, fn), encoding='utf-8') as fh:
                for key, d in json.load(fh).items():
                    listed.add(key)
                    if epa_companies.bundle(key) != int(fn[:-5]):
                        probs.append(f'eco/{fn}: a page in the wrong bundle')
                    if names.get(d['name'], 0) != d['name'] or not epa_companies.legal(d['name'], ()):
                        hits['epa_names'].append('eco/' + fn)
                    for v in strings(d):
                        if EMAIL.search(v) or PHONE.search(v):
                            hits['email' if EMAIL.search(v) else 'phone'].append('eco/' + fn)
                            break
        with open(os.path.join(nat, 'names.json'), encoding='utf-8') as fh:
            if {'e-' + r[0] for r in json.load(fh)['rows']} != listed:
                probs.append('names.json does not match the pages in eco/')
        if listed != {k for k in listed if k.startswith('e-')} or len(listed) != (meta.get('families') or {}).get('epa_names'):
            probs.append('eco/: the number of pages does not match meta.json')
    wp, listed, found = os.path.join(nat, 'wp'), set(), set()
    if os.path.isdir(wp):             # pages for employers only OSHA's records have (collector/osha_companies.py)
        for fn in sorted(os.listdir(wp)):
            with open(os.path.join(wp, fn), encoding='utf-8') as fh:
                w = json.load(fh)
            for key, d in w['pages'].items():
                listed.add(key)
                if epa_companies.bundle(key) != int(fn[:-5]) or not key.startswith('w-'):
                    probs.append(f'wp/{fn}: a page in the wrong bundle')
                if any(names.get(x, 0) != x or not epa_companies.legal(x, ()) for x in [d['name'], *d['also']]):
                    hits['epa_names'].append('wp/' + fn)
                if any(len(r) != len(w['cols'][t]) for t in SUBS if t in d for r in d[t]['rows']) or not any(d.get(t) for t in SUBS):
                    hits['columns'].append('wp/' + fn)
                for v in strings(d):
                    if EMAIL.search(v) or PHONE.search(v):
                        hits['email' if EMAIL.search(v) else 'phone'].append('wp/' + fn)
                        break
        with open(os.path.join(nat, 'ws', 'index.json'), encoding='utf-8') as fh:
            count = json.load(fh)
        for fn in sorted(os.listdir(os.path.join(nat, 'ws'))):
            if fn != 'index.json':
                with open(os.path.join(nat, 'ws', fn), encoding='utf-8') as fh:
                    for s, rows in json.load(fh).items():
                        found |= {'w-' + r[0] for r in rows}
                        if epa_companies.bundle(s) != int(fn[:-5]) or count.pop(s, 0) != len(rows):
                            probs.append(f'ws/{fn}: a search list that does not match the index')
        if found != listed or count:
            probs.append('ws/: the search lists do not match the pages in wp/')
    if len(listed) != (meta.get('families') or {}).get('employer_names', 0):
        probs.append('wp/: the number of pages does not match meta.json')
    for k, v in hits.items():
        if v:
            probs.append(f'{len(v)} {k} problem(s), first in ' + ('search.json' if v[0] == 'search' else v[0] if '/' in v[0] else f'c/{v[0]}.json'))
    if files != len(idx['rows']):
        probs.append(f'{len(idx["rows"]) - files} county file(s) missing')
    if prev_meta:
        for sect, key in WATCH:
            a, b = prev_meta.get('stats', {}).get(sect) or {}, meta.get('stats', {}).get(sect) or {}
            was, now, most = a.get(key), b.get(key), drop_limit(a, b)
            if was and (now or 0) < was * (1 - most):
                probs.append(f'{sect}.{key} dropped from {was} to {now} (more than {most * 100:.0f}%)')
    print(f'National check: {files} county files; rows {totals}')
    return probs


class Names(dict):
    """name -> what epa_owners.company_name keeps of it: a published name must pass its own rule unchanged."""
    def get(self, k, _=None):
        if k not in self:
            self[k] = epa_owners.company_name(k)
        return self[k]


def lost_sources(nat, prev):
    """Sources the previous build had and this one doesn't: a download failed and that part was left out. Shown, not blocking."""
    with open(os.path.join(nat, 'meta.json'), encoding='utf-8') as f:
        return sorted(set((prev or {}).get('sources', {})) - set(json.load(f).get('sources', {})))


def main(argv):
    nat = argv[1]
    prev = None
    if len(argv) > 2 and os.path.exists(argv[2]):
        prev = json.load(open(argv[2], encoding='utf-8'))
    probs = check(nat, prev)
    for s in lost_sources(nat, prev):
        print(('' if os.environ.get('TPC_TEST') else '::warning ') + f'title=National check::{s} was in the previous build and is missing from this one')
    for p in probs:
        print(('' if os.environ.get('TPC_TEST') else '::error ') + f'title=National check::{p}')
    print(f'National check: {len(probs)} problem(s).' if probs else 'National check passed.')
    return 1 if probs else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
