"""Phase C, step 3: tie company pages to the global company register (GLEIF LEI) and to SEC filers, and through them
to parent companies, so a corporate family shows up even when its companies have different names.

Inputs (all public):
  GLEIF golden copy, CC0: lei2 (every LEI: legal name, other names, legal/HQ address, jurisdiction, status) and rr
      (relationships: who consolidates whom, from the companies' own accounts), repex (why a parent is not reported).
  SEC, from the home collector (sec-data branch, built from EDGAR): every listed company's name, CIK, state of
      incorporation, HQ; the subsidiaries in its latest annual report (Exhibit 21); the MSHA mine IDs in its mine-safety
      exhibit (Exhibit 95).

Rules (the engine's, docs/ENGINE.md, tpc-match-1.0):
  - An official ID is the strongest link: a mine ID in a company's SEC Exhibit 95 ties that filer to the mine's
    controller/operator page ("reports these mines"); an LEI's parent from GLEIF ties two LEIs.
  - A page gets an LEI or a CIK only by the same legal name (legal form kept) plus a corroborating fact (that register
    puts the company in a state where the page has mines or facilities, or an Exhibit 95 mine link), and only when
    exactly one entity qualifies.
  - A subsidiary named in an annual report is tied to a page only by the same legal name plus the parent being tied
    to the same states, or already linked by an ID; and it says so.
  - Relationships are not sameness: a parent and its subsidiary stay separate pages, shown as one corporate family.
"""
import csv
import io
import json
import os
import re
import sys
import zipfile
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from engine import normalize as EN  # noqa: E402

US_STATES = set('AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH '
                'OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY PR GU VI AS MP'.split())
GLEIF_URL = 'https://search.gleif.org/#/record/'
LIVE_REL = {'IS_DIRECTLY_CONSOLIDATED_BY': 'direct', 'IS_ULTIMATELY_CONSOLIDATED_BY': 'ultimate'}


def lk(names):
    return {EN.legal_key(x) for x in names if x} - {''}


def sec_name(n):
    """EDGAR marks some names with a state ('DEVON ENERGY CORP/DE'); that mark isn't part of the name."""
    return re.sub(r'\s*/[A-Z]{2,3}/?\s*$', '', n or '')


def joint_lists(co, subs):
    """Filers whose Exhibit 21 can't say who the parent is: two filers use the same list, or each is on the other's
    (Southern Company and Georgia Power file one report together)."""
    lists = defaultdict(set)
    for k, v in subs.items():
        for _, p in v:
            lists[p].add(k)
    now = defaultdict(set)
    for c in co.values():
        for k in lk([sec_name(c['name'])]):
            now[k].add(c['cik'])
    same = defaultdict(set)
    for p, ks in lists.items():
        if len(ks) > 1:
            same[frozenset(ks)].add(p)
    joint = {p for v in same.values() if len(v) > 1 for p in v}
    for p, ks in lists.items():
        me = lk([sec_name((co.get(p) or {}).get('name'))])
        for k in ks:
            for q in now.get(k, set()) - {p}:
                if me & lists.get(q, set()):
                    joint |= {p, q}
    return joint


def state_of(v):
    """'US-KY' / 'KY' / 'LOUISVILLE, KY' -> 'KY'; anything else -> None."""
    v = (v or '').strip().upper()
    m = re.search(r'(?:^US-|,\s*|^)([A-Z]{2})$', v)
    return m.group(1) if m and m.group(1) in US_STATES else None


