"""Recalls of consumer products and of cars, tires and child seats, and the product safety agency's civil penalties, last 10 years (no key needed).

    python collector/goods.py <nat> --cache <cache> [--drop-raw]

Runs after recalls.py and before families.py. Writes
  <nat>/gd/<FIPS>.json           one row per consumer product recall and company with an office in the county
  <nat>/c/<FIPS>.json            adds counts
  <cache>/goods_rows.json.gz     the same rows, plus one per car recall and per penalty, for the company pages

Sources: the Consumer Product Safety Commission's recall feed (made for programs), NHTSA's recall file (one row per vehicle and part; a campaign
counts once) and the commission's settlements in the Federal Register. The recall feed names the company and its town. The other two give no
address, so they can never be joined to a company's other records: they only go on a page that is the company's name alone.
Consumer contacts, photos and serial numbers are never kept.
"""
import io, json, os, re, sys, urllib.parse, zipfile
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import banks  # noqa: E402
import epa_owners  # noqa: E402
import labor  # noqa: E402
import national as N  # noqa: E402
import osha as O  # noqa: E402
from recalls import day, short  # noqa: E402

FIRST = f'{int(N.TODAY[:4]) - 10}-01-01'
CPSC = 'https://www.saferproducts.gov/RestWebServices/Recall?format=json&RecallDateStart=' + FIRST
NHTSA = 'https://static.nhtsa.gov/odi/ffdd/rcl/FLAT_RCL_POST_2010.zip'
COLS = ['id', 'date', 'kind', 'name', 'city', 'role', 'units', 'what', 'why', 'harm', 'deadly', 'stop', 'warn', 'fine', 'url']      # kind: C consumer product, N vehicle or its equipment, P civil penalty. warn: D don't drive, P park outside
ALL_COLS = COLS + ['state', 'fips', 'viol', 'recalls', 'cars', 'asked', 'penalties']
COUNTS = ('goods_total', 'goods_deadly', 'goods_private')
ROLES = {'Manufacturers': 'M', 'Importers': 'I', 'Distributors': 'D', 'Retailers': 'R'}
PLACE = re.compile(r'^(.+?)(?:\s*,\s*|\s)of,?\s+(?:the )?(.+?)[.\s]*$')
AP = dict(zip('ala ariz ark calif colo conn del fla ga ill ind kan kans ky la md mass mich minn miss mo mont neb nebr nev nh nj nm ny nc nd okla ore pa penn ri sc sd tenn tex vt va wash wva wis wisc wyo dc'.split(),
              'AL AZ AR CA CO CT DE FL GA IL IN KS KS KY LA MD MA MI MN MS MO MT NE NE NV NH NJ NM NY NC ND OK OR PA PA RI SC SD TN TX VT VA WA WV WI WI WY DC'.split()))
STATE = {**{k.lower().replace('.', '').replace(' ', ''): v for k, v in banks.STATES.items()}, **AP}
FULL = re.compile(r"^([A-Z0-9][^()]{3,110}?)\s*(?:\([^)]{1,60}\)\s*)?(?:is|are) recalling\b")


def units(v):
    """'About 1.2 million (In addition, 300 in Canada)' -> 1200000"""
    m = re.match(r'\D{0,40}?(\d[\d,]*(?:\.\d+)?)\s*(million|billion)?', re.sub(r'\s+', ' ', v or '').strip(), re.I)
    return int(float(m[1].replace(',', '')) * {'million': 1e6, 'billion': 1e9}.get((m[2] or '').lower(), 1)) if m else None


def parse(s):
    """'Pearhead, Inc., of Brooklyn, New York' -> ('Pearhead, Inc.', 'Brooklyn', 'NY', True); the last one: in the United States, None when it doesn't say."""
    s = re.sub(r'\s+', ' ', s or '').strip()
    m = PLACE.match(s)
    at = m[2] if m else ''
    if not m and (m := re.match(r'^(.+?),? ?\(([^()]+, ?[^()]+)\)\.?$', s) or re.match(r'^(.+?), ([^,]+, [^,]+?)\.?$', s)):      # 'Petzl America, Inc., Salt Lake City, Utah'
        at = m[2] if STATE.get(re.sub(r'[. ]', '', m[2].rsplit(',', 1)[1]).lower()) else ''
    if not at:
        return s, None, '', None
    bits = [x.strip() for x in re.split(r',', re.sub(r',? (?:USA|U\.S\.A?\.?|United States)$', '', at)) if x.strip()]
    st = STATE.get(re.sub(r'[. ]', '', bits[-1]).lower()) if bits else None
    return m[1], (bits[-2] if st and len(bits) > 1 else None), st or '', bool(st)


