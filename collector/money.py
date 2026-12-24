"""Phase C, step 4: follow the money for each company page - federal awards (USAspending), the company's political
action committee (FEC) and federal lobbying (LDA reports).

Inputs (all public, all official):
  USAspending.gov award data archive: every federal contract and assistance transaction (grants, loans, direct
      payments, insurance) by fiscal year, with the recipient's legal name, UEI, state and SAM.gov parent.
  FEC bulk files: committee master (cm, the PAC's connected organization), PAC summaries (webk), committee
      contributions to candidates (pas2), candidate master (cn).
  LDA reports (collector/lda.py): quarterly lobbying reports, client, registrant, amount, issues.

Rules (the engine's, tpc-match-1.0, same as corporate.py):
  - A record is tied to a page only by the same legal name (legal form kept) as one of the page's names, plus the
    record putting the company in a state the page is tied to (its mines or facilities, or SEC/GLEIF), and only if
    that record matches pages of one company only. A company can have several registrations under its legal name in
    one state (SAM UEIs, LDA client IDs that are per lobbying firm, a federal and a non-federal PAC): all are shown.
  - One looser step, lobbying only (approved Dec 21 2026): a client named without any legal form ("General Dynamics")
    is tied to the one company in a shared state whose legal name is that name plus a form ("General Dynamics Corp").
    Governments and tribes are left out, a name that could be a person's is only compared with toxic-release parent
    companies, and the page says the report left the form off.
  - SAM.gov's parent link (USAspending recipient_parent_uei) is an official ID link: recipients that name a matched
    UEI as their parent are listed as such ("SAM.gov names it as parent"), never merged into the page.
  - No individuals: assistance to individuals, lobbyists' names, PAC treasurers and individual donors are not read.
"""
import re
import csv
import gzip
import io
import json
import os
import sys
import urllib.request
import zipfile
from collections import Counter, defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from engine import normalize as EN  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from corporate import state_of  # noqa: E402

csv.field_size_limit(1 << 30)
USAS_LIST = 'https://api.usaspending.gov/api/v2/bulk_download/list_monthly_files/'
USAS_AWARD = 'https://www.usaspending.gov/award/'
FEC_BULK = 'https://www.fec.gov/files/bulk-downloads/{y}/{f}{yy}.zip'
FEC_CMTE = 'https://www.fec.gov/data/committee/'
FEC_CAND = 'https://www.fec.gov/data/candidate/'
LOANS = {'07', '08'}
INSURANCE = {'09'}
CONTACT = __import__('re').compile(r'(?i)@|\bPOC\b|CONTACT|E-?MAIL|PHONE|\bTEL\b|\bACCT\b|\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}|\b(?:MR|MS|MRS)\.')
UA = {'User-Agent': 'peoples-case-file (public-records research)'}
import lda as LDA  # noqa: E402


def log(*a):
    print(*a, flush=True)


def _post(url, body):
    req = urllib.request.Request(url, json.dumps(body).encode(), dict(UA, **{'Content-Type': 'application/json'}))
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def _download(url, path):
    if os.path.exists(path) and os.path.getsize(path):
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.part'
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600) as r, open(tmp, 'wb') as fh:
        while True:
            b = r.read(1 << 22)
            if not b:
                break
            fh.write(b)
    os.replace(tmp, path)
    return path


def fiscal_years(today=None):
    """The current federal fiscal year (Oct-Sep) and the two before it."""
    import datetime as dt
    t = today or dt.date.today()
    fy = t.year + (1 if t.month >= 10 else 0)
    return [fy - 2, fy - 1, fy]


# ------------------------------------------------------------ USAspending ----
def usas_files(fys):
    out = {}
    for fy in fys:
        for t in ('contracts', 'assistance'):
            for f in _post(USAS_LIST, {'agency': 'all', 'fiscal_year': fy, 'type': t})['monthly_files']:
                if f.get('fiscal_year') == fy:
                    out[(fy, t)] = f
    return out


