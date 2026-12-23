"""Who EPA's records name behind a site: owners and operators (FRS) and formal enforcement cases (ICIS).

owners   EPA's Facility Registry (national_combined.zip, NATIONAL_ORGANIZATION_FILE.CSV): for each site, the organization an
         EPA or state program lists as owner, operator or parent company. Self-reported, sometimes old, and one site ID can
         cover several businesses, so the site always says "as reported to EPA". Only that one file is read out of the 1.4 GB
         download, and only the columns in KEEP: phone numbers, e-mails, addresses and tax numbers are never saved.
cases    EPA's case file (case_downloads.zip): every formal case EPA led, once, with the amounts for the whole case. A case can
         cover many sites and name many parties: never add it up per site or per party.

People: a party or owner is shown only if the name is plainly a company or a government body (company_name). Others are counted
for cases and left out for owners. Case titles are never shown, because many are a person's name ("In the matter of ...").
"""
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import os
import re
import sys
import time
import urllib.request
import zipfile
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import national as N  # noqa: E402
from engine import normalize as EN  # noqa: E402

FRS_URL = 'https://ordsext.epa.gov/FLA/www3/state_files/national_combined.zip'
FRS_PAGE = 'https://www.epa.gov/frs/epa-state-combined-csv-download-files'
MEMBER = 'NATIONAL_ORGANIZATION_FILE.CSV'
KEEP = ('REGISTRY_ID', 'PGM_SYS_ACRNM', 'AFFILIATION_TYPE', 'END_DATE', 'ORG_NAME')
ROLES = {'OWNER': 'O', 'OPERATOR': 'P', 'OWNER/OPERATOR': 'OP', 'PARENT COMPANY': 'C'}
OWN_COLS = ['frs', 'roles', 'name', 'program']
CASE_COLS = ['case', 'court', 'year', 'status', 'status_date', 'settled', 'outcome', 'federal', 'state_local', 'sep', 'cost', 'laws', 'frs', 'sites', 'parties', 'others']

FORM = re.compile(r'\b(inc|incorporated|corp|corporation|company|companies|co|llc|l\.l\.c|l l c|lc|pllc|ltd|limited|lp|l\.p|llp|lllp|plc|gmbh|'
                  r'bank|holdings?|partners|partnership|associates|group)\b', re.I)
FIRM = re.compile(r'\b(inc|incorporated|corp|corporation|company|co|llc|l\.l\.c|lc|ltd|limited|lp|llp|plc|bank)\b', re.I)
GOV = re.compile(r'\b((city|town|village|township|borough|parish|county|state|commonwealth|port|university) of|county|department|dept|authority|district|'
                 r'university|college|school|commission|municipal\w*|agency|bureau|tribe|tribal|united states|u\.?s\.? (army|navy|air force|coast guard|'
                 r'postal|forest|department|dept|government|bureau|epa)|army corps|air force|national guard)\b', re.I)
FAMILY = re.compile(r'\b(trust|trustees?|estate|family|heirs|et ?al|et ?ux)\b', re.I)
SPLIT = re.compile(r'\s*(?:[/;|]|\b(?:d[./ ]?b[./ ]?a|c[./]o|attn|attention|contact|aka|a/k/a|fka|f/k/a)\b[.:/]?)\s*', re.I)
CO_PERSON = re.compile(r'\bco[- ]?(owner|trustee|tenant|op(erator)?|executor)s?\b', re.I)
LAST_FIRST = re.compile(r"^[A-Z'\-]+, *(?!(?:inc|llc|l\.?l\.?c|ltd|lp|l\.p|corp|co|company|limited|incorporated)\b)[A-Z]+( [A-Z]\.?)?( |,|$)", re.I)


def company_name(raw):
    """_company until nothing changes, so a published name always passes its own rule."""
    s = _company(raw)
    for _ in range(5):
        t = _company(s) if s else None
        if t == s:
            return s
        s = t
    return None


def _company(raw):
    """The company or government name in a field, or None if what is there may be an individual. 'ACME INC/JANE DOE',
    'ACME INC C/O JANE DOE' and 'ACME INC, JANE DOE' -> 'ACME INC'; 'JANE DOE DBA DOE FARM' -> None."""
    s = re.sub(r'\s+', ' ', raw or '').strip(' ,;-').rstrip(' ,;-(')
    if not s or '@' in s or N.clean(s) != s:
        return None
    s = re.sub(r'\b([dc])\s*/\s*(b\s*/\s*a|o)\b', lambda m: 'dba' if m.group(1).lower() == 'd' else 'attn', s, flags=re.I)
    for part in SPLIT.split(s):
        part = part.strip(' ,;-').rstrip(' ,;-(')
        if len(part) < 4 or CO_PERSON.search(part) or LAST_FIRST.match(part) and not FIRM.search(part.split(',', 1)[1]):
            continue
        if FAMILY.search(part) and not FIRM.search(part):
            continue
        m = FORM.search(part)
        if m:
            tail = part[m.end():]
            t = re.match(r'\.?\s*(,|&|\band\b|-)\s*', tail, re.I)
            if t and not FORM.search(tail) and m.start() > 2:
                part = part[:m.end()]                       # what follows the company may be a person
            if EN.core_key(part):
                return part
        elif GOV.search(part):
            return part
    return None


