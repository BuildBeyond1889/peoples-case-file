"""Banks and lenders: who owns each bank, federal orders and penalties, and consumer complaints (no key needed).

    python collector/banks.py <nat> --cache <cache>

Runs after recalls.py and before families.py. Writes
  <nat>/bk/<FIPS>.json          every bank with its main office in the county, and the bank regulator's orders against banks there
  <nat>/c/<FIPS>.json           adds counts
  <cache>/bank_rows.json.gz     for the company pages: banks (under the bank's name and its parent's), orders, and one row of complaint totals per company

Sources: the Federal Deposit Insurance Corporation (FDIC: active insured banks), the Office of the Comptroller of the Currency (OCC) and the
Federal Reserve (orders against institutions; those against people are skipped unread), and the Consumer Financial Protection Bureau (CFPB:
its enforcement actions, and totals from its complaint database, never a single complaint). The FDIC's own orders are only on a site a script can't read.

The CFPB names a company but gives no place, so complaint totals and CFPB actions share no fact with a company's other records:
they only go on pages that are the company's name alone.
"""
import csv, hashlib, html, io, json, os, re, sys, time, urllib.parse, urllib.request
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_owners  # noqa: E402
import national as N  # noqa: E402
import osha as O  # noqa: E402

YEARS = 3                                                # of complaints
YEAR = int(N.TODAY[:4])
FDIC = 'https://api.fdic.gov/banks/institutions?' + urllib.parse.urlencode({'filters': 'ACTIVE:1', 'fields': 'NAME,CERT,CITY,STALP,STCNTY,ASSET,NAMEHCR,CITYHCR,STALPHCR', 'limit': 10000, 'format': 'csv'})
OCC = 'https://apps.occ.gov/EASearch/api/WebSearch/Actions?instOnly=true'
FED = 'https://www.federalreserve.gov/supervisionreg/files/enforcementactions.csv'
CFPB = 'https://www.consumerfinance.gov/enforcement/actions/'
ASK = 'https://www.consumerfinance.gov/data-research/consumer-complaints/search/api/v1/?'
OTYPE = {'C&D': 'cease-and-desist order', 'FA': 'formal agreement', 'CMP': 'civil penalty', 'PCAD': 'corrective action directive', 'REST': 'restitution', 'SEC': 'securities law order', 'GLBA': 'agreement', 'CD': 'capital directive',
         'Notice': 'notice of charges', 'SASO': 'safety and soundness order'}
BANK = re.compile(r'bank|banc|bnk|credit union|savings|trust co|financial|\bloan|\bnational association|\bN\.?A\.?$|holding', re.I)
KIN = re.compile(r'\b(family|irrevocable|revocable|living|testamentary|voting trust|estate of)\b', re.I)
STATES = {'Alabama': 'AL', 'Alaska': 'AK', 'Arizona': 'AZ', 'Arkansas': 'AR', 'California': 'CA', 'Colorado': 'CO', 'Connecticut': 'CT', 'Delaware': 'DE', 'District of Columbia': 'DC', 'D.C.': 'DC', 'Florida': 'FL', 'Georgia': 'GA', 'Hawaii': 'HI',
          'Idaho': 'ID', 'Illinois': 'IL', 'Indiana': 'IN', 'Iowa': 'IA', 'Kansas': 'KS', 'Kentucky': 'KY', 'Louisiana': 'LA', 'Maine': 'ME', 'Maryland': 'MD', 'Massachusetts': 'MA', 'Michigan': 'MI', 'Minnesota': 'MN', 'Mississippi': 'MS',
          'Missouri': 'MO', 'Montana': 'MT', 'Nebraska': 'NE', 'Nevada': 'NV', 'New Hampshire': 'NH', 'New Jersey': 'NJ', 'New Mexico': 'NM', 'New York': 'NY', 'North Carolina': 'NC', 'North Dakota': 'ND', 'Ohio': 'OH', 'Oklahoma': 'OK',
          'Oregon': 'OR', 'Pennsylvania': 'PA', 'Rhode Island': 'RI', 'South Carolina': 'SC', 'South Dakota': 'SD', 'Tennessee': 'TN', 'Texas': 'TX', 'Utah': 'UT', 'Vermont': 'VT', 'Virginia': 'VA', 'Washington': 'WA', 'West Virginia': 'WV',
          'Wisconsin': 'WI', 'Wyoming': 'WY', 'Puerto Rico': 'PR'}