COLS_NEED = ['recipient_uei', 'recipient_name', 'recipient_parent_name', 'recipient_parent_uei', 'recipient_state_code',
             'federal_action_obligation', 'contract_award_unique_key', 'assistance_award_unique_key', 'business_types_code',
             'assistance_type_code', 'face_value_of_loan', 'awarding_agency_name', 'usaspending_permalink',
             'prime_award_base_transaction_description', 'transaction_description', 'award_id_piid', 'award_id_fain', 'award_id_uri']


def _rows(zpath):
    """Rows as tuples of COLS_NEED (missing columns are ''), across the archive's CSV parts."""
    z = zipfile.ZipFile(zpath)
    for n in sorted(z.namelist()):
        if n.lower().endswith('.csv'):
            with z.open(n) as fh:
                rd = csv.reader(io.TextIOWrapper(fh, encoding='utf-8', errors='replace', newline=''))
                head = next(rd)
                ix = [head.index(c) if c in head else None for c in COLS_NEED]
                for r in rd:
                    yield tuple(r[i] if i is not None and i < len(r) else '' for i in ix)


def usas_aggregate(zpath, kind):
    """One record per recipient UEI for one fiscal-year file: legal name, SAM parent, state, net obligations, awards,
    top agencies, top awards. Individuals (assistance business type P) are skipped."""
    (UEI, NAME, PNAME, PUEI, ST, AMT, CKEY, AKEY, BT, AT, FACE, AG, LINK, D1, D2, PIID, FAIN, URI) = range(len(COLS_NEED))
    K = CKEY if kind == 'contracts' else AKEY
    rec = {}
    award_amt = defaultdict(float)
    award_info = {}
    agency = defaultdict(Counter)
    n = 0
    for r in _rows(zpath):
        n += 1
        uei = r[UEI].strip()
        if not uei:
            continue
        if kind == 'assistance' and 'P' in r[BT].upper().split(','):
            continue
        try:
            amt = float(r[AMT] or 0)
        except ValueError:
            amt = 0.0
        e = rec.get(uei)
        if e is None:
            e = rec[uei] = {'name': r[NAME], 'parent': r[PNAME] or None, 'parent_uei': r[PUEI] or None, 'state': r[ST] or None,
                            'amt': 0.0, 'awards': set(), 'loan_face': 0.0}
        e['amt'] += amt
        ak = r[K]
        e['awards'].add(ak)
        if kind == 'assistance' and r[AT] in LOANS:
            try:
                e['loan_face'] += float(r[FACE] or 0)
            except ValueError:
                pass
        agency[uei][r[AG] or '?'] += amt
        award_amt[(uei, ak)] += amt
        if (uei, ak) not in award_info:
            award_info[(uei, ak)] = (r[LINK] or None, r[AG], (r[D1] or r[D2])[:160], r[PIID] or r[FAIN] or r[URI])
        if n % 2000000 == 0:
            log(f'  {os.path.basename(zpath)}: {n:,} rows')
    top = defaultdict(list)
    for (uei, ak), amt in award_amt.items():
        top[uei].append((amt, ak))
    out = {}
    for uei, e in rec.items():
        aw = sorted(top[uei], reverse=True)[:3]
        out[uei] = [e['name'], e['parent'], e['parent_uei'], e['state'], round(e['amt'], 2), len(e['awards']),
                    round(e['loan_face'], 2),
                    [[a, round(v, 2)] for a, v in agency[uei].most_common(4)],
                    [[round(v, 2)] + list(award_info[(uei, ak)]) for v, ak in aw if v > 0]]
    log(f'  {os.path.basename(zpath)}: {n:,} rows, {len(out):,} recipients')
    return out


USAS_COLS = ['name', 'parent', 'parent_uei', 'state', 'amt', 'awards', 'loan_face', 'agencies', 'top']