def maker(filer, summary):
    """The full legal name NHTSA's summary opens with ('Chrysler (FCA US, LLC)' -> 'FCA US, LLC'), when it is the same company as the filer, whose own field is cut off at 40 characters."""
    filer = re.sub(r'\s+', ' ', filer or '').strip()
    words = lambda s: set(re.findall(r'[a-z0-9]{3,}', (s or '').lower()))  # noqa: E731
    firm = lambda s: bool(s and epa_owners.FIRM.search(s))  # noqa: E731
    m = re.fullmatch(r'[^()]+\((.+)\)', filer)
    if m and firm(m[1]):
        return m[1]
    if firm(filer) and len(filer) < 40:
        return filer
    f = FULL.match(re.sub(r'\s+', ' ', summary or '').strip())
    if f and firm(f[1]) and f[1].split()[0].lower().strip(',.') == filer.split()[0].lower().strip(',.') and len(words(filer) & words(f[1])) >= min(2, len(words(filer))):
        return f[1]
    return filer


def cars(fh):
    """One campaign a row, from the file's one row per vehicle and part."""
    out = {}
    for line in fh:
        x = line.rstrip('\r\n').split('\t')
        if len(x) < 29 or not FIRST <= day(x[15]) <= N.TODAY:
            continue
        c = out.setdefault(x[1].strip(), {'date': day(x[15]), 'filer': x[7], 'units': 0, 'makes': {}, 'models': {}, 'years': set(), 'part': x[6], 'type': x[10], 'by': x[13], 'text': x[19], 'risk': x[20], 'drive': False, 'park': False})
        c['units'] = max(c['units'], int(x[11]) if x[11].strip().isdigit() else 0)
        c['makes'][x[2].strip()] = c['models'][x[3].strip()] = 1
        if x[4].strip().isdigit() and x[4].strip() != '9999':
            c['years'].add(int(x[4]))
        c['drive'] |= x[27].strip().lower() == 'yes'
        c['park'] |= x[28].strip().lower() == 'yes'
    return out


