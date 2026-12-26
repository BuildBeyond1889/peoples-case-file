"""Private fundraising: the SEC's Form D files, reduced to one row per offering by a company.

    python home/form_d.py        writes <PC folder>/publish/sec/formd.json.gz (run.py runs it after sec_national.py)

Runs at home because the SEC turns GitHub's servers away. The quarterly files also hold the names and addresses of officers, directors,
signers and salespeople: those tables are never opened. Street addresses and phone numbers in the issuer table are never copied.
collector/raises.py reads the result.
"""
import csv, gzip, io, json, os, re, sys, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sec_national as S  # noqa: E402

PAGE = S.SEC + '/data-research/sec-markets-data/form-d-data-sets'
QUARTERS = 13
COLS = ['file', 'acc', 'cik', 'first', 'last', 'name', 'city', 'state', 'zip', 'group', 'fund', 'offered', 'sold', 'investors', 'nonacc', 'insiders', 'rule']      # offered: null = no limit set; insiders: dollars going to officers, directors or promoters
MONTH = dict(zip('JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC'.split(), range(1, 13)))


def day(v):
    m = re.match(r'(\d\d)-([A-Z]{3})-(\d{4})', (v or '').strip().upper())
    return f'{m[3]}-{MONTH[m[2]]:02d}-{m[1]}' if m else (v or '')[:10]


def num(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def table(z, name):
    with z.open(next(x for x in z.namelist() if x.upper().endswith('/' + name) or x.upper() == name)) as fh:
        yield from csv.DictReader(io.TextIOWrapper(fh, 'utf-8', 'replace'), delimiter='\t')


def reduce(paths):
    """The newest state of each offering (its file number), with the day it was first filed in these files."""
    out = {}
    for p in paths:
        with zipfile.ZipFile(p) as z:
            subs = {r['ACCESSIONNUMBER']: (r['FILE_NUM'].strip(), day(r['FILING_DATE'])) for r in table(z, 'FORMDSUBMISSION.TSV') if r['TESTORLIVE'] == 'LIVE'}
            who = {r['ACCESSIONNUMBER']: {k: (r[c] or '').strip() for k, c in (('cik', 'CIK'), ('name', 'ENTITYNAME'), ('city', 'CITY'), ('state', 'STATEORCOUNTRY'), ('zip', 'ZIPCODE'))} for r in table(z, 'ISSUERS.TSV') if r['IS_PRIMARYISSUER_FLAG'].strip().upper() in ('YES', 'TRUE', 'Y', '1')}
            for r in table(z, 'OFFERING.TSV'):
                a = r['ACCESSIONNUMBER']
                if a not in subs or a not in who:
                    continue
                f, d = subs[a]
                k = f or a
                old = out.get(k)
                x = dict(who[a], file=f, acc=a, first=min(d, old['first']) if old else d, last=d, group=r['INDUSTRYGROUPTYPE'].strip(), fund=(r['INVESTMENTFUNDTYPE'] or '').strip(), offered=num(r['TOTALOFFERINGAMOUNT']), sold=num(r['TOTALAMOUNTSOLD']) or 0,
                         investors=num(r['TOTALNUMBERALREADYINVESTED']) or 0, nonacc=num(r['NUMBERNONACCREDITEDINVESTORS']) or 0, insiders=num(r['GROSSPROCEEDSUSED_DOLLARAMOUNT']) or 0, rule=(r['FEDERALEXEMPTIONS_ITEMS_LIST'] or '').split(',')[0].strip())
                x['zip'] = x['zip'][:5]
                if old and (old['last'], old['acc']) > (d, a):
                    old['first'] = x['first']
                else:
                    out[k] = x
    return [[x[c] for c in COLS] for _, x in sorted(out.items())]



def hide(rows):
    """This file is public too: an offering whose issuer may be a person or a family keeps its figures and ZIP code, and nothing that names it."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'collector'))
    import raises
    gone, memo = [COLS.index(k) for k in ('file', 'acc', 'cik', 'name', 'city')], {}
    out = []
    for r in rows:
        v = r[COLS.index('name')] or ''
        if v not in memo:
            memo[v] = raises.named(v)
        out.append(list(r) if memo[v] else [None if i in gone else x for i, x in enumerate(r)])
    return out


def main():
    body, _ = S.fetch(PAGE, cache=False)
    links = re.findall(r'href="([^"]*/(\d{4}q[1-4])_d\.zip)"', (body or b'').decode('utf-8', 'replace'))
    links = sorted({q: u for u, q in links}.items(), reverse=True)[:QUARTERS]
    if len(links) < QUARTERS:
        sys.exit('Form D: the SEC page lists too few files; the last result is kept')
    d = os.path.join(S.DATA, 'formd')
    os.makedirs(d, exist_ok=True)
    paths = []
    for q, u in links:
        p = os.path.join(d, q + '_d.zip')
        if not S.download(u if u.startswith('http') else S.SEC + u, p, 400):
            sys.exit(f'Form D: {q} could not be read; the last result is kept')
        paths.append(p)
    rows = hide(reduce(sorted(paths)))
    if len(rows) < 60_000:
        sys.exit(f'Form D: only {len(rows)} offerings; the last result is kept')
    out = os.path.join(S.OUT, 'formd.json.gz')
    with open(out + '.part', 'wb') as raw, gzip.GzipFile(fileobj=raw, mode='wb', mtime=0, filename='') as fh:
        fh.write(json.dumps({'cols': COLS, 'made': S.TODAY, 'from': links[-1][0], 'to': links[0][0], 'rows': rows}, separators=(',', ':'), ensure_ascii=False).encode())
    os.replace(out + '.part', out)
    S.log(f'Form D: {len(rows)} offerings, {links[-1][0]} to {links[0][0]}, {os.path.getsize(out) / 1e6:.1f} MB')


if __name__ == '__main__':
    main()