def usas_load(cache, fys=None, keep_zip=False):
    """{(fy, kind): {'meta': file info, 'rec': {uei: row}}}. Each archive is read once; the summary is kept in
    <cache>/usas/agg-<file name>.json.gz until USAspending publishes a newer file."""
    if fys:
        files = usas_files(fys)
    else:                            # the three latest fiscal years USAspending has a full-year file for
        cur = fiscal_years()[-1]
        files = usas_files(range(cur - 3, cur + 1))
        keep = sorted({fy for fy, kind in files if (fy, 'contracts') in files and (fy, 'assistance') in files})[-3:]
        files = {k: v for k, v in files.items() if k[0] in keep}
    d = os.path.join(cache, 'usas')
    os.makedirs(d, exist_ok=True)
    out = {}
    for (fy, kind), f in sorted(files.items()):
        agg = os.path.join(d, 'agg-' + f['file_name'].replace('.zip', '.json.gz'))
        if os.path.exists(agg):
            rec = json.load(gzip.open(agg, 'rt', encoding='utf-8'))
        else:
            zp = _download(f['url'], os.path.join(d, f['file_name']))
            log('USAspending', fy, kind, f['file_name'])
            rec = usas_aggregate(zp, kind)
            with gzip.open(agg + '.part', 'wt', encoding='utf-8') as fh:
                json.dump(rec, fh, separators=(',', ':'))
            os.replace(agg + '.part', agg)
            if not keep_zip:
                os.remove(zp)
        out[(fy, kind)] = {'meta': f, 'rec': rec}
    used = {'agg-' + v['meta']['file_name'].replace('.zip', '.json.gz') for v in out.values()}
    for x in os.listdir(d):                      # summaries of superseded files
        if x.startswith('agg-') and x not in used:
            os.remove(os.path.join(d, x))
    return out


# -------------------------------------------------------------------- FEC ----
def _fec_rows(zpath):
    z = zipfile.ZipFile(zpath)
    with z.open(z.namelist()[0]) as fh:
        for line in io.TextIOWrapper(fh, encoding='latin-1', newline=''):
            yield line.rstrip('\r\n').split('|')


def fec_load(cache, cycles=(2024, 2026)):
    """Company PACs (a corporation's connected political action committee) with each cycle's receipts,
    disbursements and contributions to candidates."""
    d = os.path.join(cache, 'fec')
    pacs, cands = {}, {}
    files = {}
    for cy in cycles:
        p = {f: _download(FEC_BULK.format(y=cy, f=f, yy=str(cy)[2:]), os.path.join(d, f'{f}{str(cy)[2:]}.zip'))
             for f in ('cm', 'webk', 'pas2')}
        files[cy] = p
        for r in _fec_rows(p['cm']):
            if len(r) < 15:
                continue
            cid, name, st, dsgn, tp, org, conn = r[0], r[1], r[6], r[8], r[9], r[12], r[13]
            if tp not in ('Q', 'N') or dsgn == 'D' or not conn.strip() or org not in ('C', 'W', 'V', ''):
                continue
            e = pacs.setdefault(cid, {'id': cid, 'cycles': {}})
            e.update(name=name.strip(), connected=conn.strip(), state=st or None, org=org or None)
    for cy in sorted(set(range(min(cycles) - 6, max(cycles) + 1, 2))):   # names of senators elected in earlier cycles too
        cn = _download(FEC_BULK.format(y=cy, f='cn', yy=str(cy)[2:]), os.path.join(d, f'cn{str(cy)[2:]}.zip'))
        for r in _fec_rows(cn):
            if len(r) >= 7:
                cands[r[0]] = [r[1], r[2] or None, r[5], r[4] or None, r[6] or None]
    for cy in cycles:
        p = files[cy]
        for r in _fec_rows(p['webk']):
            if len(r) >= 27 and r[0] in pacs:
                num = lambda v: float(v or 0)  # noqa: E731
                pacs[r[0]]['cycles'][str(cy)] = {'receipts': num(r[5]), 'disbursed': num(r[12]), 'through': r[26] or None,
                                                 'to_candidates': 0.0, 'by_party': Counter(), 'top': Counter()}
        for r in _fec_rows(p['pas2']):
            if len(r) < 20 or r[0] not in pacs or r[5] != '24K' or r[19] == 'X':
                continue
            c = pacs[r[0]]['cycles'].setdefault(str(cy), {'receipts': None, 'disbursed': None, 'through': None,
                                                          'to_candidates': 0.0, 'by_party': Counter(), 'top': Counter()})
            try:
                amt = float(r[14] or 0)
            except ValueError:
                continue
            c['to_candidates'] += amt
            cand = r[16] or None
            c['by_party'][(cands.get(cand) or [None, None])[1] or 'other'] += amt
            if cand:
                c['top'][cand] += amt
    used = set()
    for e in pacs.values():
        for c in e['cycles'].values():
            c['to_candidates'] = round(c['to_candidates'], 2)
            c['by_party'] = {k: round(v, 2) for k, v in c['by_party'].most_common() if v}
            c['top'] = [[k, round(v, 2)] for k, v in c['top'].most_common(8)]
            used.update(k for k, _ in c['top'])
    meta = {cy: {f: os.path.basename(v) for f, v in p.items()} for cy, p in files.items()}
    return {'pacs': pacs, 'cands': {k: v for k, v in cands.items() if k in used}, 'files': meta}