def build(cpsc, camp, fines, towns, cty):
    """-> (rows by county, company rows, counts, stats)"""
    st, listed, out, counts, memo = defaultdict(int), defaultdict(dict), [], defaultdict(lambda: dict.fromkeys(COUNTS, 0)), {}
    nm = lambda v: memo[v] if v in memo else memo.setdefault(v, epa_owners.company_name(N.clean(v or '')))  # noqa: E731
    zero = dict.fromkeys(ALL_COLS, 0)
    for r in cpsc:
        d = r['RecallDate'][:10]
        if not FIRST <= d <= N.TODAY:
            continue
        st['recalls'] += 1
        text = ' '.join([r.get('Title') or ''] + [h.get('Name') or '' for h in r.get('Hazards') or []])
        deadly = int(bool(re.search(r'\b(death|fatal)', text, re.I)))
        st['deadly'] += deadly
        harm = ' '.join(i.get('Name') or '' for i in r.get('Injuries') or [])
        who = {}
        for k, role in ROLES.items():
            for v in r.get(k) or []:
                name, city, state, here = parse(v.get('Name'))
                if k == 'Retailers' and here is None:        # where it was sold, not a company
                    continue
                st['abroad'] += here is False
                if here is not False:
                    who.setdefault((name, city, state), set()).add(role)
        seen = set()
        for (name, city, state), roles in who.items():
            f = towns.get((state, labor.town(city))) if state and city else None
            f = f if f in cty else None
            p = (r.get('Products') or [{}])[0]
            x = dict(zero, id='C' + str(r['RecallNumber']), date=d, kind='C', name=nm(name), city=city if city and O.CITY.fullmatch(city) else None, role=''.join(k for k in 'MIDR' if k in roles), units=units(p.get('NumberOfUnits')),
                     what=short(p.get('Name'), 130), why=short(' '.join(h.get('Name') or '' for h in r.get('Hazards') or []), 220), harm=None if re.match(r'\W*(none|no (injur|incident))', harm, re.I) else short(harm, 260), deadly=deadly,
                     url=r.get('URL') if (r.get('URL') or '').startswith('https://www.cpsc.gov/') else None, state=state, fips=f, viol=deadly, recalls=1)
            if x['name'] and (x['name'], state) not in seen:
                seen.add((x['name'], state))
                out.append([x[k] for k in ALL_COLS])
            st['withheld'] += not x['name']
            st['no_county'] += bool(state) and not f
            if f:
                listed[f].setdefault((x['id'], x['name']), [x[k] for k in COLS])
    for f, v in listed.items():
        for i in {k[0] for k in v}:
            rows = [r for k, r in v.items() if k[0] == i]
            counts[f]['goods_total'] += 1
            counts[f]['goods_deadly'] += rows[0][COLS.index('deadly')]
            counts[f]['goods_private'] += not any(r[COLS.index('name')] for r in rows)
    for i, c in sorted(camp.items()):
        st['cars'] += 1
        stop = ('D' if c['drive'] else '') + ('P' if c['park'] else '')
        st['stop'] += bool(stop)
        name = nm(maker(c['filer'], c['text']))
        if not name:
            st['cars_unnamed'] += 1
            continue
        y, mk, md = sorted(c['years']), [m for m in c['makes'] if m], [m for m in c['models'] if m]
        what = f"{', '.join(mk[:3])}{' and others' if len(mk) > 3 else ''}{' ' + ', '.join(md[:3]) if len(mk) == 1 else ''}{' and more' if len(mk) == 1 and len(md) > 3 else ''}{f', {y[0]}' + (f' to {y[-1]}' if y[-1] != y[0] else '') if y else ''}"
        out.append([dict(zero, id='N' + i, date=c['date'], kind='N', name=name, city=None, role=c['type'][:1], units=c['units'] or None, what=short(what, 130), why=short(c['part'].split(':')[0].capitalize() + ': ' + (c['risk'] or c['text']), 220), harm=None,
                         stop=int(bool(stop)), warn=stop or None, fine=0, url='https://www.nhtsa.gov/recalls?nhtsaId=' + urllib.parse.quote(i), state='', fips=None, viol=int(bool(stop)), cars=1, asked=int(c['by'].strip() in ('ODI', 'OVSC')))[k] for k in ALL_COLS])
    for r in fines:
        if not FIRST <= r['date'] <= N.TODAY:
            continue
        st['penalties'] += 1
        st['fines'] += r['fine']
        for v in r['who']:
            if name := nm(v):
                out.append([dict(zero, id='P' + r['id'] + '-' + str(r['who'].index(v)), date=r['date'], kind='P', name=name, city=None, role='', units=None, what=None, why=None, harm=None, fine=r['fine'], url=r['url'], state='', fips=None, viol=1, penalties=1)[k] for k in ALL_COLS])
    lists = {f: sorted(v.values(), key=lambda r: (r[1], r[0]), reverse=True) for f, v in listed.items()}
    st.update(listed=sum(map(len, lists.values())), company_rows=len(out), counties=len(counts))
    return lists, out, {k: dict(v) for k, v in counts.items()}, dict(st)


def parties(s):
    """The companies in a notice's title. Only split where what comes before is plainly a whole company name; a person in the list is never kept."""
    out = ['']
    for bit in re.split(r'(,? and |; |, (?=[A-Z][^,]*\b(?:Inc|LLC|Corp|Ltd|L\.P|LP)\b))', s):
        if re.fullmatch(r',? and |; |, ', bit) and epa_owners.FIRM.search(out[-1]):
            out.append('')
        else:
            out[-1] += bit
    return [x for x in (re.sub(r'\.\.$', '.', re.sub(r',? et al\.?$', '', v.strip(' ,;'))) for v in out) if x]


