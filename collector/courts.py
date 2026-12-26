"""Federal lawsuits against companies: one row per company, kind of suit and state it was sued in, for county and company pages.

Source: the Federal Judicial Center's Integrated Database, civil cases ended in the last ten fiscal years or still open. Its site asks scripts to
stay out of that folder, so a person downloads "Civil Cases 10 Year File" and packs it:

    python collector/courts.py --pack <folder>/cv17to26.sas7bdat data/courts/suits.json.gz --cache <cache>

What is kept: suits filed in the ten years before the file was made whose first defendant is plainly a company. The person or company that sued is
never read into the pack: a county only has totals, and names a company there only when SMALL or more suits came from that county.
Names in the file stop at 30 characters: a name that long may be cut off, so it is counted, never shown or matched.
The file doesn't say where a company is based. The state of the court is shown, but it is not used as the shared fact of tpc-match-1.0, so
these rows only go on pages that are a name alone.

<nat>/ct/<FIPS>.json          companies sued by people and businesses from the county
<cache>/court_rows.json.gz    every company with PAGE or more suits, for collector/families.py
"""
import gzip, hashlib, json, os, re, sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_owners  # noqa: E402
import national as N  # noqa: E402
import osha as O  # noqa: E402

PACKED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'courts', 'suits.json.gz')
SMALL, PAGE, CUT = 3, 10, 30
# "nature of suit" on the court's cover sheet -> our kind
KIND = {int(c): k for k, v in {
    'P': '195 245 315 345 355 365 367 368 385', 'W': '330 442 445 710 720 730 740 751 790 791', 'C': '371 480 485', 'A': '440 441 443 444 446 448', 'I': '240 310 320 340 350 360 362 380',
    'R': '540 550 555 560', 'E': '893', 'F': '160 370 375 376 410 430 470 850', 'N': '110', 'T': '820 830 835 840 880', 'K': '120 130 140 150 151 153 190 196 210 220 230 290'}.items() for c in v.split()}
DISTRICT = {c: s for s, v in {
    'ME': '00', 'MA': '01', 'NH': '02', 'RI': '03', 'PR': '04', 'CT': '05', 'NY': '06 07 08 09', 'VT': '10', 'DE': '11', 'NJ': '12', 'PA': '13 14 15', 'MD': '16', 'NC': '17 18 19', 'SC': '20', 'VA': '22 23', 'WV': '24 25', 'AL': '26 27 28',
    'FL': '29 3A 3C', 'GA': '3E 3G 3J', 'LA': '3L 3N 36', 'MS': '37 38', 'TX': '39 40 41 42', 'KY': '43 44', 'MI': '45 46', 'OH': '47 48', 'TN': '49 50 51', 'IL': '52 53 54', 'IN': '55 56', 'WI': '57 58', 'AR': '60 61', 'IA': '62 63', 'MN': '64',
    'MO': '65 66', 'NE': '67', 'ND': '68', 'SD': '69', 'AK': '7-', 'AZ': '70', 'CA': '71 72 73 74', 'HI': '75', 'ID': '76', 'MT': '77', 'NV': '78', 'OR': '79', 'WA': '80 81', 'CO': '82', 'KS': '83', 'NM': '84', 'OK': '85 86 87', 'UT': '88', 'WY': '89',
    'DC': '90', 'VI': '91', 'GU': '93', 'MP': '94'}.items() for c in v.split()}
OPEN = -8                             # the outcome code of a case still open; its end date is filled in all the same
MOVED = (0, 10)                       # sent to another federal court, or into a mass case there: the case is counted where it went
SUMS = ('cases', 'open', 'mass', 'group', 'gov', 'won')      # suits; still open; part of a mass (multidistrict) case; filed as a class action; brought by the US government; judgment for the side that sued
READ = ['DISTRICT', 'OFFICE', 'DOCKET', 'FILEDATE', 'JURIS', 'NOS', 'CLASSACT', 'COUNTY', 'MDLDOCK', 'DEF', 'DISP', 'JUDGMENT', 'TAPEYEAR']      # never PLT, who sued
COLS = ['id', 'date', 'name', 'kind', *SUMS]                 # county: a company's suits from there; kind = its most common one
ALL_COLS = ['id', 'date', 'first', 'name', 'kind', 'court', *SUMS, 'state', 'fips', 'viol']
PACK = ['name', 'kind', 'court', *SUMS, 'first', 'last']
COUNTS = ('court_total', 'court_open', 'court_product', 'court_work', 'court_consumer', 'court_rights', 'court_unnamed')
KEY = re.compile(r'[^A-Z0-9&]')

