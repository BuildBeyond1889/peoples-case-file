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
SPLIT = re.compile(r'\s*(?:[/;|]|\b(?:d[./ ]?b[./ ]?a|c[./]o|attn|att|attention|contact|aka|a/k/a|fka|f/k/a)\b[.:/]?)\s*', re.I)
CO_PERSON = re.compile(r'\bco[- ]?(owner|trustee|tenant|op(erator)?|executor)s?\b', re.I)
LAST_FIRST = re.compile(r"^[A-Z'\-]+, *(?!(?:inc|llc|l\.?l\.?c|ltd|lp|l\.p|corp|co|company|limited|incorporated)\b)[A-Z]+( [A-Z]\.?)?( |,|$)", re.I)

# People inside a company's name: 'ACME INC (JANE DOE)', 'ACME INC JANE DOE', 'JANE DOE - ACME INC', 'JANE DOE PRESIDENT ACME INC'.
STRONG = re.compile(r'\b(inc|incorporated|corp|corporation|company|companies|co|llc|l\.l\.c|l l c|lc|pllc|ltd|limited|lp|l\.p|llp|l\.l\.p|lllp|plc|gmbh|bank|partnership)\b', re.I)
MORE_FORM = re.compile(r'[.,]*\s*(?:&\s*)?(?:inc|incorporated|corp|corporation|company|companies|co|llc|l\.l\.c|ltd|limited|lp|l\.p|llp|partner(?:ship)?s?|holdings?|group|bank)\b', re.I)
TAIL_OK = re.compile(r"[\s.,&#-]*(?:(?:n\.?a|national assoc\w*|national bank|u\.?s\.?a?|north america|international|[ivx]{1,4}|no|\d+)\b[\s.,#-]*)+$", re.I)
TAIL_OF = re.compile(r"\.?\s+of\s+(?:the\s+)?[a-z.']+(?:\s+[a-z.']+){0,2}(?=$|\s*[,(-])", re.I)
PAREN_OK = re.compile(r'\((?:\d+|the|(?:city|town|village|township|county|municipality|borough|parish|state) of)\)', re.I)
CO_GOV = re.compile(r"^[\s.,-]*(?:(?:\w+\s+){0,2})(comm\w*|co?mr\w*|brd|bd|board|schools?|sheriff\w*|dist|reg|eng\w*|of eng\w*|hwy|highway|road|rd|public|fire|hospital|landfill|"
                    r"sanitary|airport|sewer|water|utilit\w*|health|parks?|fiscal|court|dpw|util|auth\w*|gov\w*|jail|courthouse|bocc|garage)\b", re.I)
OFFICE = re.compile(r"\b(sheriff|commissioner)\W{0,3}s?\b(?=\s*$|\s+(dept|department|dep|office|of)\b)", re.I)
FIRST = ('james john robert michael william david richard joseph thomas charles christopher daniel matthew anthony mark donald steven paul andrew kenneth kevin '
         'brian george edward ronald timothy jason jeffrey ryan jacob gary nicholas eric jonathan stephen larry justin scott brandon frank raymond gregory '
         'samuel patrick jack dennis jerry mary patricia jennifer linda elizabeth barbara susan jessica sarah karen nancy lisa margaret betty sandra ashley '
         'kimberly emily donna michelle carol amanda melissa deborah stephanie rebecca laura sharon cynthia kathleen amy shirley angela helen anna brenda pamela '
         'nicole bob bill jim joe tom mike steve dave dan ron don ken chuck fred harold carl arthur walter roger ralph eugene louis phillip bobby johnny ').strip().replace(' ', '|')