COLS = ['id', 'date', 'what', 'name', 'city', 'parent', 'assets', 'agency', 'type', 'fine', 'ended', 'about', 'url']      # what: K a bank, A an order. assets in dollars
ALL_COLS = COLS + ['state', 'fips', 'viol', 'role', 'banks', 'orders', 'complaints', 'late', 'paid', 'top']                # role: 'P' = the bank's parent
COUNTS = ('bank_total', 'bank_banks', 'bank_assets', 'bank_orders', 'bank_fines')


def may_show(v):
    """These lists hold banks and their parents only, so a name with a bank word is enough; nothing else that could be a person."""
    return bool(v) and not KIN.search(v) and (epa_owners.company_name(v) == v or bool(BANK.search(v)) and N.clean(v) == v and '@' not in v)


def shown(v):
    v = N.clean(re.sub(r'\s+', ' ', v or '').strip()) or ''
    if len(v) > 90 or KIN.search(v):                     # several companies run together, or a family's trust
        return None
    c = epa_owners.company_name(v)
    return c or (v if may_show(v) else None)


def places_in(s):
    """'Iuka Bancshares, Inc., Salem, Illinois and The Iuka State Bank, Salem, Illinois' -> [('Iuka Bancshares, Inc.', 'Salem', 'IL'), ...]"""
    out = []
    s = re.sub(r'\s+', ' ', s or '').strip()
    s = re.sub(r'(Corporation|Corp\.|Inc\.|Bancorp|Company|Holdings|LLC|Bank)(,?) and (.+?), both of ([^,]+, [^,;]+)', r'\1, \4; \3, \4', s)
    s = re.sub(r', [^,;]+, (?:Switzerland|Germany|France|Italy|Japan|United Kingdom|England|Pakistan|Taiwan|People.s Republic of China|China|South Korea|Korea|Israel|Spain|Canada|Netherlands|United Arab Emirates)\b(?:,?\s*and |[;,] ?)', '; ', s)
    names = '|'.join(sorted(map(re.escape, [*STATES, *set(STATES.values())]), key=len, reverse=True))
    for m in re.finditer(rf'(.+?),\s*(?!(?i:Inc|Incorporated|Corp|Corporation|Co|Company|L\.?L\.?C|L\.?P|Ltd|Limited|N\.?A|National Association|S\.?A|A\.?G|PLC|FSB|SSB)\b\.?\s*,)([A-Z][A-Za-z .\'-]+),\s*({names})(?=\s*(?:[;,.]|and\b|$))[;,.]?\s*(?:and\s+)?', s):
        out.append((re.sub(r'^and\s+', '', m[1].rsplit(';', 1)[-1].strip(' ;,'), flags=re.I), m[2].strip(), STATES.get(m[3], m[3])))
    if not out and s and ';' not in s and not re.search(r' and (?!Trust|Loan|Savings|Company|Co\b)', s):       # one name and no place: it joins nothing
        out.append((s if not re.search(r',(?!\s*(?:Inc|L\.?L\.?C|Ltd|N\.?A|National|S\.?A|Corp|FSB|SSB|LP|PLC|A\.?G)\b)', s) else s.split(',')[0], None, ''))
    return out