def penalties(rows):
    """The commission's settlements, from the Federal Register's list."""
    out = []
    for r in rows:
        m = re.search(r'civil penalty.{0,60}?\$([\d,]+(?:\.\d+)?)( million)?', r.get('abstract') or '', re.I)
        if not m:
            continue
        t = re.sub(r'^.*?(?:etc\.?;|Settlement Agreement With)\s*|[,;]? (?:Notice of )?Provisional Acceptance.*$', '', re.sub(r'\s+', ' ', r['title'])).strip()
        out.append({'id': r['document_number'], 'date': r['publication_date'], 'who': parties(t), 'fine': int(float(m[1].replace(',', '')) * (1e6 if m[2] else 1)), 'url': r['html_url']})
    return out


def register(key, cache, age, agency, term, least):
    """A list of notices from the Federal Register's API -> (rows, source note, path)"""
    q = [('per_page', 1000), ('order', 'newest'), *(('fields[]', f) for f in ('title', 'publication_date', 'html_url', 'abstract', 'document_number', 'docket_ids')), ('conditions[type][]', 'NOTICE'), ('conditions[agencies][]', agency),
         ('conditions[term]', term), ('conditions[publication_date][gte]', FIRST)]
    url = 'https://www.federalregister.gov/api/v1/documents.json?' + urllib.parse.urlencode(q)
    path, m = N.download(key, url, cache, age)
    p = os.path.join(cache, key + '.json')
    os.replace(path, p)
    with open(p, encoding='utf-8') as fh:
        d = json.load(fh)
    if d.get('total_pages', 1) > 1 or len(d.get('results') or []) < least:
        raise RuntimeError(f'{key}: {len(d.get("results") or [])} of {d.get("count")} notices')
    return d['results'], dict(m, file=key + '.json', api=url, url=N.SOURCES[key][1]), p


def fresh(cache, age):
    import coal_permits
    path, m = N.download('cpsc', CPSC, cache, age)
    p = os.path.join(cache, 'cpsc_recalls.json')
    os.replace(path, p)
    with open(p, encoding='utf-8') as fh:
        cpsc = json.load(fh)
    src = {'cpsc': dict(m, file='cpsc_recalls.json', api=CPSC, url=N.SOURCES['cpsc'][1])}
    z, m = N.download('nhtsa', NHTSA, cache, age)
    src['nhtsa'] = dict(m, api=NHTSA, url=N.SOURCES['nhtsa'][1])
    with zipfile.ZipFile(z) as f, f.open(f.namelist()[0]) as fh:
        camp = cars(io.TextIOWrapper(fh, 'utf-8', 'replace', newline='\n'))
    fr, src['cpsc_fines'], q = register('cpsc_fines', cache, age, 'consumer-product-safety-commission', '"settlement agreement"', 20)
    zips, cty, _ = O.places(cache)
    yr = int(N.TODAY[:4])
    towns = labor.towns([N.first_available(k, [yr, yr - 1, yr - 2], cache, 60)[0] for k in ('gaz_place', 'gaz_cousub')], coal_permits.county_areas(cache, [yr, yr - 1, yr - 2]), cty)
    listed, out, counts, st = build(cpsc, camp, penalties(fr), towns, cty)
    st.update(first=FIRST[:4], as_of=max(r[1] for r in out))
    if st['recalls'] < 2000 or st['cars'] < 7000 or st['cars_unnamed'] > st['cars'] * 0.35 or st['no_county'] > st['recalls'] * 0.15 or st.get('penalties', 0) < 10:
        raise RuntimeError(f'the recall files look incomplete: {st}')
    return listed, out, counts, st, src, [p, z, q]


def main(argv):
    cache = argv[argv.index('--cache') + 1]
    listed, out, counts, st, src, raw = O.fresh_or_last(fresh, cache, 'goods', ALL_COLS, COLS)
    size = O.publish(argv[1], cache, 'goods', 'gd', listed, out, counts, COLS, ALL_COLS, {'goods_total': 0}, src, st,
                     f'Consumer product recalls since {FIRST[:4]}, in the county of the town the notice gives for each company. Car recalls and civil penalties give no address and are shown only on pages that are the company’s name alone. '
                     'Firms are named only when the name is plainly a company.')
    if '--drop-raw' in argv:
        for p in raw:
            os.remove(p)
    N.log('Product and car recalls:', st, f'{size / 1e6:.1f} MB')


if __name__ == '__main__':
    main(sys.argv)
