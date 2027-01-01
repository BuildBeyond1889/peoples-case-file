"""The SEC's own lists of its cases, reduced to the companies named in them, last 10 years.

    python home/sec_cases.py        writes <PC folder>/publish/sec/cases.json.gz (run.py runs it after form_d.py)

Runs at home because the SEC turns GitHub's servers away. Two lists: litigation releases (cases in court) and administrative proceedings.
Most of the people in them are only in the list's names: a person is never written down here, and neither is a name that can't be told apart.
A 'relief defendant' holds money from a case without being accused of anything, so it is left out.
The first run reads every page back 10 years; later runs stop at the first page with nothing new. collector/seccases.py reads the result.
"""
import gzip, html, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'collector')]
import epa_owners as E  # noqa: E402

LISTS = {'L': '/enforcement-litigation/litigation-releases', 'A': '/enforcement-litigation/administrative-proceedings'}
COLS = ['kind', 'release', 'date', 'file', 'url', 'names']       # kind: L in court, A the SEC's own proceeding
YEARS, MOST = 10, 400
ALIAS = re.compile(r'[\s,]*\b(?:f/?k/?a|n/?k/?a|a/?k/?a|d/?b/?a|[afn]\.k\.a|d\.b\.a|formerly|now named|now known as|also known as|doing business as)\b.*?(?=,? and |;|, (?!(?:inc|llc|l\.l\.c|ltd|lp|l\.p|corp|co)\b)|$)', re.I)
ONE = {'Merrill Lynch, Pierce, Fenner & Smith': 'Merrill Lynch Pierce Fenner & Smith'}      # one firm, whose commas look like a list
TAG = re.compile(r'^(?:inc|llc|l\.l\.c|ltd|limited|lp|l\.p|llp|l\.l\.p|plc|corp|corporation|incorporated|co|n\.a|s\.a|s\.p\.a|ag|se|jr|sr|esq|cpa|ii|iii|iv)\.?$', re.I)
FULL = re.compile(r'\b(inc|incorporated|corp|corporation|company|co|llc|l\.l\.c|ltd|limited|lp|l\.p|llp|l\.l\.p|plc|bank|n\.a|s\.a|ag|se)\b\.?,?$', re.I)

# 'Acme Corp. Zed Mining Corp. Ace Ltd.': several companies with nothing between them
STUCK = re.compile(r'\b(?:inc|incorporated|corp|corporation|llc|l\.l\.c|ltd|lp|l\.p|plc)\b\.?,? (?=[A-Z0-9])(?!(?:inc|llc|ltd|limited|lp|l\.p|corp|co|company|plc|partnership|n\.a|trust|series|of)\b)', re.I)
GENERIC = re.compile(r'\b(?:the|and|of|bank|trust|company|co|inc|incorporated|corp|corporation|llc|ltd|limited|lp|llp|plc|partners|partnership|holdings?|group|associates)\b|[\W_]', re.I)

# not a party itself ('unknown traders in the securities of Acme'), the tail of a list run together, or a person's name ended by a full stop
NOT_ONE = re.compile(r'^(?:inc|corp|llc|ltd|co|as successor)\b|^(?:the )?estate\b|^(?:one or more|certain|unknown|john does?)\b|\b(?:securities|assets|shares|stock) of\b|(?-i:[a-z]{4,}\. [A-Z])', re.I)


def whole(s):
    """One company's full legal name, or None."""
    s = ALIAS.sub('', s).strip(' ,;')
    s = re.sub(r'^(?:and|the matter of|in the matter of)\s+', '', s, flags=re.I)
    if STUCK.search(s) or NOT_ONE.search(s) or not GENERIC.sub('', s):          # 'Bank, Jane G.' is a person
        return None
    return E.company_name(s) if FULL.search(s) and not re.search(r'\b(?:relief|defendants?|respondents?|et al)\b', s, re.I) else None


