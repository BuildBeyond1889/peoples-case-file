"""Nonprofits: money, leaders' pay and lobbying from their tax returns, and how many lost their tax exemption (no key needed).

    python collector/nonprofits.py <nat> --cache <cache> [--drop-raw]

Runs after banned.py and before families.py. Writes
  <nat>/np/<FIPS>.json                one row per nonprofit in the county with $1 million or more in yearly revenue
  <nat>/c/<FIPS>.json                 adds counts
  <cache>/nonprofit_rows.json.gz      those with $5 million or more, for the company pages

Sources, all from the Internal Revenue Service (IRS): the list of active tax-exempt organizations, the yearly extract of figures from Form 990,
and the list of organizations that lost their exemption for not filing three years in a row. Only the full Form 990 is used: private
foundations, which often carry a family's name, file another form and are only counted. Nobody's own pay is read: the figure is the total for all
officers, directors and key employees. The county comes from the ZIP code on file. Street addresses and 'in care of' names are not kept.
"""
import csv, io, os, re, sys, zipfile
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coal_permits  # noqa: E402
import epa_owners  # noqa: E402
import labor  # noqa: E402
import national as N  # noqa: E402
import osha as O  # noqa: E402

BMF = 'https://www.irs.gov/pub/irs-soi/eo{}.csv'
F990 = 'https://www.irs.gov/pub/irs-soi/{:02d}eoextract990.zip'
GONE = 'https://apps.irs.gov/pub/epostcard/data-download-revocation.zip'
LEAST, PAGE = 1_000_000, 5_000_000            # yearly revenue for a row in the county list, and for a place on a company page
KIND = {'03': 'C', '04': 'W', '05': 'U', '06': 'B', '07': 'S', '08': 'F', '09': 'V', '12': 'P', '14': 'R'}       # charity, social welfare, union or farm group, business league, social club, fraternal, benefit fund, utility co-op, credit union
FIELD = {**dict.fromkeys('A', 'A'), **dict.fromkeys('B', 'E'), **dict.fromkeys('CD', 'N'), **dict.fromkeys('EFGH', 'H'), **dict.fromkeys('IJKLMNOP', 'S'), **dict.fromkeys('Q', 'I'), **dict.fromkeys('RSTUVW', 'C'), **dict.fromkeys('X', 'R'), **dict.fromkeys('Y', 'M')}
KIN = re.compile(r'\b(family|irrevocable|revocable|living|testamentary|estate of|ttee|trustee|tr ?u/?w|u/?w|memorial tr(ust)?|charitable (remainder|lead)|unitrust)\b', re.I)
COLS = ['id', 'date', 'name', 'city', 'kind', 'field', 'revenue', 'spent', 'assets', 'gifts', 'leaders', 'top', 'staff', 'lobby', 'flags']      # flags: L lobbied, P political campaign spending, X an improper benefit to an insider
ALL_COLS = COLS + ['state', 'fips', 'viol', 'orgs']
COUNTS = ('nonprofit_total', 'nonprofit_big', 'nonprofit_revenue', 'nonprofit_revoked', 'nonprofit_foundations', 'nonprofit_private')


def may_show(v):
    """These organizations must publish the return the figures come from, and private foundations are not among them, so a name without a legal form is fine unless it could be a person's or a family's."""
    if not v or KIN.search(v) or '@' in v or N.clean(v) != v:
        return False
    return epa_owners.company_name(v) == v or not epa_owners.ANY_FIRST.search(v) and len(v.split()) > 1


def num(v):
    try:
        return int(float(v or 0))
    except ValueError:
        return 0


def build(bmf, f990, gone, zips, cty, since, towns={}):
    """bmf, f990: rows; gone: (state, ZIP, day posted, town); towns: {(state, town): FIPS}, for ZIP codes that are only post office boxes and have no place on the map. -> (rows by county, company rows, counts, stats)"""
    st, listed, out, counts = defaultdict(int), defaultdict(list), [], {}

    def at(state, z, city):
        f = zips.get((z or '').strip()[:5])
        if not f:
            f = towns.get(((state or '').strip(), labor.town(city)))
            st['by_town'] += bool(f)
        return f if f and cty[f]['state'] == (state or '').strip() else None

    def add(f, k, v=1):
        counts.setdefault(f, dict.fromkeys(COUNTS, 0))['nonprofit_' + k] += v
    last = {}
    for r in f990:                                       # an organization's newest return
        k = r['EIN'].strip().zfill(9)
        if k not in last or r['tax_pd'] > last[k]['tax_pd']:
            last[k] = r
    for o in bmf:
        f = at(o['STATE'], o['ZIP'], o['CITY'])
        pf = o['SUBSECTION'] == '03' and o['FOUNDATION'] in ('02', '03', '04')
        st['total'] += 1
        st['foundations'] += pf
        if f:
            add(f, 'total')
            add(f, 'foundations', int(pf))
        else:
            st['no_county'] += 1
        r = last.get(o['EIN'].strip().zfill(9))
        if pf or not r or num(r['totrevenue']) < LEAST or not re.fullmatch(r'20\d\d(0[1-9]|1[0-2])', r['tax_pd']):
            continue
        name = N.clean(re.sub(r'\s+', ' ', o['NAME']).strip()) or ''
        name = epa_owners.company_name(name) or name
        name = name if may_show(name) else None
        city = re.sub(r'\s+', ' ', o['CITY']).strip().title()
        x = dict(id=o['EIN'].strip().zfill(9) if name else None, date=f"{r['tax_pd'][:4]}-{r['tax_pd'][4:]}", name=name, city=city if O.CITY.fullmatch(city) else None, kind=KIND.get(o['SUBSECTION'], 'O'),
                 field=FIELD.get((o['NTEE_CD'] or ' ')[0], ''), revenue=num(r['totrevenue']), spent=num(r['totfuncexpns']), assets=num(r['totassetsend']), gifts=num(r['totcntrbgfts']), leaders=num(r['compnsatncurrofcr']), top=num(r['noindiv100kcnt']),
                 staff=num(r['noemplyeesw3cnt']), lobby=num(r['feesforsrvclobby']), flags=''.join(c for c, k in (('L', 'lbbyingactvtscd'), ('P', 'politicalactvtscd'), ('X', 'engageexcessbnftcd')) if r[k] == 'Y'), state=o['STATE'], fips=f, viol=0, orgs=1)
        st['big'] += 1
        st['withheld'] += not name
        st['lobbied'] += 'L' in x['flags']
        st['last'] = max(st['last'] or '', x['date'])
        if name and x['revenue'] >= PAGE:
            out.append([x[k] for k in ALL_COLS])
        if f:
            add(f, 'big')
            add(f, 'revenue', x['revenue'])
            add(f, 'private', int(not name))
            if name:                                     # figures without a name would say nothing, and could still point at one
                listed[f].append([x[k] for k in COLS])
    for state, z, day, city in gone:
        if day >= since:
            st['revoked'] += 1
            if f := at(state, z, city):
                add(f, 'revoked')
    i = COLS.index('revenue')
    for v in listed.values():
        v.sort(key=lambda r: (-r[i], r[0]))
    st.update(listed=sum(map(len, listed.values())), company_rows=len(out), counties=len(counts))
    return dict(listed), out, counts, dict(st)


