"""FDA recalls of food, drugs and medical devices, last 10 years, and some of the FDA's warning letters (no key needed).

    python collector/recalls.py <nat> --cache <cache> [--drop-raw]

Runs after health.py and before families.py. Writes
  <nat>/fd/<FIPS>.json            one row per recall by a company in the county
  <nat>/c/<FIPS>.json             adds counts
  <cache>/recall_rows.json.gz     the same rows, plus one per warning letter, for the company pages

Sources: openFDA's enforcement reports (one row per product; the products of one recall share an event number, so it counts once), and the
export of the FDA's warning letters page (1,000 of them, far from all). A letter gives no address, so it can never be joined to a company's other
records: it only goes on a page that is the company's name alone.
The county comes from the firm's ZIP code: where its office is, not where the product went. Addresses and lot numbers are not kept.
"""
import json, os, re, sys, urllib.request, zipfile
import xml.etree.ElementTree as ET
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_national as C  # noqa: E402
import epa_owners  # noqa: E402
import national as N  # noqa: E402
import osha as O  # noqa: E402

FIRST = f'{int(N.TODAY[:4]) - 10}-01-01'
INDEX = 'https://api.fda.gov/download.json'
KIND = {'food': 'F', 'drug': 'D', 'device': 'V'}
LETTERS = 'https://www.fda.gov/inspections-compliance-enforcement-and-criminal-investigations/compliance-actions-and-activities/warning-letters'
COLS = ['id', 'date', 'kind', 'name', 'city', 'cls', 'open', 'items', 'what', 'why']
ALL_COLS = COLS + ['state', 'fips', 'viol', 'recalls', 'serious', 'letters']
COUNTS = ('recall_total', 'recall_serious', 'recall_food', 'recall_drug', 'recall_device', 'recall_open', 'recall_private')


def day(v):
    m = re.fullmatch(r'(\d{4})(\d\d)(\d\d)', (v or '').strip()) or re.fullmatch(r'(?P<m>\d\d)/(?P<d>\d\d)/(?P<y>\d{4})', (v or '').strip())
    if not m:
        return ''
    g = m.groupdict()
    return f"{g['y']}-{g['m']}-{g['d']}" if g else '-'.join(m.groups())


def short(s, most):
    """The start of a product or a reason, without a phone number or an email address."""
    s = re.sub(r'\s+', ' ', (s or '').replace('\ufffd', '')).strip()
    s = C.EMAIL.sub('', C.PHONE.sub('', re.sub(r'\+?1?[-. (]*\d{3}[-. )]+\d{3}[-. ]+\d{4}', '', s)))
    if len(s) > most:
        s = s[:most].rsplit(' ', 1)[0].rstrip(' ,;:-') + ' …'
    return s or None


def build(files, letters, zips, cty):
    """files: {'food': [product, ...], ...}; letters: [{'date', 'name', 'why'}]. -> (rows by county, company rows, counts, stats)"""
    st, listed, out, counts, memo, ev = defaultdict(int), defaultdict(list), [], {}, {}, {}
    nm = lambda v: memo[v] if v in memo else memo.setdefault(v, epa_owners.company_name(N.clean(v or '')))  # noqa: E731
    for k, kind in KIND.items():
        for r in files[k]:
            d = day(r['recall_initiation_date'])
            if not FIRST <= d <= N.TODAY:
                continue
            c = {'Class I': 1, 'Class II': 2, 'Class III': 3}.get(r['classification'])
            e = ev.setdefault((kind, r['event_id'] or r['recall_number']), {'date': d, 'cls': c, 'open': 0, 'n': set(), 'r': r})
            e['n'].add(r['recall_number'])
            e['open'] |= r['status'] in ('Ongoing', 'Pending')
            if (c or 9, r['recall_number']) < (e['cls'] or 9, e['r']['recall_number']):       # the most serious product stands for the recall
                e['cls'], e['r'] = c, r
    zero = dict.fromkeys(ALL_COLS, 0)
    for (kind, i), e in sorted(ev.items()):
        r = e['r']
        here = r['country'] in ('United States', 'Puerto Rico')
        f = zips.get((r['postal_code'] or '').strip()[:5]) if here else None
        state = (r['state'] or '').strip()[:2] if here else ''
        f = f if f and cty[f]['state'] == state else None
        city = re.sub(r'\s+', ' ', r['city'] or '').strip()
        x = dict(zero, id=f'{kind}{i}', date=e['date'], kind=kind, name=nm(r['recalling_firm']), city=city if O.CITY.fullmatch(city) else None, cls=e['cls'], open=int(e['open']), items=len(e['n']), what=short(r['product_description'], 130),
                 why=short(r['reason_for_recall'], 170), state=state, fips=f, viol=int(e['cls'] == 1), recalls=1, serious=int(e['cls'] == 1))
        st['recalls'] += 1
        st['serious'] += x['serious']
        st['abroad'] += not here
        st['withheld'] += not x['name']
        if x['name'] and here:
            out.append([x[k] for k in ALL_COLS])
        if not f:
            st['no_county'] += here
            continue
        c = counts.setdefault(f, dict.fromkeys(COUNTS, 0))
        for k, v in (('total', 1), ('serious', x['serious']), ('food', kind == 'F'), ('drug', kind == 'D'), ('device', kind == 'V'), ('open', x['open']), ('private', not x['name'])):
            c['recall_' + k] += int(v)
        listed[f].append([x[k] for k in COLS])
    seen = set()
    for r in letters:
        k = r['date'], r['name'], r['why']
        if not r['date'] or r['date'] > N.TODAY or k in seen:
            continue
        seen.add(k)
        st['letters'] += 1
        if name := nm(r['name']):
            out.append([dict(zero, id=f'W{len(seen)}', date=r['date'], kind='W', name=name, city=None, cls=None, what=None, why=short(r['why'], 170), state='', fips=None, viol=1, letters=1)[k] for k in ALL_COLS])
            st['letters_named'] += 1
            st['letters_first'] = min(st['letters_first'] or r['date'], r['date'])
    for v in listed.values():
        v.sort(key=lambda r: (r[1], r[0]), reverse=True)
    st.update(listed=sum(map(len, listed.values())), company_rows=len(out), counties=len(counts))
    return dict(listed), out, counts, dict(st)