# ---------------------------------------------------------------- SEC ----
def load_sec(sec_dir):
    """{cik: {'cik','name','tickers','exchanges','inc','hq','edgar','states'}}, mines {mine_id: [filing,...]},
    subs {legal_key: [(sub name, parent cik), ...]}."""
    co = {}
    for f in os.listdir(os.path.join(sec_dir, 'c')):
        d = json.load(open(os.path.join(sec_dir, 'c', f), encoding='utf-8'))
        st = {s for s in (state_of(d.get('inc')), state_of(d.get('hq'))) if s}
        co[d['cik']] = {'cik': d['cik'], 'name': d.get('name'), 'tickers': d.get('tickers') or [], 'exchanges': d.get('exchanges') or [],
                        'inc': d.get('inc'), 'hq': d.get('hq'), 'edgar': d.get('edgar'), 'states': st,
                        'former': [x.get('name') if isinstance(x, dict) else x for x in d.get('former') or []],
                        'subs_src': (d.get('subs_src') or {}).get('url')}
    mines = json.load(open(os.path.join(sec_dir, 'mines.json'), encoding='utf-8'))
    subs = defaultdict(list)
    for f in os.listdir(os.path.join(sec_dir, 's')):
        for rows in json.load(open(os.path.join(sec_dir, 's', f), encoding='utf-8')).values():
            for name, cik, _ in rows:
                k = EN.legal_key(name)
                if k and (name, cik) not in subs[k]:
                    subs[k].append((name, cik))
    return co, mines, subs


# -------------------------------------------------------------- GLEIF ----
def _csv(zpath):
    z = zipfile.ZipFile(zpath)
    n = next(x for x in z.namelist() if x.lower().endswith('.csv'))
    return csv.DictReader(io.TextIOWrapper(z.open(n), encoding='utf-8', newline=''))


def gleif_state(v):
    """'US-IN' -> 'IN'. A bare 'IN' in GLEIF is a country (India, not Indiana; CA is Canada, KY the Cayman Islands), except
    US territories, which have country codes of their own."""
    v = (v or '').strip().upper()
    return state_of(v) if v.startswith('US-') or v in ('PR', 'GU', 'VI', 'AS', 'MP') else None


def gleif_us(lei2):
    """US-tied LEIs (legal address, HQ or jurisdiction in the US), by legal key: {key: [entity, ...]}."""
    out = defaultdict(list)
    for r in _csv(lei2):
        if r.get('Entity.EntityStatus') != 'ACTIVE':
            continue
        if r.get('Entity.EntityCategory') == 'SOLE_PROPRIETOR':       # a person's own business: the name can be the person's
            continue
        where = [r.get(c) for c in ('Entity.LegalJurisdiction', 'Entity.LegalAddress.Region', 'Entity.HeadquartersAddress.Region')]
        st = {s for s in map(gleif_state, where) if s}
        # a foreign company whose country code looks like a state stays in the index with no state: it can't match, but it
        # still counts as another company with the name
        if not any(map(state_of, where)) and 'US' not in (r.get('Entity.LegalAddress.Country'), r.get('Entity.HeadquartersAddress.Country')):
            continue
        other = {}
        for i in range(1, 6):
            x = r.get(f'Entity.OtherEntityNames.OtherEntityName.{i}')
            if x:
                for k in lk([x]):
                    other[k] = (x, (r.get(f'Entity.OtherEntityNames.OtherEntityName.{i}.type') or 'other name').replace('_', ' ').lower())
        e = {'lei': r['LEI'], 'name': r.get('Entity.LegalName'), 'jur': r.get('Entity.LegalJurisdiction'), 'states': st,
             'registration': (r.get('Registration.RegistrationStatus') or '').lower() or None,
             'updated': (r.get('Registration.LastUpdateDate') or '')[:10] or None, 'other': other}
        for k in lk([r.get('Entity.LegalName')]) | set(other):
            out[k].append(e)
    return out


def gleif_rels(rr, leis):
    """Active consolidation parents for the given LEIs: {lei: {'direct': parent_lei, 'ultimate': parent_lei}}, and the
    reverse: {parent_lei: set(child leis among `leis`)}."""
    up = defaultdict(dict)
    for r in _csv(rr):
        a = r.get('Relationship.StartNode.NodeID')
        t = LIVE_REL.get(r.get('Relationship.RelationshipType'))
        if t and a in leis and r.get('Relationship.RelationshipStatus') == 'ACTIVE':
            up[a][t] = (r.get('Relationship.EndNode.NodeID'), {'since': (r.get('Relationship.Period.1.startDate') or '')[:10] or None,
                                                             'reported': (r.get('Registration.LastUpdateDate') or '')[:10] or None,
                                                             'status': (r.get('Registration.RegistrationStatus') or '').lower() or None})
    return up


