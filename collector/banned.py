"""Companies barred from federal work or from federal health care programs.

    python collector/banned.py <nat> --cache <cache> [--sam <SAM_Exclusions_Public_Extract zip or csv>]

Runs after banks.py and before families.py. Writes
  <nat>/bn/<FIPS>.json          one row per ban on a company in the county that can be named
  <nat>/c/<FIPS>.json           adds counts
  <cache>/ban_rows.json.gz      the same rows, for the company pages

Sources: the list of excluded individuals and entities of the Health and Human Services inspector general (HHS-OIG; fetched each run), and the
public exclusions extract of SAM.gov. SAM.gov's terms don't allow automated downloads, so that file is downloaded by hand, reduced by
`--pack` to companies only, and kept in data/sam/. Without it only the health care bans show.
Both lists hold only bans in force on the day they were made. People on them are skipped: never counted, listed or written anywhere.
The county comes from the ZIP code. Street addresses are not kept.

    python collector/banned.py --pack <downloaded zip> data/sam/exclusions.json.gz
"""
import csv, gzip, hashlib, io, json, os, re, sys, zipfile
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_owners  # noqa: E402
import national as N  # noqa: E402
import osha as O  # noqa: E402
from recalls import short  # noqa: E402

OIG = 'https://oig.hhs.gov/exclusions/downloadables/UPDATED.csv'
SAM = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'sam', 'exclusions.json.gz')
# Social Security Act section -> why (OIG's own list of exclusion authorities)
WHY = {'1128a1': 'convicted of a crime against a federal health program', '1128a2': 'convicted of abusing or neglecting patients', '1128a3': 'convicted of felony health care fraud', '1128a4': 'convicted of a felony over controlled substances',
       '1128b1': 'convicted of misdemeanor health care fraud', '1128b2': 'convicted of obstructing an investigation', '1128b3': 'convicted of a misdemeanor over controlled substances', '1128b4': 'license revoked or suspended',
       '1128b5': 'barred by another federal or state health program', '1128b6': 'overcharged, or gave unnecessary or poor care', '1128b7': 'fraud, kickbacks or other banned acts', '1128b8': 'owned or controlled by someone who is barred',
       '1128b11': 'didn’t give payment information', '1128b12': 'refused inspectors access', '1128b15': 'its owner was convicted or barred', '1128Aa': 'false or improper claims', 'BRCH SA': 'broke a settlement agreement', 'BRCH CIA': 'broke a corporate integrity agreement'}
PACK = ['name', 'city', 'state', 'zip', 'agency', 'type', 'start', 'end', 'sam']
COLS = ['id', 'date', 'name', 'city', 'list', 'agency', 'kind', 'why', 'until']      # list: H the HHS list, S SAM.gov
ALL_COLS = COLS + ['state', 'fips', 'viol', 'health', 'federal']
COUNTS = ('ban_total', 'ban_health', 'ban_federal', 'ban_private')


def day(v):
    v = (v or '').strip()
    if m := re.fullmatch(r'(\d{4})(\d\d)(\d\d)', v):
        return '' if v == '00000000' else '-'.join(m.groups())
    if m := re.fullmatch(r'(\d\d?)/(\d\d?)/(\d{4})', v):
        return f'{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}'
    return v[:10] if re.match(r'\d{4}-\d\d-\d\d', v) else ''