FIRST_LAST = re.compile(r"[\s,-]+(?:" + FIRST + r")(?: [a-z]\.?)? [a-z'-]{3,}$", re.I)            # at the end of a government's name
FIRST_HEAD = re.compile(r"(?:" + FIRST + r")(?: [a-z]\.?)? [a-z'-]{3,}$", re.I)
CREDENTIAL = re.compile(r'^[\W_]*(d\W?d\W?s|d\W?m\W?d|m\W?d|d\W?c|d\W?o|d\W?v\W?m|p\W?e|p\W?a|p\W?c|jr|sr|i+)\b', re.I)
HONOR = re.compile(r'(^|[\s,(-])(mr|mrs|ms|miss|messrs)\b', re.I)
ROLE = re.compile(r'\b(agents?|president|vice[- ]pres\w*|pres|c\.?e\.?o|c\.?f\.?o|manager|mgr|officer|director|chairman|receiver|attorney|esq|individual(ly)?|deceased|proprietor|'
                  r'commissioner|mayor|sheriff|superintendent|supervisor|administrator|executor|guardian (of|for)|widow|husband|wife|(property|prop|land|sole|co)[- ]owners?$)\b', re.I)
STATE = re.compile(r'^(alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|georgia|hawaii|idaho|illinois|indiana|iowa|kansas|kentucky|louisiana|maine|'
                   r'maryland|massachusetts|michigan|minnesota|mississippi|missouri|montana|nebraska|nevada|new \w+|north \w+|south \w+|west \w+|east \w+|ohio|oklahoma|oregon|pennsylvania|'
                   r'rhode island|tennessee|texas|utah|vermont|virginia|washington|wisconsin|wyoming|puerto rico)$', re.I)


POWER = re.compile(r'\b(energy|power|solar|renewables?|generat\w*|electric\w*|cogen\w*|wind|hydro\w*|storage|utilit\w+|light|biomass|geothermal|coop\w*)\b', re.I)
ANY_FIRST = re.compile(r'\b(?:' + FIRST + r'|jane|alice|anne|ann|ruth|rose|judy|judith|joan|joyce|martha|marie|julie|heather|diane|christine|catherine|teresa|theresa|gloria|evelyn|cheryl|megan|andrea|jacqueline|hannah|'
                       r'peter|henry|douglas|roy|philip|alan|allen|albert|willie|randy|howard|vincent|russell|bruce|keith|craig|todd|jesse|greg|larry|leo|leroy|clarence|earl|ernest|stanley|leonard|nathan|kyle|ethan|adam|aaron|ben|benjamin|jose|juan|luis|carlos|maria|sam|tim|terry|wayne|glenn?|dale|doug)\b', re.I)


# 'JANE DOE AND ACME LLC' is a person and a company, not one name. 'JAMES SMITH AND SONS INC' is one.
PERSON_AND = re.compile(r"^(?=" + ANY_FIRST.pattern + r")([a-z]+ (?:[a-z][\w'.-]*\.? )?[a-z][\w'-]+),? (?:and|&) (?!(?:sons?|bros|brothers|daughters?|associates?|assoc|company|co|partners|family)\b)", re.I)


def power_name(s):
    """A name with a power-industry word and no first name in it (collector/plants.py asks for 100 megawatts as well)."""
    return bool(s and N.clean(s) == s and '@' not in s and POWER.search(s) and not ANY_FIRST.search(s) and not HONOR.search(s) and not FAMILY.search(s))


PIPE = re.compile(r'\b(pipe\s?lines?|gas|natural|oil|petroleum|petro\w*|energy|power|transmission|midstream|terminals?|lng|storage|chemicals?|refin\w+|utilit\w+|city of|town of|county|municipal|district|'
                  r'dept|department|authority|commission|transportation|gathering|resources|propane|electric|exploration|production|operating|crude|apartments|logistics|offshore)\b', re.I)


def pipe_name(s):
    """The same for pipeline operators (collector/pipelines.py). Every name this lets through in the 2026 files was read by hand."""
    return bool(s and N.clean(s) == s and '@' not in s and PIPE.search(s) and not ANY_FIRST.search(s) and not HONOR.search(s) and not FAMILY.search(s))


RAIL = re.compile(r'\b(rail\w*|r[wr]y?|railnet|terminal|transit|switch\w*|trolley|intermodal|scenic|lines?|central|southern|western|eastern|northern|amtrak|brightline|council|center|facility|authority|commission|transportation|'
                  r'service|express|yard|cement|polymers|branch|state|bald eagle|valley|north america|kansas city|chevron|site)\b', re.I)