def gleif_exceptions(repex, leis):
    out = defaultdict(dict)
    for r in _csv(repex):
        a = r.get('LEI')
        if a in leis:
            cat = (r.get('Exception.Category') or '').split('_', 1)[0].lower()      # DIRECT_... / ULTIMATE_...
            if cat in ('direct', 'ultimate'):
                out[a][cat] = (r.get('Exception.Reason.1') or '').replace('_', ' ').lower()
    return out


def gleif_names(lei2, leis):
    out = {}
    for r in _csv(lei2):
        if r['LEI'] in leis:
            out[r['LEI']] = {'lei': r['LEI'], 'name': r.get('Entity.LegalName'), 'country': r.get('Entity.LegalAddress.Country'),
                             'jur': r.get('Entity.LegalJurisdiction')}
    return out


def gleif_download(cache, max_age_days=6):
    """Latest golden copy (lei2, rr, repex CSV zips) into <cache>/gleif/. Returns ({kind: path}, {kind: source meta})."""
    import hashlib, time, urllib.request
    d = os.path.join(cache, 'gleif')
    os.makedirs(d, exist_ok=True)
    api = 'https://goldencopy.gleif.org/api/v2/golden-copies/publishes/latest'
    pub = None
    paths, meta = {}, {}
    for k in ('lei2', 'rr', 'repex'):
        p = os.path.join(d, k + '.zip')
        if not (os.path.exists(p) and time.time() - os.path.getmtime(p) < max_age_days * 86400):
            if pub is None:
                pub = json.load(urllib.request.urlopen(urllib.request.Request(api, headers={'User-Agent': 'PeoplesCaseFile'}), timeout=60))['data']
            url = pub[k]['full_file']['csv']['url']
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'PeoplesCaseFile'}), timeout=900) as r, open(p + '.part', 'wb') as f:
                while b := r.read(1 << 22):
                    f.write(b)
            os.replace(p + '.part', p)
        h = hashlib.sha256()
        with open(p, 'rb') as f:
            for b in iter(lambda: f.read(1 << 22), b''):
                h.update(b)
        paths[k] = p
        meta['gleif_' + k] = {'raw_published': True, 'title': {'lei2': 'GLEIF golden copy: every LEI (legal entity reference data)', 'rr': 'GLEIF golden copy: relationships (who consolidates whom)',
                                       'repex': 'GLEIF golden copy: reporting exceptions (why no parent is reported)'}[k],
                              'url': 'https://www.gleif.org/en/lei-data/gleif-golden-copy/download-the-golden-copy', 'pulled': time.strftime('%Y-%m-%d', time.gmtime(os.path.getmtime(p))),
                              'sha256': h.hexdigest(), 'licence': 'CC0'}
    return paths, meta


# ------------------------------------------------------------- linking ----
def unique_match(keys, index, page_states, extra_ok=lambda e: False, alone=False):
    """Entities with one of these legal keys, corroborated by a shared state (or extra_ok). One only, else None.
    alone: also no other entity anywhere in the index may have the name (for pages that are only a name, in many states)."""
    if alone and len({e.get('lei') or e.get('cik') for k in keys for e in index.get(k, [])}) != 1:
        return None
    hits = {}
    for k in sorted(keys):                               # same answer every run; the company's name now beats an old one
        for e in index.get(k, []):
            if (e['states'] & page_states) or extra_ok(e):
                i = e.get('lei') or e.get('cik')
                if i not in hits or k in lk([e.get('name')]):
                    hits[i] = (e, k)
    return next(iter(hits.values())) if len(hits) == 1 else None