# governments, their offices and jails, and made-up names a suit uses until the real one is known
GOV = re.compile(r"\bunited states\b(?! (steel|fire|cellular|sugar|gypsum|life|liability|surety))|^(the )?(city|county|state|town|township|village|borough|parish|commonwealth|district) (and county )?of\b|\bcounty(, \w+( \w+)?)?$|\b(county|city|state|municipal|federal|regional) (jail|prison|court\w*|police|sheriff\w*|board|commission\w*)\b"
                 r"|\b(jail|prison|police|sheriff\w*|department of|dept\.? of|dep't of|correctional (facility|center|institution)|detention center|(superior|circuit|district|supreme|municipal|family|justice) court|board of|bureau of|commission on|internal revenue|social security|school district|public schools|unified school|secretary of|attorney general|postal service|forest service|intelligence agency|parole|probation|housing authority)\b"
                 r"|^(abc|xyz|doe|john doe|\w)\W+(corp\w*|co|company|inc\w*|llc|entit\w*)\W*$", re.I)
ENDS = re.compile(r'\b(inc|llc|l\.l\.c|corp|corporation|company|co|ltd|lp|l\.p|llp|n\.a)\.?$', re.I)

# the same, for a name without a company's legal ending
PUBLIC = re.compile(r'\b(count(y|ies)|state of|city of|united states?|school board|schools|jails?|authority|commission|courts?|security agency|health agency|housing agency|homeland security|national guard|public power|global media)\b|\bdistrict( \d+)?$', re.I)


def public(v):
    return bool(GOV.search(v) or PUBLIC.search(v) and not ENDS.search(v))


def cut(v):
    """May the name be cut off? The file keeps 30 characters, and a space in the last one is lost."""
    v = v.strip()
    return len(v) >= CUT or len(v) == CUT - 1 and not ENDS.search(v)


def named(v):
    """The defendant as a company name, None if it may be a person's or may be cut off."""
    v = re.sub(r'\s+', ' ', v or '').strip()
    v0 = v
    v = re.sub(r"[\s,;]+(et\.? ?al\.?|and others|a/?k/?a.*|d/?b/?a.*|f/?k/?a.*)$", '', v, flags=re.I).strip(' ,;')
    return None if cut(v0) or public(v) else epa_owners.company_name(N.clean(v) or '')


def read(path):
    """The file's needed columns, one row per case: a case that was reopened is there more than once, and its newest row counts."""
    import pandas as pd
    if path.endswith('.pkl'):
        d = pd.read_pickle(path)
    else:
        d = pd.concat([x[READ] for x in pd.read_sas(path, encoding='latin-1', chunksize=100_000)])
    return d.sort_values('TAPEYEAR', kind='stable').drop_duplicates(['DISTRICT', 'OFFICE', 'DOCKET'], keep='last')


def reduce(d, cty):
    """-> (company rows of PACK, county rows [FIPS, name, kind, *SUMS, first, last], {FIPS: counts}, stats)"""
    day = d['FILEDATE'].max()
    since = day.replace(year=day.year - 10)
    st, com, loc, counts, memo = defaultdict(int), {}, {}, {}, {}
    d = d[(d['FILEDATE'] > since) & ~d['DISP'].isin(MOVED)]
    st.update(cases=len(d), since=str(since)[:10], as_of=str(day)[:10])
    spell = defaultdict(Counter)

    def add(at, k, one, when):
        r = at.get(k)
        if r is None:
            at[k] = [*one, when, when]
        else:
            for i, x in enumerate(one):
                r[i] += x
            r[-2], r[-1] = min(r[-2], when), max(r[-1], when)
    for dist, when, juris, nos, cla, county, mdl, who, end, won in zip(*(d[c] for c in ('DISTRICT', 'FILEDATE', 'JURIS', 'NOS', 'CLASSACT', 'COUNTY', 'MDLDOCK', 'DEF', 'DISP', 'JUDGMENT'))):
        who = who if isinstance(who, str) else ''
        if who not in memo:
            memo[who] = named(who)
            if memo[who] is None and cut(who) and not public(re.sub(r'\W+et\W+al\W*$', '', who, flags=re.I)) and re.search(r'\b(inc|llc|l\.l\.c|corp\w*|company|co|ltd|bank|insurance|lp|llp)\b', who, re.I):
                memo[who] = False                        # a company, but the name may be cut off
        name = memo[who]
        if name is None:
            st['not_company'] += 1
            continue
        kind, court, when = KIND.get(int(nos) if nos == nos else 0, 'O'), DISTRICT.get(dist, ''), str(when)[:10]
        one = (1, int(end == OPEN), int(isinstance(mdl, str) and mdl.strip() not in ('', '-8', '0')), int(cla == 1), int(juris == 1), int(won == 1))
        st['suits'] += 1
        st['cut'] += name is False
        for k, x in zip(SUMS[1:], one[1:]):
            st[k] += x
        key = KEY.sub('', name.upper()) if name else None
        if name:
            spell[key][name] += 1
            add(com, (key, kind, court), one, when)
        f = county if juris != 1 and county in cty else None       # when the government sues, the county is the company's
        if f:
            c = counts.setdefault(f, dict.fromkeys(COUNTS, 0))
            for k, v in (('total', 1), ('open', one[1]), ('product', kind == 'P'), ('work', kind == 'W'), ('consumer', kind == 'C'), ('rights', kind == 'A'), ('unnamed', not name)):
                c['court_' + k] += int(v)
            if name:
                add(loc, (f, key, kind), one, when)
        else:
            st['no_county'] += 1
    best = {k: v.most_common(1)[0][0] for k, v in spell.items()}
    size = Counter()
    for (key, _, _), r in com.items():
        size[key] += r[0]
    rows = [[best[key], kind, court, *r] for (key, kind, court), r in com.items() if size[key] >= PAGE]
    here = {}
    for (f, key, kind), r in loc.items():
        here.setdefault((f, key), []).append((kind, r))
    places = []
    for (f, key), v in here.items():
        if sum(r[0] for _, r in v) >= SMALL:                       # one or two suits against a company could point at who sued
            n = len(SUMS)
            places.append([f, best[key], max(v, key=lambda x: x[1][0])[0], *(sum(r[i] for _, r in v) for i in range(n)), min(r[n] for _, r in v), max(r[n + 1] for _, r in v)])
    st.update(companies=len(size), paged=sum(v >= PAGE for v in size.values()))
    rows.sort(), places.sort()
    return rows, places, counts, dict(st)


