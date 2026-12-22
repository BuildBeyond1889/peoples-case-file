"""Phase C, step 4c: federal lobbying reports (Lobbying Disclosure Act, LD-2), from the official LDA API (lda.gov, run by
the Senate Office of Public Records and the House Clerk).

Keeps one compact row per quarterly report that had activity: who filed it (the lobbying firm, or the company itself
when it lobbies in-house), the client, the client's state, the amount reported (income for a firm, expenses for an
in-house filer), the period, the general issue codes and the link to the filing. It does NOT keep lobbyists' names,
contact names, phone numbers or addresses.

    python collector/lda.py <cache> [--years 2024 2025 2026] [--since YYYY-MM-DD] [--max-minutes N]

Rows go to <cache>/lda/filings-<year>.jsonl (one JSON list per line; the newest copy of a filing wins on load).
Without an API key the API allows 15 requests a minute (25 filings each), so a full three-year pull takes about
12 hours; --since only fetches filings posted after a date (the weekly update). Set LDA_API_KEY for 120 a minute.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

API = 'https://lda.gov/api/v1/filings/'
# Reports with activity: quarterly reports, their amendments, terminations and termination amendments.
# The "...Y" types are "no activity" (nothing to report) and are skipped.
TYPES = [p + s for p in '1234' for s in ('A', 'T', '@')] + ['Q1', 'Q2', 'Q3', 'Q4']
COLS = ['uuid', 'type', 'year', 'period', 'posted', 'reg_id', 'registrant', 'client_id', 'client', 'client_state',
        'client_ppb_state', 'self', 'income', 'expenses', 'issues', 'url']


def _get(url, key=None, tries=8):
    h = {'User-Agent': 'peoples-case-file (public-records research)', 'Accept': 'application/json'}
    if key:
        h['Authorization'] = 'Token ' + key
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=120) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                body = e.read().decode('utf-8', 'replace')
                m = re.search(r'available in (\d+) second', body)
                wait = int(e.headers.get('Retry-After') or (m.group(1) if m else 60))
                print(f'  throttled; waiting {wait}s', flush=True)
                time.sleep(min(wait, 3600) + 2)
                continue
            if e.code >= 500 and i < tries - 1:
                time.sleep(30 * (i + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if i == tries - 1:
                raise
            time.sleep(30 * (i + 1))


def compact(f):
    c = f.get('client') or {}
    reg = f.get('registrant') or {}
    issues = sorted({a.get('general_issue_code') for a in f.get('lobbying_activities') or [] if a.get('general_issue_code')})
    num = lambda v: float(v) if v not in (None, '') else None  # noqa: E731
    return [f.get('filing_uuid'), f.get('filing_type'), f.get('filing_year'), f.get('filing_period'),
            (f.get('dt_posted') or '')[:10], reg.get('id'), reg.get('name'), c.get('id'), c.get('name'), c.get('state'),
            c.get('ppb_state'), bool(c.get('client_self_select')), num(f.get('income')), num(f.get('expenses')), issues,
            f.get('filing_document_url')]


def issue_names():
    try:
        return {x['value']: x['name'] for x in _get('https://lda.gov/api/v1/constants/filing/lobbyingactivityissues/', tries=2)}
    except Exception:
        return {}


def complete(cache, years):
    """True when the three-year pull has finished for these years (so a blank means no reports, not not-yet-fetched)."""
    p = os.path.join(cache, 'lda', 'progress.json')
    prog = json.load(open(p)) if os.path.exists(p) else {}
    return all(prog.get(f'{y}-{t}') == 'done' for y in years for t in TYPES)


def fetch(cache, years, since=None, key=None, pause=None, max_minutes=None):
    d = os.path.join(cache, 'lda')
    os.makedirs(d, exist_ok=True)
    key = key or os.environ.get('LDA_API_KEY') or None
    pause = pause if pause is not None else (0.55 if key else 4.2)
    prog_f = os.path.join(d, 'progress.json')
    prog = json.load(open(prog_f)) if os.path.exists(prog_f) and not since else {}
    n = 0
    stop = time.time() + max_minutes * 60 if max_minutes else None
    for y in years:
        out = open(os.path.join(d, f'filings-{y}.jsonl'), 'a', encoding='utf-8')
        for t in TYPES:
            tag = f'{y}-{t}'
            if prog.get(tag) == 'done':
                continue
            page = prog.get(tag, 1)
            q = f'{API}?filing_year={y}&filing_type={t}&page_size=25&ordering=dt_posted'
            if since:
                q += f'&filing_dt_posted_after={since}'
            while True:
                d_ = _get(f'{q}&page={page}', key)
                for f in d_.get('results') or []:
                    out.write(json.dumps(compact(f), separators=(',', ':')) + '\n')
                    n += 1
                out.flush()
                if page == 1 or page % 40 == 0:
                    print(f'{tag}: page {page} of {-(-(d_.get("count") or 0) // 25)} ({n} rows this run)', flush=True)
                time.sleep(pause)
                if not d_.get('next'):
                    break
                if stop and time.time() > stop:
                    print('time limit reached; resumes next run', flush=True)
                    out.close()
                    return n
                page += 1
                if not since:
                    prog[tag] = page
                    json.dump(prog, open(prog_f, 'w'))
            if not since:
                prog[tag] = 'done'
                json.dump(prog, open(prog_f, 'w'))
        out.close()
    return n


def _person(name):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import national
    return national.is_person(name)


# Some registrants are people filing under their own name. Firms are named on the site; people are not.
FIRM_WORDS = re.compile(r"(?i)&|\b(pllc|p\.?c\.?|p\.?a\.?|law|legal|attorneys?|strateg\w*|consult\w*|advis\w*|advoca\w*|affairs|public|policy|polic\w*|"
                        r"government\w*|relations|solutions|communications|associations?|council|institute|university|federation|counsel|"
                        r"firm|office|network|alliance|society|foundation|league|coalition|center)\b")
UNNAMED = 'name not shown (may be an individual; see the report)'
_CONTACT = re.compile(r'\S+@\S+|\(?\d{3}\)?[\s.-]\d{3}[.-]\d{4}')


def registrant_name(name):
    return name if name and (FIRM_WORDS.search(name) or not _person(name)) else UNNAMED


def _key(name):
    """The name as money.link compares it: legal form kept, "and affiliated corporations" left off."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import money
    return money.EN.legal_key(money.AFFILIATES.sub('', name or ''))