def link(nodes, sec=None, gleif=None):
    """nodes: {key: {'names', 'states', 'mines': set of MSHA mine IDs (controllers/operators)}}.
    sec = (co, mines, subs) from load_sec; gleif = {'lei2', 'rr', 'repex'} paths. Returns {key: corporate dict} and
    families {family_id: {'name', 'lei', 'cik', 'members': [key, ...]}}."""
    out = defaultdict(dict)
    us = gleif_us(gleif['lei2']) if gleif else {}
    us_now = {k: {e['lei'] for e in v if k in lk([e['name']])} for k, v in us.items()}
    sec_now = defaultdict(set)
    for c in (sec[0].values() if sec else ()):
        for k in lk([c['name'], sec_name(c['name'])]):
            sec_now[k].add(c['cik'])

    def reused(k, me, current, gleif_now):
        """True when k is only an old or other name of the matched company and another company has it as its name now
        (Construction Partners Holdings used to be Construction Partners, Inc.; today that is its parent)."""
        return k not in current and bool((sec_now.get(k, set()) | gleif_now.get(k, set())) - {me} or (sec and sec[2].get(k)))

    # --- SEC: Exhibit 95 mine IDs (official IDs)
    if sec:
        co, smines, subs = sec
        by_name = defaultdict(list)
        for c in co.values():
            for k in lk([c['name']] + c['former']):
                by_name[k].append(c)
        joint = joint_lists(co, subs)
        for key, n in nodes.items():
            ex95 = defaultdict(list)
            for m in sorted(n.get('mines') or ()):
                for f in smines.get(m, []):
                    ex95[f['cik']].append(m)
            act = n.get('active') or set()
            total = len(act) or len(n.get('mines') or ())
            firsts = {EN.first_token(x) for x in n['names'] if x} - {''}
            # The filer counts as this page's company or parent only if its exhibit lists most of the page's active mines
            # (half or more, at least 2 unless it has 1) AND the names share their first word (Alpha ... / Alpha ...).
            # Otherwise (mines sold or swapped, a contractor reporting where it works) it is shown, never joined.
            # Subsidiaries with other names join through the filer's own subsidiary list (Exhibit 21) below.
            most = {c for c, ms in ex95.items()
                    if len([m for m in ms if not act or m in act]) * 2 >= total and len(ms) >= min(2, total)
                    and c in co and firsts & {EN.first_token(x) for x in [co[c]['name']] + co[c]['former'] if x}}
            if ex95:
                out[key]['sec_reports'] = [{'cik': c, 'name': co[c]['name'] if c in co else None, 'mines': len(ms), 'of': total,
                                            'most': c in most,
                                            'url': next((f['url'] for m in ms[:1] for f in smines[m] if f['cik'] == c), None)}
                                           for c, ms in sorted(ex95.items(), key=lambda kv: (-len(kv[1]), kv[0]))][:10]
            ex95 = {c: ms for c, ms in ex95.items() if c in most}
            hit = unique_match(lk(n['names']), by_name, n['states'], lambda e, x=ex95: e['cik'] in x, alone=n.get('alone'))
            if hit and reused(hit[1], hit[0]['cik'], lk([hit[0]['name'], sec_name(hit[0]['name'])]), us_now):
                hit = None
            if hit:
                c, k = hit
                why = [f'same legal name ({k!r})']
                if k not in lk([c['name']]):
                    old = next((x for x in c['former'] if k in lk([x])), k)
                    why.append(f"SEC lists {old} as a former name of {c['name']}")
                if c['states'] & n['states']:
                    why.append('SEC places it in ' + ', '.join(sorted(c['states'] & n['states'])))
                if c['cik'] in ex95:
                    why.append('its SEC mine-safety exhibit lists these mines')
                out[key]['sec'] = {k2: c[k2] for k2 in ('cik', 'name', 'tickers', 'exchanges', 'inc', 'hq', 'edgar')}
                out[key]['sec']['why'] = why
            # named as a subsidiary in an annual report (Exhibit 21)
            found = []
            for k in sorted(lk(n['names'])):
                for sub, pc in subs.get(k, []):
                    p = co.get(pc)
                    if not p or (out[key].get('sec') or {}).get('cik') == pc or pc in joint or k in lk([p['name'], sec_name(p['name'])]):
                        continue
                    if n.get('alone') and len({x for _, x in subs[k]}) != 1:      # several filers list a subsidiary by this name
                        continue
                    if (p['states'] & n['states']) or pc in ex95:
                        found.append({'cik': pc, 'name': p['name'], 'as': sub, 'url': p.get('subs_src'),
                                      'why': f'same legal name ({k!r}); ' + ('its SEC mine-safety exhibit lists these mines' if pc in ex95
                                             else 'SEC places the parent in ' + ', '.join(sorted(p['states'] & n['states'])) + ', where this company has records')})
            if found:
                out[key]['sec_parent_lists'] = found[:10]
    # --- GLEIF
    if gleif:
        for key, n in nodes.items():
            hit = unique_match(lk(n['names']), us, n['states'], alone=n.get('alone'))
            if hit and reused(hit[1], hit[0]['lei'], lk([hit[0]['name']]), us_now):
                hit = None
            if hit:
                e, k = hit
                why = [f'same legal name ({k!r})']
                if k not in lk([e['name']]) and k in e['other']:
                    why.append(f"GLEIF lists “{e['other'][k][0]}” as its {e['other'][k][1]}")
                why.append('GLEIF places it in ' + ', '.join(sorted(e['states'] & n['states'])))
                out[key]['lei'] = {'lei': e['lei'], 'name': e['name'], 'jur': e['jur'], 'url': GLEIF_URL + e['lei'], 'why': why,
                                   'registration': e['registration'], 'updated': e['updated']}
        leis = {v['lei']['lei'] for v in out.values() if 'lei' in v}
        up = gleif_rels(gleif['rr'], leis)
        exc = gleif_exceptions(gleif['repex'], leis) if gleif.get('repex') else {}
        need = {p for d in up.values() for p, _ in d.values()}
        names = gleif_names(gleif['lei2'], need)
        for key, v in out.items():
            if 'lei' not in v:
                continue
            L = v['lei']['lei']
            for t in ('direct', 'ultimate'):
                p, info = up.get(L, {}).get(t) or (None, None)
                if p and p != L:
                    v['lei'][t] = dict(names.get(p, {'lei': p}), **{k: x for k, x in info.items() if x})
                elif exc.get(L, {}).get(t):
                    v['lei'][t + '_not_reported'] = exc[L][t]
    # --- corporate families: same ultimate parent LEI, or the same SEC filer (as itself, Exhibit 95 or Exhibit 21)
    fam = defaultdict(lambda: {'members': set(), 'name': None, 'lei': None, 'cik': None, 'via': defaultdict(set)})
    cik_lei = {}
    for key, v in out.items():
        L = v.get('lei')
        if L:
            top = (L.get('ultimate') or L.get('direct') or {}).get('lei') or L['lei']
            f = fam['l' + top]
            f['members'].add(key)
            f['lei'] = top
            f['name'] = f['name'] or (L.get('ultimate') or L.get('direct') or {}).get('name') or L['name']
            f['via'][key].add('GLEIF')
            if v.get('sec'):
                cik_lei[v['sec']['cik']] = top
    for key, v in out.items():
        ciks = ([v['sec']['cik']] if v.get('sec') else []) + [x['cik'] for x in v.get('sec_reports', []) if x['most']] + [x['cik'] for x in v.get('sec_parent_lists', [])]
        for c in dict.fromkeys(ciks):
            fid = 'l' + cik_lei[c] if c in cik_lei else 's' + str(c)
            f = fam[fid]
            f['members'].add(key)
            f['cik'] = f['cik'] or c
            if not f['name'] and sec:
                f['name'] = sec[0].get(c, {}).get('name')
            f['via'][key].add('SEC')
    families = {fid: {'name': f['name'], 'lei': f['lei'], 'cik': f['cik'], 'members': sorted(f['members']),
                      'via': {k: sorted(s) for k, s in f['via'].items()}}
                for fid, f in fam.items() if len(f['members']) >= 2}
    for fid, f in families.items():
        for k in f['members']:
            out[k].setdefault('families', []).append(fid)
    return {k: v for k, v in out.items() if v}, families        # looking a page up leaves an empty entry behind: not a match