def build(fdic, occ, fed, cfpb, talk, cty, at):
    """fdic, occ, fed: rows; cfpb: [{'date', 'name', 'about', 'url'}]; talk: {company: Counter}; at: (state, town) -> FIPS. -> (rows by county, company rows, counts, stats)"""
    import labor
    st, listed, out, counts = defaultdict(int), defaultdict(list), [], {}
    zero = dict(dict.fromkeys(ALL_COLS), viol=0, banks=0, orders=0, complaints=0, late=0, paid=0, fine=0, date='', state='', role='')
    memo = {}
    nm = lambda v: memo[v] if v in memo else memo.setdefault(v, shown(v))  # noqa: E731

    def place(state, city):
        return at.get((state, labor.town(city))) if state and city else None

    def county(f, x):
        c = counts.setdefault(f, dict.fromkeys(COUNTS, 0))
        for k, v in (('total', 1), ('banks', x['what'] == 'K'), ('assets', x['assets'] or 0), ('orders', x['what'] == 'A'), ('fines', x['fine'] or 0)):
            c['bank_' + k] += int(v)
        listed[f].append([x[k] for k in COLS])

    def put(x, **more):
        if x['name']:
            out.append([dict(x, **more)[k] for k in ALL_COLS])
    for r in fdic:
        name, up = nm(r['NAME']), nm(r['NAMEHCR'])
        f = r['STCNTY'].zfill(5)
        f = f if f in cty else place(r['STALP'], r['CITY'])
        x = dict(zero, id=f"K{r['CERT']}", what='K', name=name, city=r['CITY'].title() or None, parent=up, assets=int(float(r['ASSET'] or 0)) * 1000, state=r['STALP'], fips=f, banks=1)
        st['banks'] += 1
        st['bank_no_county'] += not f
        put(x)
        if up and up != name:
            put(dict(x, name=up), role='P', about=name)
        if f:
            county(f, x)
    for i, r in enumerate(sorted(occ, key=lambda r: (r['CompleteDate'] or '', r['DocumentNumber'] or '', r['BankName'] or '', r['CompanyName'] or ''))):
        if r['FirstName'] or r['LastName'] or r['EnforcementInstIAPType'] != 'Institution' or not r['CompleteDate']:
            continue
        name, state = nm(r['CompanyName'] or r['BankName']), (r['StateAbbreviation'] or '').strip()
        f = place(state, r['CityName'])
        x = dict(zero, id=f"O{r['DocumentNumber'] or i}-{r['CharterNumber'] or i}", what='A', date=r['CompleteDate'][:10], name=name, city=r['CityName'] or None, agency='OCC', type=OTYPE.get(r['EnforcementTypeCode'], 'order'), fine=round(r['Amount'] or 0),
                 ended=(r['TerminationDate'] or '')[:10] or None, about='; '.join(sorted({s.strip() for s in (r['SubjectMatterAssociations'] or '').split('|') if s.strip()})[:4]) or None, state=state, fips=f, viol=1, orders=1)
        st['occ'] += 1
        st['fines'] += x['fine']
        put(x)
        if f:
            county(f, x)
    for i, r in enumerate(fed):
        if r['Individual'].strip() or not r['Banking Organization'].strip():
            continue
        fine = [int(v.replace(',', '')) for v in re.findall(r'\$([\d,]+)', r['Action'])]
        st['fed'] += 1
        for j, (name, city, state) in enumerate(places_in(r['Banking Organization'])):
            f = place(state, city)
            x = dict(zero, id=f"F{r['Effective Date']}-{i}-{j}", what='A', date=r['Effective Date'], name=nm(name), city=city, agency='Federal Reserve', type=re.sub(r'\s*\$[\d,.]+( million)?', '', r['Action']).strip().lower()[:80], fine=sum(fine) if not j else 0,
                     ended=r['Termination Date'] or None, url=r['URL'] if r['URL'].startswith('https://www.federalreserve.gov/') else None, state=state, fips=f, viol=1, orders=1)
            put(x)
            if f:
                county(f, x)
    for i, r in enumerate(cfpb):
        name = nm(r['name'])
        x = dict(zero, id='C' + r['url'].rstrip('/').rsplit('/', 1)[-1], what='A', date=r['date'], name=name, agency='CFPB', type='enforcement action', about=r['about'] or None, url=r['url'], viol=1, orders=1)
        st['cfpb'] += 1
        put(x)
    for co, t in sorted(talk.items()):
        name = epa_owners.company_name(co) or nm(co)
        if t['total'] and name:
            st['talked'] += 1
            put(dict(zero, id=f'T{co}', what='T', name=name, complaints=t['total'], late=t['late'], paid=t['paid'], top=[[k[2:], v] for k, v in t.most_common() if k.startswith('p:')][:3]))
        st['complaints'] += t['total']
    for v in listed.values():
        v.sort(key=lambda r: (r[2] != 'K', -(r[6] or 0), r[1] and [-int(y) for y in r[1].split('-')] or []))
    st.update(listed=sum(map(len, listed.values())), company_rows=len(out), counties=len(counts), withheld=sum(1 for k, v in memo.items() if k and not v))
    return dict(listed), out, counts, dict(st)


def get(url, wait=60):
    for n in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': N.UA}), timeout=wait) as r:
                return r.read()
        except Exception as e:
            if n == 3 or getattr(e, 'code', None) in (401, 403, 404):
                raise
            time.sleep(10 * (n + 1))