# ------------------------------------------------------------------ owners ----
class Remote(io.RawIOBase):
    """A file on a web server that can be read from any position, so one file can be taken out of a large zip."""
    def __init__(self, url):
        self.url, self.pos = url, 0
        with urllib.request.urlopen(urllib.request.Request(url, method='HEAD', headers={'User-Agent': N.UA}), timeout=60) as r:
            self.size, self.modified = int(r.headers['Content-Length']), r.headers.get('Last-Modified')
            if r.headers.get('Accept-Ranges') != 'bytes':
                raise RuntimeError('the server does not serve parts of a file')

    def readable(self):
        return True

    seekable = readable

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        self.pos = off + (0, self.pos, self.size)[whence]
        return self.pos

    def readinto(self, b):
        n = min(len(b), self.size - self.pos)
        if n <= 0:
            return 0
        for i in range(5):
            try:
                q = urllib.request.Request(self.url, headers={'User-Agent': N.UA, 'Range': f'bytes={self.pos}-{self.pos + n - 1}'})
                with urllib.request.urlopen(q, timeout=180) as r:
                    if r.status != 206 or r.headers.get('Last-Modified') != self.modified:
                        raise RuntimeError('the file changed while it was being read')
                    d = r.read()
                if len(d) != n:
                    raise RuntimeError('short answer')
                b[:n] = d
                self.pos += n
                return n
            except Exception:
                if i == 4:
                    raise
                time.sleep(5 * (i + 1))


def _ended(s, today):
    """True if the affiliation's end date (dd-MON-yy or mm/dd/yyyy) has passed."""
    s = (s or '').strip()
    for fmt in ('%d-%b-%y', '%m/%d/%Y', '%Y-%m-%d'):
        try:
            return dt.datetime.strptime(s[:11].title() if '-' in s else s[:10], fmt).date().isoformat() < today
        except ValueError:
            continue
    return False


def extract(z, today=None):
    """Rows [frs, roles, name, program] from an open FRS zip, one per site and legal name, plus stats and the source file's SHA-256."""
    today = today or N.TODAY
    got, st, h = {}, defaultdict(int), hashlib.sha256()

    class Tee(io.RawIOBase):
        def readable(self):
            return True

        def readinto(self, b, raw=z.open(MEMBER)):
            d = raw.read(len(b))
            h.update(d)
            b[:len(d)] = d
            return len(d)
    rd = csv.reader(io.TextIOWrapper(io.BufferedReader(Tee(), 1 << 20), encoding='latin-1', newline=''))
    head = [x.strip().upper() for x in next(rd)]
    i_frs, i_pgm, i_aff, i_end, i_name = (head.index(k) for k in KEEP)
    memo = {}
    for r in rd:
        st['rows'] += 1
        role = ROLES.get(r[i_aff].strip().upper())
        raw = r[i_name]
        if not role or not raw.strip():
            continue
        if r[i_end].strip() and _ended(r[i_end], today):
            st['ended'] += 1
            continue
        if raw not in memo:
            nm = company_name(raw)
            memo[raw] = (nm, EN.legal_key(nm)) if nm else None
        if not memo[raw]:
            st['name_withheld'] += 1
            continue
        nm, key = memo[raw]
        x = got.setdefault((r[i_frs].strip(), key), [r[i_frs].strip(), set(), nm, r[i_pgm].strip()])
        x[1].update(role)
    st['kept'] = len(got)
    return [[a, ''.join(c for c in 'OPC' if c in b), n, p] for a, b, n, p in got.values()], dict(st), h.hexdigest()


def owners_download(cache, max_age_days=6):
    p = os.path.join(cache, 'frs_owners.json.gz')
    if not (os.path.exists(p) and time.time() - os.path.getmtime(p) < max_age_days * 86400):
        src = Remote(FRS_URL)
        with zipfile.ZipFile(io.BufferedReader(src, 16 << 20)) as z:
            rows, st, sha = extract(z)
        if len(rows) < 500000:
            raise ValueError(f'FRS owners: only {len(rows)} rows')
        with gzip.open(p + '.part', 'wt', encoding='utf-8', compresslevel=5) as f:
            json.dump({'rows': rows, 'stats': st, 'sha256': sha, 'modified': src.modified}, f, separators=(',', ':'), ensure_ascii=False)
        os.replace(p + '.part', p)
    with gzip.open(p, 'rt', encoding='utf-8') as f:
        d = json.load(f)
    return d['rows'], d['stats'], {
        'title': 'EPA Facility Registry Service: owners, operators and parent companies as reported to EPA programs', 'url': FRS_PAGE, 'api': FRS_URL,
        'file': MEMBER, 'sha256': d['sha256'], 'source_modified': d['modified'], 'raw_published': False,
        'pulled': dt.datetime.fromtimestamp(os.path.getmtime(p), dt.timezone.utc).isoformat(timespec='seconds')}