def site_companies(nat):
    """Legal names of the companies already on the site (mine controllers and operators, toxic-release parent
    companies), minus any name that is also an individual's in the mine records."""
    cols = json.load(open(os.path.join(nat, 'meta.json'), encoding='utf-8'))['cols']
    M, T = ({c: i for i, c in enumerate(cols[k])} for k in ('mines', 'tri'))
    companies, people, parents = set(), set(), set()
    d = os.path.join(nat, 'c')
    for f in sorted(os.listdir(d)):
        with open(os.path.join(d, f), encoding='utf-8') as fh:
            c = json.load(fh)
        for x in c.get('mines') or []:
            for k in ('controller', 'operator'):
                (people if x[M[k + '_person']] else companies).add(x[M[k]])
        parents.update(x[T['parent']] for x in c.get('tri') or [])
    people = {_key(n) for n in people if n}
    # A report may leave off the "Inc" or "Corp": also toxic-release parent companies without it (money.match_short).
    import money
    short = {money.stem(_key(n)) for n in parents if n}
    companies = ({_key(n) for n in companies | parents if n} | {k for k in short if not money.GOVERNMENT.search(k)}) - people - {''}
    if not companies:                      # never thin the stored rows because the county files were missing
        raise SystemExit(f'no company names found in {nat}')
    return companies


def prune(cache, companies=()):
    """Rewrite the stored rows without clients that look like private individuals (we only match companies) and
    without duplicate copies of a filing. A client with no company word in its name ("Abbott Laboratories") is kept only
    when it is the legal name of a company already on the site (`companies`, from site_companies).
    Run before the copy is uploaded."""
    d = os.path.join(cache, 'lda')
    dropped = 0
    for f in sorted(os.listdir(d)):
        if not (f.startswith('filings-') and f.endswith('.jsonl')):
            continue
        p = os.path.join(d, f)
        rows = {}
        for line in open(p, encoding='utf-8'):
            r = json.loads(line)
            if _person(r[8]) and _key(r[8]) not in companies:
                dropped += 1
                continue
            r[8] = _CONTACT.sub('', r[8]).strip()
            if not r[COLS.index('self')]:
                r[6] = registrant_name(r[6])
            rows[r[0]] = r
        with open(p + '.tmp', 'w', encoding='utf-8') as fh:
            for r in rows.values():
                fh.write(json.dumps(r, separators=(',', ':')) + '\n')
        os.replace(p + '.tmp', p)
    return dropped


def load(cache, years):
    """Newest copy of each filing, then the latest report per (registrant, client, year, quarter): an amendment
    replaces the report it amends. Returns a list of dicts (COLS)."""
    rows = {}
    for y in years:
        p = os.path.join(cache, 'lda', f'filings-{y}.jsonl')
        if not os.path.exists(p):
            continue
        for line in open(p, encoding='utf-8'):
            r = dict(zip(COLS, json.loads(line)))
            if r['uuid']:
                rows[r['uuid']] = r
    best = {}
    for r in rows.values():
        k = (r['reg_id'], r['client_id'], r['year'], r['period'])
        if k not in best or r['posted'] > best[k]['posted']:
            best[k] = r
    return list(best.values())


if __name__ == '__main__':
    a = sys.argv[1:]
    cache = a[0]
    years = []
    for x in (a[a.index('--years') + 1:] if '--years' in a else []):
        if not x.isdigit():
            break
        years.append(int(x))
    years = years or [2024, 2025, 2026]
    since = a[a.index('--since') + 1] if '--since' in a else None
    if '--prune' in a:
        print('rows dropped (individual clients):', prune(cache, site_companies(a[a.index('--site') + 1]) if '--site' in a else ()))
        sys.exit(0)
    mm = float(a[a.index('--max-minutes') + 1]) if '--max-minutes' in a else None
    print('rows fetched:', fetch(cache, years, since, max_minutes=mm), '| complete:', complete(cache, years))