# -------------------------------------------------------------------- LDA ----
# "Acme Inc. and affiliated corporations" is Acme Inc. filing for its group: matched as Acme Inc.
AFFILIATES = re.compile(r'(?i)[\s,]*\b(?:and|&)\s+(?:its\s+)?(?:affiliate[sd]?|subsidiar(?:y|ies))\b[\w\s,.]*$')


def lda_clients(rows):
    """Lobbying by client (LDA client IDs are per lobbying firm, so one company can have several)."""
    out = {}
    for r in rows:
        cid = r['client_id']
        if not cid:
            continue
        e = out.setdefault(cid, {'id': cid, 'name': r['client'], 'state': r['client_state'], 'ppb': r['client_ppb_state'],
                                 'years': {}, 'issues': Counter(), 'firms': Counter(), 'in_house': False, 'latest': None})
        amt = r['expenses'] if r['self'] else r['income']
        amt = amt if amt is not None else (r['expenses'] if r['expenses'] is not None else r['income'])
        y = e['years'].setdefault(str(r['year']), {'amt': 0.0, 'reports': 0, 'under_5k': 0})
        y['reports'] += 1
        if amt:
            y['amt'] += amt
        else:
            y['under_5k'] += 1
        e['issues'].update(r['issues'] or [])
        if r['self']:
            e['in_house'] = True
        else:
            e['firms'][LDA.registrant_name(r['registrant'])] += amt or 0
        if not e['latest'] or r['posted'] > e['latest'][0]:
            e['latest'] = (r['posted'], r['url'])
    for e in out.values():
        e['issues'] = [k for k, _ in e['issues'].most_common(6)]
        e['firms'] = [[k, round(v, 2)] for k, v in e['firms'].most_common(5)]
        e['latest'] = e['latest'][1] if e['latest'] else None
    return out


# ---------------------------------------------------------------- linking ----
def _index(items, names_of, states_of):
    by = defaultdict(list)
    for i, it in items:
        st = {s for s in states_of(it) if s}
        for k in {EN.legal_key(x) for x in names_of(it) if x} - {''}:
            by[k].append((i, st))
    return by


def page_states(n, c):
    """States a page is tied to: its own records, plus the SEC filer's / LEI's state when the page has one."""
    st = set(n['states'])
    if c.get('sec'):
        st |= {s for s in (state_of(c['sec'].get('inc')), state_of(c['sec'].get('hq'))) if s}
    if c.get('lei'):
        s = state_of(c['lei'].get('jur'))
        if s:
            st.add(s)
    return st


def match(nodes, corp, index, company_of, names=None):
    """{page key: [(record id, legal key, shared states)]}; drops records that match pages of more than one company.
    names: pages that are only a name (epa_companies, osha_companies). They come second: a record that fits a company
    page, even one dropped because it fits two, is never offered to them."""
    hits = defaultdict(list)
    seen = defaultdict(set)
    for key, n in nodes.items():
        ps = page_states(n, corp.get(key) or {})
        for k in sorted({EN.legal_key(x) for x in n['names'] if x} - {''}):
            for i, st in index.get(k, []):
                if st & ps:
                    hits[key].append((i, k, sorted(st & ps)))
                    seen[i].add(company_of(key))
    out = {key: [h for h in hs if len(seen[h[0]]) == 1] for key, hs in hits.items()}
    if names:
        out.update(match(names, corp, {k: v for k, v in ((k, [x for x in v if x[0] not in seen]) for k, v in index.items()) if v}, lambda k: k))
    return {k: v for k, v in out.items() if v}