def sheet(path):
    """The rows of a plain one-sheet .xlsx as dicts."""
    ns = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
    with zipfile.ZipFile(path) as z:
        text = [''.join(t.text or '' for t in s.iter(ns + 't')) for s in ET.fromstring(z.read('xl/sharedStrings.xml'))] if 'xl/sharedStrings.xml' in z.namelist() else []
        head = None
        for r in ET.fromstring(z.read('xl/worksheets/sheet1.xml')).iter(ns + 'row'):
            v = {}
            for c in r.iter(ns + 'c'):
                x = c.find(ns + 'v')
                v[re.sub(r'\d', '', c.get('r'))] = ''.join(t.text or '' for t in c.iter(ns + 't')) if c.get('t') == 'inlineStr' else '' if x is None else text[int(x.text)] if c.get('t') == 's' else x.text
            if head is None:
                head = v
            else:
                yield {head[k]: v.get(k, '') for k in head}


def fresh(cache, age):
    with urllib.request.urlopen(urllib.request.Request(INDEX, headers={'User-Agent': N.UA}), timeout=60) as r:
        ix = json.load(r)['results']
    paths, src, files = [], {}, {}
    for k in KIND:
        e = ix[k]['enforcement']
        files[k] = []
        for p in e['partitions']:
            path, m = N.download('fda_' + k, p['file'], cache, age)
            paths.append(path)
            src['fda_' + k] = dict(m, api=p['file'], url=N.SOURCES['fda_' + k][1], source_modified=e['export_date'])
            with zipfile.ZipFile(path) as z, z.open(z.namelist()[0]) as fh:
                files[k] += [{f: r.get(f) or '' for f in ('event_id', 'recall_number', 'recall_initiation_date', 'classification', 'status', 'country', 'state', 'city', 'postal_code', 'recalling_firm', 'product_description', 'reason_for_recall')}
                             for r in json.load(fh)['results']]
        if len(files[k]) < 0.9 * e['total_records']:
            raise RuntimeError(f'FDA {k} recalls: {len(files[k])} of {e["total_records"]}')
    letters = []
    try:                                                 # a page's export, not a data file: the recalls don't wait for it
        p = os.path.join(cache, 'fda_letters.xlsx')
        path, m = N.download('fda_letters', LETTERS + '/datatables-data?order&page&_format=xlsx', cache, age)
        os.replace(path, p)
        letters = [{'date': day(r['Letter Issue Date']), 'name': r['Company Name'], 'why': r['Subject']} for r in sheet(p)]
        src['fda_letters'] = dict(m, file='fda_letters.xlsx', api=m['url'], url=LETTERS)
        paths.append(p)
    except Exception as e:  # noqa: BLE001
        N.log(f'FDA warning letters left out: {e!r}')
    zips, cty, _ = O.places(cache)
    listed, out, counts, st = build(files, letters, zips, cty)
    st.update(first=FIRST[:4], as_of=max(r[1] for r in out))
    if st['recalls'] < 15000 or st['serious'] < 1500 or st['no_county'] > st['recalls'] * 0.1:
        raise RuntimeError(f'the FDA files look incomplete: {st}')
    return listed, out, counts, st, src, paths


def main(argv):
    cache = argv[argv.index('--cache') + 1]
    listed, out, counts, st, src, raw = O.fresh_or_last(fresh, cache, 'recall', ALL_COLS, COLS)
    size = O.publish(argv[1], cache, 'recall', 'fd', listed, out, counts, COLS, ALL_COLS, {'recall_total': 0}, src, st,
                     f'Recalls of food, drugs and medical devices started since {FIRST[:4]}, one row per recall however many products it covers, in the county of the firm’s ZIP code. A warning letter gives no address and is shown only on '
                     'pages that are the company’s name alone. Firms are named only when the name is plainly a company.')
    if '--drop-raw' in argv:
        for p in raw:
            os.remove(p)
    N.log('FDA recalls and warning letters:', st, f'{size / 1e6:.1f} MB')


if __name__ == '__main__':
    main(sys.argv)
