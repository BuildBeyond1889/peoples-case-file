"""Unfair labor practice charges against employers, month by month, from the National Labor Relations Board's (NLRB) public data search.

    python collector/labor_pull.py OUT_DIR [--first 2021-01] [--base DIR] [--again N] [--hours H]

Uses the page anyone can use (nlrb.gov/advanced-search, report "C Case Report"): it asks for one month, waits while the board's server makes
the file, and reads it. That is slow (about 9 charges a second), so finished months are kept in OUT_DIR/<YYYY-MM>.json.gz and only the
newest months, and the N oldest-read ones, are asked for again. --base: another place with finished months (data/labor).

The board's file has the names, addresses and phone numbers of the people and lawyers in a case. None of that is kept, not even on this
computer: each row is cut down to the fields in COLS before anything is written, and the employer's name is kept only when it is plainly a
company's. Only charges against employers (CA cases) are kept.
"""
import csv, gzip, io, json, os, re, sys, time, urllib.parse, urllib.request, uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_owners  # noqa: E402
import national as N  # noqa: E402

SITE = 'https://www.nlrb.gov'
COLS = ['case', 'name', 'city', 'state', 'filed', 'closed', 'status', 'reason', 'workers', 'claims']
HEAD = ['Case Number', 'Case Name', 'City', 'States & Territories', 'Date Filed', 'Date Closed', 'Status', 'Reason Closed', 'Employees on charge/petition', 'Allegations']
CLAIM = re.compile(r'^8\([a]\)\(\d\)(\([A-Z]\))?\s*\S')


def get(path, token):
    req = urllib.request.Request(SITE + path, headers={'User-Agent': N.UA, 'Cookie': 'nlrb-dl-sessid=' + token})
    for n in range(5):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read().decode('utf-8-sig')
        except Exception as e:
            if n == 4 or getattr(e, 'code', None) in (401, 403, 404):
                raise
            time.sleep(10 * 2 ** n)


def iso(v):
    m = re.fullmatch(r'(\d\d)/(\d\d)/(\d{4})', (v or '').strip())
    return f'{m[3]}-{m[1]}-{m[2]}' if m else ''


def trim(r):
    """One row of the board's file -> the fields we keep, or None if it isn't a charge against an employer."""
    if not re.search(r'-CA-', r['Case Number'] or ''):
        return None
    e = re.sub(r'\D', '', r['Employees on charge/petition'] or '')
    return {'case': r['Case Number'].strip(), 'name': epa_owners.company_name(N.clean(r['Case Name'] or '')), 'city': N.clean(re.sub(r'[\d@].*', '', r['City'] or '')) or None, 'state': (r['States & Territories'] or '').strip()[:2],
            'filed': iso(r['Date Filed']), 'closed': iso(r['Date Closed']), 'status': (r['Status'] or '').strip(), 'reason': (r['Reason Closed'] or '').strip(), 'workers': int(e) if e else None,
            'claims': sorted({x.strip() for x in (r['Allegations'] or '').split('\n') if CLAIM.match(x.strip())})}


def month(ym):
    y, m = map(int, ym.split('-'))
    last = [31, 29 if y % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
    tok = str(uuid.uuid4())
    page = get('/advanced-search?' + urllib.parse.urlencode({'foia_report_type': 'c_case_report', 'from_date': f'{ym}-01', 'to_date': f'{ym}-{last}'}), tok)
    b = re.search(r'data-typeofreport="([^"]+)" data-cacheid="([^"]+)"', page)
    if not b:
        if ym == N.TODAY[:7]:                                    # the first days of a month: nothing filed yet, so nothing to download
            return None, 0
        raise RuntimeError('the download button is gone from the page')
    d = json.loads(get(f'/nlrb-downloads/start-download/{b[1]}/{b[2]}/{tok}', tok))['data']
    if f'{m:02d}/01/{y}' not in d['name'] or not 0 < d['total'] < 20000:
        raise RuntimeError(f'not the month asked for: {d["name"]}, {d["total"]}')
    while not d['finished']:
        time.sleep(1)
        d = json.loads(get(f'/nlrb-downloads/progress/{d["id"]}', tok))['data']
    rows = list(csv.DictReader(io.StringIO(get(d['filename'], tok))))
    if not rows or not set(HEAD) <= set(rows[0]) or len(rows) < 0.98 * d['total']:
        raise RuntimeError(f'{ym}: {len(rows)} rows of {d["total"]}, or the columns changed')
    out = {}
    for r in rows:
        if x := trim(r):
            o = out.setdefault(x['case'], x)
            o['claims'] = sorted({*o['claims'], *x['claims']})
    return [[x[c] for c in COLS] for _, x in sorted(out.items())], d['total']


def months(first, today):
    y, m = map(int, first.split('-'))
    while f'{y}-{m:02d}' <= today[:7]:
        yield f'{y}-{m:02d}'
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)


def main(argv):
    opt = lambda k, d: argv[argv.index(k) + 1] if k in argv else d  # noqa: E731
    out, end = argv[1], time.time() + float(opt('--hours', 8)) * 3600
    os.makedirs(out, exist_ok=True)
    path = lambda ym: os.path.join(out, ym + '.json.gz')  # noqa: E731
    every = list(months(opt('--first', '2021-01'), N.TODAY))
    have = {}
    for d in (opt('--base', None), out):
        for ym in every if d else ():
            if os.path.exists(p := os.path.join(d, ym + '.json.gz')):
                with gzip.open(p, 'rt', encoding='utf-8') as fh:
                    have[ym] = max(have.get(ym, ''), json.load(fh)['read'])
    todo = [ym for ym in reversed(every) if ym not in have or ym in every[-2:]] + sorted((ym for ym in have if ym not in every[-2:]), key=have.get)[:int(opt('--again', 0))]
    for ym in todo:
        if time.time() > end:
            N.log('out of time; the rest next run')
            break
        t = time.time()
        rows, total = month(ym)
        if rows is None:
            N.log(ym, 'nothing in it yet')
            continue
        with gzip.GzipFile(path(ym) + '.part', 'wb', mtime=0) as fh:
            fh.write(json.dumps({'read': N.TODAY, 'in_file': total, 'cols': COLS, 'rows': rows}, separators=(',', ':'), ensure_ascii=False).encode('utf-8'))
        os.replace(path(ym) + '.part', path(ym))
        N.log(ym, f'{total} cases in the file, {len(rows)} charges against employers, {sum(1 for r in rows if not r[1])} names withheld, {time.time() - t:.0f} s')


if __name__ == '__main__':
    main(sys.argv)