def build(oig, sam, zips, cty):
    """oig: rows of the HHS list; sam: dicts of PACK. -> (rows by county, company rows, counts, stats)"""
    st, listed, out, counts, memo = defaultdict(int), defaultdict(list), [], {}, {}
    nm = lambda v: memo[v] if v in memo else memo.setdefault(v, shown(v))  # noqa: E731
    rows = []
    for r in oig:
        if r['BUSNAME'].strip() and not r['LASTNAME'].strip() and not day(r['REINDATE']):
            code = r['EXCLTYPE'].strip()
            rows.append(('H', day(r['EXCLDATE']), r['BUSNAME'], r['CITY'], r['STATE'], r['ZIP'], 'HHS inspector general', r['GENERAL'].strip().strip('(').strip().lower() or None, WHY.get(code, 'section ' + code), None))
    for r in sam:
        if r['end'] and r['end'] < N.TODAY:                     # the file is downloaded by hand, so a ban can end before the next one
            st['ended'] += 1
            continue
        rows.append(('S', r['start'], r['name'], r['city'], r['state'], r['zip'], r['agency'], None, r['type'] or None, r['end'] or None))
    same = defaultdict(int)
    for li, d, raw, city, state, z, agency, kind, why, until in rows:
        name, state = nm(raw), (state or '').strip()[:2].upper()
        f = zips.get((z or '').strip()[:5])
        f = f if f and cty[f]['state'] == state else None
        city = re.sub(r'\s+', ' ', city or '').strip()
        k = hashlib.sha256(f'{li}{raw}{state}{d}'.encode()).hexdigest()[:10]
        same[k] += 1
        x = dict(id=f'{li}{k}' + (f'-{same[k]}' if same[k] > 1 else ''), date=d, name=name, city=city.title() if O.CITY.fullmatch(city) else None, list=li, agency=short(agency, 80), kind=kind, why=short(why, 120), until=until,
                 state=state if state in STATES else '', fips=f, viol=1, health=int(li == 'H'), federal=int(li == 'S'))
        st['bans'] += 1
        st['health' if li == 'H' else 'federal'] += 1
        st['withheld'] += not name
        st['no_county'] += not f
        if name:
            out.append([x[k] for k in ALL_COLS])
        if f:
            c = counts.setdefault(f, dict.fromkeys(COUNTS, 0))
            for k, v in (('total', 1), ('health', x['health']), ('federal', x['federal']), ('private', not name)):
                c['ban_' + k] += int(v)
            if name:                                     # a town and a date without the name could still point at a person: only counted
                listed[f].append([x[k] for k in COLS])
    for v in listed.values():
        v.sort(key=lambda r: (r[1], r[0]), reverse=True)
    st.update(listed=sum(map(len, listed.values())), company_rows=len(out), counties=len(counts))
    return dict(listed), out, counts, dict(st)


TITLE = re.compile(r"\b(M\.? ?D|D\.? ?D\.? ?S|D\.?M\.?D|D\.? ?O|D\.? ?C|D\.?P\.?M|O\.?D|PH\.? ?D|R\.?N|R\.?PH|N\.?P|L\.?C\.?S\.?W|ESQ|DR|DOCTOR|ESTATE)\b\.?", re.I)
FORM = re.compile(r"[\s,]+(inc(orporated)?|l\.? ?l\.? ?c|corp(oration)?|co(mpany)?|ltd|limited|p\.? ?a|p\.? ?c|p\.? ?l\.? ?l\.? ?c|l\.? ?l\.? ?p|s\.? ?c)\.?$", re.I)

TRADE = re.compile(r"\b(\w*med\w*|\w*pharma\w*|\w*care|health\w*|home\w*|hospi\w*|clinic\w*|cent(er|re)s?|ctr|lab\w*|drugs?|rx|ambul\w*|ems|transp\w*|cab|supply|suppl\w*|equipment|eqpt|services?|svcs?|systems?|solutions?|group|associates|assoc|management|consult\w*|"
                   r"enterprises?|nursing|rehab\w*|therap\w*|dental|dentist\w*|chiropract\w*|imaging|diagnos\w*|billing|marketing|products?|distribut\w*|construct\w*|contract\w*|builders?|electric\w*|industr\w*|international|global|holdings?|technolog\w*|"
                   r"aviation|security|logistics|trading|manufactur\w*|food\w*|farms?|institute|agency|partners\w*|network\w*|programs?|resources?|optical|vision|hearing|orthop\w*|prosth\w*|wellness|recovery|counsel\w*|behavior\w*|pain|staffing|sales|company)\b", re.I)
SOLO = re.compile(r'therapy|dentistry|chiropractic|psychology|counseling|optometry|podiatry|acupuncture|nursing|massage', re.I)

OWNER = re.compile(r"\b(owners?|owned|d/?b/?a|aka|sole|trustees?|sons?|brothers|bros|daughters?|family)\b|^[\w'-]+ (and|&) (associates|assoc|co|company)\b", re.I)


def shown(v):
    """A stricter name rule than the other sections': being on this list is serious, so a doctor's own practice, or a company with someone's first name in its name, is withheld."""
    v = epa_owners.company_name(N.clean(v or ''))
    bare = re.sub(r'[^A-Za-z ]', ' ', FORM.sub('', v or '')).split()
    if len(bare) in (2, 3) and all(len(w) > 1 for w in bare) and not TRADE.search(' '.join(bare)) or len(bare) == 3 and SOLO.fullmatch(bare[2]):       # nothing says what the business does, or two words and a profession
        return None
    if len(bare) == 3 and not TRADE.search(' '.join(bare[:2])) or OWNER.search(v or '') or len(bare) > 1 and len(bare[0]) == 1 and not TRADE.search(' '.join(bare)):   # 'Lee Doe Associates', 'J. P. Doe', 'Doe & Sons'
        return None
    return None if not v or TITLE.search(FORM.sub('', v)) or epa_owners.ANY_FIRST.search(v) or re.match(r"[A-Z'-]{3,} [A-Z]\.? [A-Z'-]{3,}", v, re.I) else v