def actions():
    """The CFPB's list of enforcement actions: date, company, first sentence, address."""
    out, page = {}, 1
    while page < 80:
        t = get(f'{CFPB}?page={page}').decode('utf-8')
        got = re.findall(r'<article class="o-post-preview".*?</article>', t, re.S)
        for a in got:
            d, u = re.search(r'<time datetime="(\d{4}-\d\d-\d\d)', a), re.search(r'<a href="(/enforcement/actions/[^"]+/)"[^>]*>(.*?)</a>', a, re.S)
            s = re.search(r'preview__description">(.*?)</div>', a, re.S)
            if d and u:
                s = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', s[1]))).strip() if s else ''
                out[u[1]] = {'date': d[1], 'name': re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', u[2]))).strip(), 'about': '', 'url': 'https://www.consumerfinance.gov' + u[1]}
        if f'?page={page + 1}' not in t:
            break
        page += 1
        time.sleep(1)
    return sorted(out.values(), key=lambda r: (r['date'], r['url']))


def complaints(first):
    """{company: Counter}: totals the CFPB's own search adds up: all, by product ('p:...'), answered late, closed with money back."""
    def ask(**q):
        d = json.loads(get(ASK + urllib.parse.urlencode({'size': 0, 'date_received_min': first, **q}), 120))
        return d['aggregations'], d['hits']['total']['value']
    a, n = ask()
    out = defaultdict(Counter)

    def add(a, k):
        for b in a['company']['company']['buckets']:
            out[b['key']][k] += b['doc_count']
    add(a, 'total')
    for b in a['product']['product']['buckets']:
        add(ask(product=b['key'])[0], 'p:' + b['key'])
        time.sleep(1)
    add(ask(timely='No')[0], 'late')
    add(ask(company_response='Closed with monetary relief')[0], 'paid')
    return dict(out), n


def fresh(cache, age):
    import coal_permits
    import labor
    keep, src, raw = {}, {}, {}
    first = f'{YEAR - YEARS}{N.TODAY[4:]}'

    def note(k, b, url):
        src[k] = {'title': N.SOURCES[k][0], 'url': N.SOURCES[k][1], 'api': url, 'file': k, 'bytes': len(b), 'sha256': hashlib.sha256(b).hexdigest(), 'pulled': N.TODAY, 'raw_published': False}
    for k, u in (('fdic', FDIC), ('occ', OCC), ('fed', FED)):
        raw[k] = get(u, 180)
        note(k, raw[k], u)
    keep['cfpb'], (talk, n) = actions(), complaints(first)
    note('cfpb_act', json.dumps(keep['cfpb']).encode(), CFPB)
    note('cfpb_talk', json.dumps(talk, sort_keys=True).encode(), ASK)
    _, cty, _ = O.places(cache)
    paths = [N.first_available(k, [YEAR, YEAR - 1, YEAR - 2], cache, 60)[0] for k in ('gaz_place', 'gaz_cousub')]
    at = labor.towns(paths, coal_permits.county_areas(cache, [YEAR, YEAR - 1, YEAR - 2]), cty)
    rows = lambda b: list(csv.DictReader(io.StringIO(b.decode('utf-8-sig', 'replace'))))  # noqa: E731
    listed, out, counts, st = build(rows(raw['fdic']), json.loads(raw['occ']), rows(raw['fed']), keep['cfpb'], talk, cty, at)
    st.update(since=first, as_of=N.TODAY, complaints=n)
    if st['banks'] < 3500 or st['occ'] < 2300 or st['fed'] < 1300 or st['cfpb'] < 250 or st['talked'] < 2500 or st['bank_no_county'] > 60:
        raise RuntimeError(f'the bank files look incomplete: {st}')
    return listed, out, counts, st, src, []


def main(argv):
    cache = argv[argv.index('--cache') + 1]
    listed, out, counts, st, src, _ = O.fresh_or_last(fresh, cache, 'bank', ALL_COLS, COLS)
    size = O.publish(argv[1], cache, 'bank', 'bk', listed, out, counts, COLS, ALL_COLS, {'bank_total': 0}, src, st,
                     'Active FDIC-insured banks in the county of their main office, and orders against banks and their parents by the OCC (all on its site) and the Federal Reserve. Orders against people are left out. Consumer complaints are '
                     f'totals from the CFPB since {st["since"]}: what people reported, not findings.')
    N.log('Banks and lenders:', st, f'{size / 1e6:.2f} MB')


if __name__ == '__main__':
    main(sys.argv)