MONTH = dict(zip('JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC'.split(), range(1, 13)))


def posted(path):
    """The auto-revocation list: (state, ZIP, day the IRS posted it), for those not reinstated."""
    with zipfile.ZipFile(path) as z, z.open(z.namelist()[0]) as fh:
        for line in io.TextIOWrapper(fh, 'latin-1'):
            v = line.rstrip('\r\n').split('|')
            if len(v) == 12 and not v[11].strip() and (m := re.fullmatch(r'(\d\d)-([A-Z]{3})-(\d{4})', v[10].strip())):   # EIN, name, second name, street, town, state, ZIP, country, kind, revoked, posted, reinstated
                yield v[5], v[6], f'{m[3]}-{MONTH[m[2]]:02d}-{m[1]}', v[4]


def fresh(cache, age):
    yy, src, raw = int(N.TODAY[2:4]), {}, []
    csv.field_size_limit(10 ** 8)
    parts = []
    for i in (1, 2, 3, 4):
        p, m = N.download('irs_eo', BMF.format(i), cache, age)
        parts.append(p)
        src['irs_eo'] = dict(m, api=m['url'], url=N.SOURCES['irs_eo'][1])
    p990 = None
    for y in (yy, yy - 1, yy - 2):                        # the extract for a year comes out in the summer after it
        try:
            p990, m = N.download('irs_990', F990.format(y), cache, 60)
            break
        except Exception as e:  # noqa: BLE001
            if getattr(e, 'code', None) not in (403, 404):
                raise
    src['irs_990'] = dict(m, api=m['url'], url=N.SOURCES['irs_990'][1])
    pg, m = N.download('irs_gone', GONE, cache, age)
    src['irs_gone'] = dict(m, api=GONE, url=N.SOURCES['irs_gone'][1])
    zips, cty, _ = O.places(cache)
    ys = [int(N.TODAY[:4]) - i for i in range(3)]
    towns = labor.towns([N.first_available(k, ys, cache, 60)[0] for k in ('gaz_place', 'gaz_cousub')], coal_permits.county_areas(cache, ys), cty)

    def bmf():
        for p in parts:
            with open(p, encoding='latin-1', newline='') as fh:
                yield from csv.DictReader(fh)

    def f990():
        keep = ('EIN', 'tax_pd', 'totrevenue', 'totfuncexpns', 'totassetsend', 'totcntrbgfts', 'compnsatncurrofcr', 'noindiv100kcnt', 'noemplyeesw3cnt', 'feesforsrvclobby', 'lbbyingactvtscd', 'politicalactvtscd', 'engageexcessbnftcd')
        with zipfile.ZipFile(p990) as z, z.open(next(n for n in z.namelist() if n.lower().endswith('.csv'))) as fh:
            for r in csv.DictReader(io.TextIOWrapper(fh, 'latin-1')):
                yield {k: r[k] for k in keep}
    since = f'{int(N.TODAY[:4]) - 3}{N.TODAY[4:]}'
    listed, out, counts, st = build(bmf(), f990(), posted(pg), zips, cty, since, towns)
    st.update(since=since, as_of=N.TODAY)
    if st['total'] < 1_700_000 or st['big'] < 80_000 or st['revoked'] < 60_000 or st['no_county'] > st['total'] * 0.06:
        raise RuntimeError(f'the IRS files look incomplete: {st}')
    return listed, out, counts, st, src, [*parts, p990, pg]


def main(argv):
    cache = argv[argv.index('--cache') + 1]
    listed, out, counts, st, src, raw = O.fresh_or_last(fresh, cache, 'nonprofit', ALL_COLS, COLS)
    size = O.publish(argv[1], cache, 'nonprofit', 'np', listed, out, counts, COLS, ALL_COLS, {'nonprofit_total': 0}, src, st,
                     'Active tax-exempt organizations on the IRS list, in the county of their ZIP code, or of their town when the ZIP code is only for post office boxes. Those with $1 million or more in yearly revenue are listed with figures from their newest Form 990. Private foundations are counted, never listed.')
    if '--drop-raw' in argv:
        for p in raw:
            os.remove(p)
    N.log('Nonprofits:', st, f'{size / 1e6:.1f} MB')


if __name__ == '__main__':
    main(sys.argv)