_FORMS = set(EN.FORMS) | set(EN.FORMS.values())
GOVERNMENT = re.compile(r'(?i)\b(county|counties|city|town|township|village|borough|parish|municipal\w*|state of|commonwealth|tribes?|tribal|'
                        r'nation|indians?|pueblo|district|authority|universit\w*|college|schools?|port of|department|commission|board)\b')


def stem(key):
    """A legal key without the legal form at its end: 'general dynamics corp' -> 'general dynamics', 'merck and co inc' -> 'merck'."""
    t = key.split()
    n = len(t)
    while t and t[-1] in _FORMS:
        t.pop()
    if len(t) < n and t and t[-1] == 'and':
        t.pop()
    return ' '.join(t)


def short_name(name):
    """The key of a client name that carries no legal form and isn't a government's, else None."""
    k = EN.legal_key(AFFILIATES.sub('', name or ''))
    return k if k and stem(k) == k and not GOVERNMENT.search(name) else None


def match_short(nodes, corp, lda, company_of):
    """{page key: [(client id, the page's legal key, shared states)]} for clients whose report leaves off the legal form."""
    full, exact = defaultdict(list), defaultdict(list)
    for key, n in nodes.items():
        ps = page_states(n, corp.get(key) or {})
        for k in sorted({EN.legal_key(x) for x in n['names'] if x} - {''}):
            exact[k].append(ps)
            if stem(k) and stem(k) != k:
                full[stem(k)].append((key, k, ps))
    out = defaultdict(list)
    for cid, e in lda.items():
        k = short_name(e['name'])
        st = {s for s in (e['state'], e['ppb']) if s}
        if not k or k not in full or any(st & ps for ps in exact.get(k, [])):   # the same name exactly always wins
            continue
        hits = [(key, lk, st & ps) for key, lk, ps in full[k] if st & ps]
        if len({company_of(key) for key, _, _ in hits}) != 1 or len({lk for _, lk, _ in hits}) != 1:
            continue
        person = LDA._person(e['name'])
        for key, lk, s in hits:
            if not person or key.startswith('p-'):
                out[key].append((cid, lk, sorted(s)))
    return out