def rail_name(s):
    """The same for railroads (collector/rail.py): everyone who files these forms runs a railroad. Every name this lets through in the 2026 files was read by hand."""
    return bool(s and N.clean(s) == s and '@' not in s and RAIL.search(s) and not HONOR.search(s) and not FAMILY.search(s))


PLACE = re.compile(r'\b(new|north|south|east|west|coast|park|water|valley|city|region\w*|area|bay|lake|river|rouge|division|div)\b', re.I)


def _maybe_person(s):
    """Two to four plain words with nothing a business or a government would have in its name."""
    w = s.replace(',', ' ').split()
    return 2 <= len(w) <= 4 and all(re.fullmatch(r"[A-Za-z][A-Za-z.'\u2019-]*", x) for x in w) and not (FORM.search(s) or GOV.search(s) or N.CO_WORDS.search(s) or STATE.match(s.strip()))


def _no_people(s):
    """The company's own name without what stands around it that could be a person's; None when that can't be told apart."""
    def paren(m):
        if PAREN_OK.fullmatch(m.group(0)):
            return m.group(0)
        if not STRONG.search(s[m.end():]):
            return ' '
        # inside the name, as in 'LIBERTY UTILITIES (PARK WATER) CORP', it is part of it: leaving it out would name another company
        return '\0' if _maybe_person(m.group(0).strip('() ')) and not FORM.search(m.group(0)) and not PLACE.search(m.group(0)) else m.group(0)
    s = re.sub(r'\([^()]*\)?', paren, s)
    if '\0' in s:
        return None
    s = re.sub(r'\s+', ' ', re.sub(r'(?<=[a-z.])\s+-(?=[a-z])|(?<=[a-z.])-\s+(?=[a-z])', ' - ', s, flags=re.I)).strip(' ,;-').rstrip(' ,;-(' + ('' if s.count('(') == s.count(')') else ')'))
    ms = list(STRONG.finditer(s))
    if ms:
        end = ms[-1].end()
        while (m := MORE_FORM.match(s, end)):
            end = m.end()
        tail = s[end:]
        if tail.strip(' .,') and ms[-1].start() > 2 and not TAIL_OK.match(tail) and not GOV.search(tail) \
                and not (re.fullmatch(r'co|corp|company', ms[-1].group(1), re.I) and CO_GOV.match(tail)):
            m = TAIL_OF.match(tail)
            s = s[:end + m.end()] if m else s[:end] + ('.' if tail[:1] == '.' else '')
    elif (ms := list(FORM.finditer(s))) and ms[-1].start() > 2 and _maybe_person(s[ms[-1].end():]):
        s = s[:ms[-1].end()]
    elif not ms:                                       # a government: what follows a dash or comma may be who signed for it
        m = re.match(r'(.*?)(?: - |, )([^,]*)$', s)
        if m and GOV.search(m.group(1)) and _maybe_person(m.group(2)):
            s = m.group(1)
        m = FIRST_LAST.search(s)
        if m and len(s[:m.start()].split()) > 2 and GOV.search(s[:m.start()]) and not GOV.search(m.group(0)):
            s = s[:m.start()]
    m = FIRST_LAST.search(s)
    if m and re.match(r'\s*[-,]', m.group(0)) and not (STRONG.search(m.group(0)) or GOV.search(m.group(0))):      # '... - JANE DOE'
        s = s[:m.start()]
    elif m and STRONG.match(s) and len(STRONG.findall(s)) == 1:                # 'CORP JANE DOE'
        return None
    if re.fullmatch(r'(?:' + FIRST + r') (?:[a-z]\.? )?(?:bank|bureau|state|college|company)', s, re.I):
        return None                                      # 'JANE BANK': more likely a surname
    if (m := PERSON_AND.match(s)) and _maybe_person(m.group(1)):
        return None
    if HONOR.match(s) or re.search(r'[\s,(-](mr|mrs|ms|miss)\. ', s, re.I) or ROLE.search(OFFICE.sub('', s) if GOV.search(s) or re.search(r'\bco\b', s, re.I) else s):
        return None
    head, sep, rest = s.partition(' - ')
    if sep and _maybe_person(head):
        return None
    head, sep, rest = s.partition(',')
    nxt = rest.split(',')[0].split()
    if sep and _maybe_person(head) and len(nxt) > 1 and nxt[-1].lower() != 'of' and re.sub(r'[\W\d_]', '', STRONG.sub('', ' '.join(nxt))):
        return None
    if sep and FIRST_HEAD.match(head) and rest.count(',') and STRONG.search(rest) and not CREDENTIAL.match(rest) and not STRONG.search(' '.join(nxt)):
        return None
    return s.strip(' ,;-')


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
        elif not GOV.search(part):
            continue
        part = _no_people(part)
        if part and (GOV.search(part) or FORM.search(part) and EN.core_key(part)):
            return part
    return None