STATES = set('AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY PR GU VI AS MP'.split())


def pack(path, out):
    """The hand-downloaded SAM.gov file -> companies only, in the United States, the columns of PACK."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            data = z.read(next(n for n in z.namelist() if n.lower().endswith('.csv')))
    else:
        with open(path, 'rb') as fh:
            data = fh.read()
    rd = csv.DictReader(io.StringIO(data.decode('utf-8-sig', 'replace')))
    col = {re.sub(r'[^a-z]', '', c.lower()): c for c in rd.fieldnames}
    need = {'name': 'name', 'city': 'city', 'state': 'stateprovince', 'zip': 'zipcode', 'agency': 'excludingagency', 'type': 'exclusiontype', 'start': 'activedate', 'end': 'terminationdate', 'sam': 'samnumber'}
    miss = [v for v in [*need.values(), 'classification', 'country', 'last'] if v not in col]
    if miss:
        raise RuntimeError(f'the SAM.gov file has other columns than expected: {miss} missing')
    keep, seen = [], defaultdict(int)
    for r in rd:
        kind = r[col['classification']].strip()
        seen[kind] += 1
        if kind != 'Firm' or r[col['last']].strip() or r[col['country']].strip() not in ('USA', 'PRI', 'US'):       # people, ships and the sanctions lists are left out
            continue
        x = {k: (r[col[v]] or '').strip() for k, v in need.items()}
        if x['agency'].upper() in ('HHS', 'HEALTH AND HUMAN SERVICES, DEPARTMENT OF'):             # the HHS list again, which is fetched fresh each run
            seen['HHS firms, skipped'] += 1
            continue
        x['start'], x['end'], x['zip'] = day(x['start']), day(x['end']), x['zip'][:5]
        if shown(x['name']):
            keep.append([x[k] for k in PACK])
        else:
            keep.append([x[k] if k in ('state', 'zip', 'end') else None for k in PACK])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with gzip.open(out, 'wt', encoding='utf-8') as fh:
        json.dump({'cols': PACK, 'made': N.TODAY, 'sha256': hashlib.sha256(data).hexdigest(), 'rows': keep}, fh, separators=(',', ':'), ensure_ascii=False)
    print('SAM.gov file: rows by kind', dict(seen), 'companies kept', len(keep), 'names withheld', sum(not r[0] for r in keep))


def fresh(cache, age):
    path, m = N.download('oig', OIG, cache, age)
    p = os.path.join(cache, 'oig_exclusions.csv')
    os.replace(path, p)
    src = {'oig': dict(m, file='oig_exclusions.csv', api=OIG, url=N.SOURCES['oig'][1])}
    with open(p, encoding='latin-1', newline='') as fh:
        oig = list(csv.DictReader(fh))
    sam, made = [], None
    if os.path.exists(SAM):
        with gzip.open(SAM, 'rt', encoding='utf-8') as fh:
            d = json.load(fh)
        sam, made = [dict(zip(d['cols'], r)) for r in d['rows']], d['made']
        src['sam'] = {'title': N.SOURCES['sam'][0], 'url': N.SOURCES['sam'][1], 'file': 'data/sam/exclusions.json.gz', 'sha256': d['sha256'], 'pulled': made, 'raw_published': False}
    zips, cty, _ = O.places(cache)
    listed, out, counts, st = build(oig, sam, zips, cty)
    st.update(as_of=N.TODAY, sam_as_of=made)
    if st['health'] < 3000 or st['no_county'] > st['bans'] * 0.12 or made and st['federal'] < 2000:
        raise RuntimeError(f'the exclusion lists look incomplete: {st}')
    return listed, out, counts, st, src, [p]


def main(argv):
    if argv[1] == '--pack':
        return pack(argv[2], argv[3])
    cache = argv[argv.index('--cache') + 1]
    listed, out, counts, st, src, raw = O.fresh_or_last(fresh, cache, 'ban', ALL_COLS, COLS)
    size = O.publish(argv[1], cache, 'ban', 'bn', listed, out, counts, COLS, ALL_COLS, {'ban_total': 0}, src, st,
                     'Companies barred from federal health care programs (HHS inspector general) or from federal contracts and grants (SAM.gov), with bans in force only, in the county of the listed ZIP code. People on the lists are left out. '
                     'A company is named only when the name is plainly a company.')
    if '--drop-raw' in argv:
        for p in raw:
            os.remove(p)
    N.log('Banned companies:', st, f'{size / 1e6:.2f} MB')


if __name__ == '__main__':
    main(sys.argv)