def link(nodes, corp, groups, usas=None, fec=None, lda=None, names=None):
    """names: see match. They never get the looser lobbying step (match_short)."""
    company_of = lambda k: groups[k]['lead'] if k in groups else k  # noqa: E731
    out = defaultdict(dict)
    stats = Counter()
    if usas:
        rec = {}                                    # uei -> {'fy': {fy: {'contracts': row, 'assistance': row}}}
        for (fy, kind), v in usas.items():
            for uei, r in v['rec'].items():
                e = rec.setdefault(uei, {'name': r[0], 'state': r[3], 'names': set(), 'fy': {}})
                e['names'].add(r[0])
                e['fy'].setdefault(str(fy), {})[kind] = r
        idx = _index(rec.items(), lambda e: e['names'], lambda e: [e['state']])
        kids = defaultdict(set)
        for uei, e in rec.items():
            for f in e['fy'].values():
                for r in f.values():
                    if r[2] and r[2] != uei:
                        kids[r[2]].add(uei)

        def summary(uei):
            e = rec[uei]
            fy = {}
            for y, f in sorted(e['fy'].items()):
                c, a = f.get('contracts'), f.get('assistance')
                fy[y] = {'contracts': c[4] if c else 0, 'contract_awards': c[5] if c else 0,
                         'assistance': a[4] if a else 0, 'assistance_awards': a[5] if a else 0, 'loan_face': a[6] if a else 0}
            ag = Counter()
            top = []
            for f in e['fy'].values():
                for r in f.values():
                    for name, v in r[7]:
                        ag[name] += v
                    top += r[8]
            top.sort(key=lambda t: -t[0])
            for t in top:          # free-text descriptions can carry a contracting officer's name, email or phone
                if t[3] and CONTACT.search(t[3]):
                    t[3] = None
            return {'uei': uei, 'name': e['name'], 'state': e['state'], 'fy': fy,
                    'agencies': [[k, round(v, 2)] for k, v in ag.most_common(4)],
                    'top': [{'amt': t[0], 'url': t[1], 'agency': t[2], 'what': t[3], 'id': t[4]} for t in top[:3]],
                    'url': f'https://www.usaspending.gov/search?form_fields=%7B%22selectedRecipients%22%3A%5B%22{uei}%22%5D%7D'}
        for key, hs in match(nodes, corp, idx, company_of, names).items():
            if not hs:
                continue
            got = []
            for uei, k, st in hs:
                s = summary(uei)
                s['why'] = [f'same legal name ({k!r})', 'USAspending/SAM.gov places it in ' + ', '.join(st)]
                got.append(s)
            subs = []
            for uei, *_ in hs:
                for c in kids.get(uei, ()):
                    if c not in {h[0] for h in hs}:
                        s = summary(c)
                        s['parent_uei'] = uei
                        subs.append(s)
            tot = lambda s: sum(v['contracts'] + v['assistance'] for v in s['fy'].values())  # noqa: E731
            subs.sort(key=lambda s: -tot(s))
            out[key]['usas'] = {'recipients': got, 'sam_children': subs[:20], 'sam_children_total': len(subs),
                                'sam_children_amt': round(sum(tot(s) for s in subs), 2)}
            stats['usas'] += 1
    if fec:
        pacs = fec['pacs']
        idx = _index(pacs.items(), lambda e: [e.get('connected')], lambda e: [e.get('state')])
        for key, hs in match(nodes, corp, idx, company_of, names).items():
            got = []
            for cid, k, st in hs:
                e = pacs[cid]
                cyc = {}
                for cy, c in sorted(e['cycles'].items()):
                    cyc[cy] = dict(c, top=[{'id': cid2, 'amt': v, 'name': (fec['cands'].get(cid2) or [None])[0],
                                            'party': (fec['cands'].get(cid2) or [None, None])[1],
                                            'office': (fec['cands'].get(cid2) or [None, None, None])[2],
                                            'state': (fec['cands'].get(cid2) or [None] * 4)[3],
                                            'url': FEC_CAND + cid2 + '/'} for cid2, v in c['top']])
                got.append({'id': cid, 'name': e['name'], 'connected': e['connected'], 'state': e['state'], 'cycles': cyc,
                            'url': FEC_CMTE + cid + '/',
                            'why': [f'same legal name ({k!r}) as the PAC\u2019s connected organization', 'FEC places the PAC in ' + ', '.join(st)]})
            if got:
                out[key]['fec'] = got
                stats['fec'] += 1
    if lda:
        idx = _index(lda.items(), lambda e: [AFFILIATES.sub('', e['name'] or '')], lambda e: [e['state'], e['ppb']])
        exact, short = match(nodes, corp, idx, company_of, names), match_short(nodes, corp, lda, company_of)
        for key in sorted(set(exact) | set(short)):
            got = []
            for cid, k, st, same in [(*h, True) for h in exact.get(key, [])] + [(*h, False) for h in short.get(key, [])]:
                e = dict(lda[cid])
                e['why'] = [f'same legal name ({k!r}) as the client' if same else
                            f'same name as {k!r}, but the report leaves off the legal form (such as Inc or Corp)', 'the lobbying report places the client in ' + ', '.join(st)]
                e['url'] = f'https://lda.gov/filings/public/filing/search/?client_id={cid}'
                got.append(e)
            if got:
                got.sort(key=lambda e: -sum(y['amt'] for y in e['years'].values()))
                out[key]['lda'] = got
                stats['lda'] += 1
    return dict(out), stats


if __name__ == '__main__':          # build the summaries only: python collector/money.py <cache>
    c = sys.argv[1]
    u = usas_load(c, keep_zip=True)
    log({k: len(v['rec']) for k, v in u.items()})