def pack(path, out, cache):
    p, _ = N.first_available('gaz', [int(N.TODAY[:4]) - i for i in range(3)], cache, 60)
    rows, places, counts, st = reduce(read(path), N.counties(p)[0])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with gzip.open(out, 'wt', encoding='utf-8') as fh:
        json.dump({'cols': PACK, 'made': N.TODAY, 'rows': rows, 'places': places, 'counts': [[f, *(c[k] for k in COUNTS)] for f, c in sorted(counts.items())], 'stats': st}, fh, separators=(',', ':'), ensure_ascii=False)
    print('Court file:', st, 'company rows', len(rows), 'county rows', len(places), 'bytes', os.path.getsize(out))


def build(o, cty):
    """The packed file -> (rows by county, company rows, counts, stats). Names are tested again, so a stricter rule works without the big file."""
    listed, out, memo = defaultdict(list), [], {}
    ok = lambda v: memo[v] if v in memo else memo.setdefault(v, named(v) == v)  # noqa: E731
    hid = lambda *k: hashlib.sha256('|'.join(k).encode()).hexdigest()[:12]  # noqa: E731
    n = len(SUMS)
    for name, kind, court, *r in o['rows']:
        if ok(name):
            x = dict(zip(SUMS, r[:n]), id=hid(name, kind, court), date=r[n + 1], first=r[n], name=name, kind=kind, court=court, state='', fips=None, viol=r[SUMS.index('won')])
            out.append([x[k] for k in ALL_COLS])
    for f, name, kind, *r in o['places']:
        if f in cty and ok(name) and r[0] >= SMALL:
            x = dict(zip(SUMS, r[:n]), id=hid(f, name), date=r[n + 1], name=name, kind=kind)
            listed[f].append([x[k] for k in COLS])
    i = COLS.index('cases')
    for v in listed.values():
        v.sort(key=lambda r: (-r[i], r[2]))
    counts = {f: dict(zip(COUNTS, c)) for f, *c in o['counts'] if f in cty}
    return dict(listed), out, counts, dict(o['stats'], listed=sum(map(len, listed.values())), company_rows=len(out), counties=len(counts), made=o['made'])


def fresh(cache, age):
    with open(PACKED, 'rb') as fh:
        raw = fh.read()
    p, _ = N.first_available('gaz', [int(N.TODAY[:4]) - i for i in range(3)], cache, 60)
    listed, out, counts, st = build(json.loads(gzip.decompress(raw)), N.counties(p)[0])
    if st['suits'] < 500_000 or st['company_rows'] < 20_000:
        raise RuntimeError(f'the court file looks incomplete: {st}')
    src = {'fjc': {'title': N.SOURCES['fjc'][0], 'url': N.SOURCES['fjc'][1], 'file': 'data/courts/suits.json.gz', 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(), 'pulled': st['made'], 'raw_published': False}}
    return listed, out, counts, st, src, []


def main(argv):
    cache = argv[argv.index('--cache') + 1]
    if '--pack' in argv:
        i = argv.index('--pack')
        return pack(argv[i + 1], argv[i + 2], cache)
    listed, out, counts, st, src, _ = O.fresh_or_last(fresh, cache, 'court', ALL_COLS, COLS)
    size = O.publish(argv[1], cache, 'court', 'ct', listed, out, counts, COLS, ALL_COLS, {'court_total': 0}, src, st,
                     f'Federal civil suits whose first defendant is plainly a company, by the county of the person or business that sued. A company is named in a county only with {SMALL} or more suits from there; who sued is never shown.')
    N.log('Federal court cases:', st, f'{size / 1e6:.1f} MB')


if __name__ == '__main__':
    main(sys.argv)