# ------------------------------------------------------------------ owners ----
KEEP_DAYS = 45      # how old the last good copy may be when a new one can't be read
WAIT = 10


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
        for i in range(6):
            try:
                q = urllib.request.Request(self.url, headers={'User-Agent': N.UA, 'Range': f'bytes={self.pos}-{self.pos + n - 1}'})
                with urllib.request.urlopen(q, timeout=180) as r:
                    if r.status != 206 or r.headers.get('Last-Modified') != self.modified:
                        raise RuntimeError(f"not the part asked for (status {r.status}, file dated {r.headers.get('Last-Modified')}, was {self.modified})")
                    d = r.read()
                if len(d) != n:
                    raise RuntimeError('short answer')
                b[:n] = d
                self.pos += n
                return n
            except Exception:
                if i == 5:
                    raise
                time.sleep(WAIT * 2 ** i)               # 10 s, then up to 160 s: EPA's servers have short outages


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
        try:
            src = Remote(FRS_URL)
            with zipfile.ZipFile(io.BufferedReader(src, 16 << 20)) as z:
                rows, st, sha = extract(z)
            if len(rows) < 500000:
                raise ValueError(f'FRS owners: only {len(rows)} rows')
            with gzip.open(p + '.part', 'wt', encoding='utf-8', compresslevel=5) as f:
                json.dump({'rows': rows, 'stats': st, 'sha256': sha, 'modified': src.modified}, f, separators=(',', ':'), ensure_ascii=False)
            os.replace(p + '.part', p)
        except Exception as e:                           # the last good copy, with its own date, beats no owners at all
            if not os.path.exists(p) or time.time() - os.path.getmtime(p) > KEEP_DAYS * 86400:
                raise
            N.log('EPA owners: using the copy from', dt.date.fromtimestamp(os.path.getmtime(p)).isoformat(), 'because a new one could not be read:', repr(e))
    with gzip.open(p, 'rt', encoding='utf-8') as f:
        d = json.load(f)
    return d['rows'], d['stats'], {
        'title': 'EPA Facility Registry Service: owners, operators and parent companies as reported to EPA programs', 'url': FRS_PAGE, 'api': FRS_URL,
        'file': MEMBER, 'sha256': d['sha256'], 'source_modified': d['modified'], 'raw_published': False,
        'pulled': dt.datetime.fromtimestamp(os.path.getmtime(p), dt.timezone.utc).isoformat(timespec='seconds')}


def owners(rows, listed):
    """{frs: [row in OWN_COLS order, ...]} for the sites the county pages list. The name rule runs again here, because the rows
    may come from a cache written under an older one."""
    out, memo, at = defaultdict(list), {}, {}
    for frs, roles, name, prog in rows:
        if frs not in listed:
            continue
        if name not in memo:
            memo[name] = company_name(name)
        nm = memo[name]
        if not nm:
            continue
        k = (frs, EN.legal_key(nm))
        if k in at:                                    # two spellings that are now one name
            at[k][1] = ''.join(c for c in 'OPC' if c in at[k][1] + roles)
        else:
            at[k] = [frs, roles, nm, prog]
            out[frs].append(at[k])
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