def names(text):
    """The companies in a list of parties. What can't be split with certainty is left out, never guessed."""
    s = re.sub(r'[\s\u200b\ufeff]+', ' ', html.unescape(text)).strip()
    s = ALIAS.sub('', re.sub(r'\((?!(?:usa?|u\.s\.a?\.?|uk|hk|ny|americas|houston)\) ?,? ?(?:inc|llc|l\.l|ltd|limited|lp|corp|co|n\.a|plc)\b)[^()]*\)', '', s, flags=re.I))
    s = re.sub(r' {2,}', ' ', s)
    for a, b in ONE.items():
        s = s.replace(a, b)
    if re.search(r'relief defendants', s, re.I):          # which ones it means can't be told
        return []
    out = []
    for part in re.split(r';', s):
        bits = []                                        # [text, how it was joined to the one before]
        for j, b in zip([''] + re.findall(r'(?i:,? and )|, ', part), re.split(r'(?i:,? and )|, ', part)):
            b = re.sub(r'^and ', '', b.strip())
            if not b:
                continue
            if bits and j == ', ' and (TAG.match(b) or re.match(r'relief defendant', b, re.I)) or bits and j.strip(' ,').lower() == 'and' and re.match(r'trust (?:co|company)\b', b, re.I) and re.search(r'bank$', bits[-1][0], re.I):
                bits[-1][0] += j + b
            else:
                bits.append([b, j])
        i = 0
        while i < len(bits):
            run, at = bits[i][0], i
            while not FULL.search(ALIAS.sub('', run).strip(' ,')) and i + 1 < len(bits) and not person(run) and not re.search(r'relief defendant', run, re.I):
                j, nxt = bits[i + 1][1], bits[i + 1][0]
                if not (j.lower() == ' and ' or j == ', ' and len(run.split()) == 1 and '&' in nxt and not E.ANY_FIRST.match(nxt)):       # 'Research and Trading, LLC', 'Stifel, Nicolaus & Company'
                    break
                i += 1
                run += j + nxt
            i += 1
            n = whole(run)
            if n and at and bits[at][1] == ', ' and len(bits[at - 1][0].split()) == 1:       # 'Doe, Jane Acme LLC': a person, last name first
                n = None
            # after 'Smith Research' or 'Merrill Lynch', which may be half a company's name, one more word is the other half of it
            if n and at and bits[at][1] and person(bits[at - 1][0]) and not E.ANY_FIRST.match(bits[at - 1][0]) and len(re.split(r'[ ,]', bits[at][0])) - len(FULL.findall(bits[at][0])) < 2 + (',' in bits[at][0]):
                n = None
            if n and n not in out:
                out.append(n)
    return out


def person(s):
    """A person's whole name, as far as it can be told: a known first name, or initials, and nothing a company would have."""
    s = re.sub(r',? (?:jr|sr|esq|cpa|ii|iii|iv)\.?$', '', s.strip(' ,'), flags=re.I)
    return bool(not E.STRONG.search(s) and len(s.split()) in (2, 3, 4) and not E.N.CO_WORDS.search(s) and not E.GOV.search(s) and not re.search(r'&|\d', s))


def rows(page, kind):
    """-> [(row, were there parties it couldn't name)]"""
    out = []
    for r in re.findall(r'<tr class="pr-list-page-row">(.*?)</tr>', page, re.S):
        d = re.search(r'<time datetime="(\d{4}-\d\d-\d\d)', r)
        w = re.search(r"release-view__respondents'>(.*?)</div>", r, re.S)
        sub = {k.strip(' :'): re.sub(r'<[^>]+>', '', v).strip() for k, v in re.findall(r'subfield_label">([^<]*)</span>\s*<span class="view-table_subfield_value">([^<]*)<', r)}
        if not d or not w or not sub.get('Release No.'):
            continue
        u = re.search(r"href='([^']+)'", w[1])
        u = html.unescape(u[1]) if u else ''
        u = 'https://www.sec.gov' + u if u.startswith('/') else u
        out.append([kind, html.unescape(sub['Release No.']), d[1], html.unescape(sub.get('File Number', '')) or None, u if u.startswith('https://www.sec.gov/') else None, names(re.sub(r'<[^>]+>', '', w[1]))])
    return out


def main():
    import sec_national as S
    path = os.path.join(S.OUT, 'cases.json.gz')
    first = f'{int(S.TODAY[:4]) - YEARS}-01-01'
    old = {}
    if os.path.exists(path):
        with gzip.open(path, 'rt', encoding='utf-8') as fh:
            d = json.load(fh)
        if d['cols'] == COLS:
            old = {(r[0], r[1]): r for r in d['rows'] if r[2] >= first}
    got, pages = dict(old), 0
    for kind, at in LISTS.items():
        for p in range(MOST):
            body, _ = S.fetch('https://www.sec.gov' + at + (f'?page={p}' if p else ''), cache=False)
            new = rows((body or b'').decode('utf-8', 'replace'), kind)
            if not new:
                raise SystemExit(f'SEC cases: page {p} of list {kind} has no rows; the last result stays')
            pages += 1
            fresh = [r for r in new if r[2] >= first]
            had = sum((kind, r[1]) in old for r in fresh)
            got.update({(kind, r[1]): r for r in fresh})
            if min(r[2] for r in new) < first or had == len(fresh):
                break
        else:
            raise SystemExit(f'SEC cases: list {kind} did not end; the last result stays')
    out = sorted(got.values(), key=lambda r: (r[2], r[0], r[1]))
    blob = json.dumps({'made': S.TODAY, 'from': first, 'cols': COLS, 'rows': out}, separators=(',', ':'), ensure_ascii=False).encode()
    with open(path + '.part', 'wb') as raw, gzip.GzipFile(fileobj=raw, mode='wb', mtime=0, filename='') as fh:
        fh.write(blob)
    os.replace(path + '.part', path)
    print(f'SEC cases: {len(out)} releases since {first}, {sum(bool(r[5]) for r in out)} with a company that can be named, {pages} pages read, {os.path.getsize(path):,} bytes')


if __name__ == '__main__':
    main()