def owners(rows, listed):
    """{frs: [row in OWN_COLS order, ...]} for the sites the county pages list."""
    out = defaultdict(list)
    for r in rows:
        if r[0] in listed:
            out[r[0]].append(r)
    for v in out.values():
        v.sort(key=lambda r: (r[1], r[2]))
    return dict(out)


# ------------------------------------------------------------------- cases ----
def _money(v):
    v = N.num(v)
    return round(v) if v and v > 0 else None


def cases(path, frs_fips, today=None):
    """({county: [row in CASE_COLS order, ...]}, [[state, row], ...] for cases with no site in a county, stats)."""
    today = today or N.TODAY
    z = zipfile.ZipFile(path)

    def rows(name):
        with z.open(name) as h:
            yield from csv.DictReader(io.TextIOWrapper(h, encoding='latin-1', newline=''))
    pen = {r['CASE_NUMBER']: r for r in rows('CASE_PENALTIES.csv')}
    sites, party, others, settled, laws = defaultdict(set), defaultdict(dict), defaultdict(int), {}, defaultdict(set)
    for r in rows('CASE_FACILITIES.csv'):
        if (r.get('REGISTRY_ID') or '').strip():
            sites[r['CASE_NUMBER']].add(r['REGISTRY_ID'].strip())
    for r in rows('CASE_DEFENDANTS.csv'):
        raw = (r.get('DEFENDANT_NAME') or '').strip()
        if raw:
            nm = company_name(raw)
            if nm:
                party[r['CASE_NUMBER']].setdefault(EN.legal_key(nm), nm)
            else:
                others[r['CASE_NUMBER']] += 1
    for r in rows('CASE_ENFORCEMENT_CONCLUSIONS.csv'):
        d = N.iso(r.get('SETTLEMENT_ENTERED_DATE')) or N.iso(r.get('SETTLEMENT_LODGED_DATE'))
        if d and d > settled.get(r['CASE_NUMBER'], ''):
            settled[r['CASE_NUMBER']] = d
    for r in rows('CASE_LAW_SECTIONS.csv'):
        if (r.get('STATUTE_CODE') or '').strip():
            laws[r['CASE_NUMBER']].add(r['STATUTE_CODE'].strip())
    out, loose, st = defaultdict(list), [], defaultdict(int)
    for r in rows('CASE_ENFORCEMENTS.csv'):
        cn = (r.get('CASE_NUMBER') or '').strip()
        if not cn:
            continue
        p = pen.get(cn, {})
        fy = N.inum(r.get('FISCAL_YEAR'))
        text = lambda k: re.sub(r'\s+', ' ', r.get(k) or '').strip() or None  # noqa: E731
        row = [cn, 1 if (r.get('ACTIVITY_TYPE_DESC') or '').startswith('Judicial') else 0, fy if fy and 1970 <= fy <= int(today[:4]) + 1 else None,
               text('ACTIVITY_STATUS_DESC'), N.iso(r.get('ACTIVITY_STATUS_DATE')), settled.get(cn), text('ENF_OUTCOME_DESC'),
               _money(p.get('FED_PENALTY')), _money(p.get('ST_LCL_PENALTY')), _money(p.get('TOTAL_SEP')), _money(p.get('COMPLIANCE_ACTION_COST')),
               sorted(laws.get(cn, ())), [], len(sites.get(cn, ())), sorted(party.get(cn, {}).values()), others.get(cn, 0)]
        st['cases'] += 1
        st['with_company'] += bool(row[14])
        st['federal_penalties'] += row[7] or 0
        by = defaultdict(list)
        for f in sorted(sites.get(cn, ())):
            if f in frs_fips:
                by[frs_fips[f]].append(f)
        for f, ids in by.items():
            out[f].append(row[:12] + [ids] + row[13:])
        if not by:
            st['no_county'] += 1
            loose.append([(r.get('STATE_CODE') or '').strip() or None, row])
    for v in out.values():
        v.sort(key=lambda x: (x[2] or 0, x[4] or '', x[0]), reverse=True)
    return dict(out), loose, dict(st)


def drop_sites(rows, gone):
    """Take suppressed sites out of the case rows (their case stays: it is about the company, and other sites)."""
    i = CASE_COLS.index('frs')
    for r in rows:
        r[i] = [x for x in r[i] if x not in gone]
