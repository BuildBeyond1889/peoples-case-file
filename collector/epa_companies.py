"""Pages for company names that only EPA's records have (nat/eco/<bundle>.json, nat/names.json).

EPA gives owners, operators and case parties no company ID, only a name. So a page here is one exact legal name (legal form
kept: "LLC" and "Inc" stay apart), split by state, and says that the same name in two states can be two companies. It never
says they are one. Records already on a mine or TRI-parent page (families.epa_link, tpc-match-1.0) are not repeated here;
what is left under the same name gets a page here and a "same name, not joined" link both ways.

A name gets a page with SITES or more sites, a high-priority flag, a penalty in the last 5 years, or an EPA enforcement case.
Names without a legal form, governments and anything that could be an individual's get none.
"""
import hashlib
import json
import os
import re
from collections import Counter, defaultdict

import epa_owners
import money
import national as N
import registry

FORMS = set(registry.EN.FORMS.values())

SITES = 3
BUNDLES = 1024          # 76,000 pages as single files would be too many for the published site
SITE_MAX = 3000         # the longest list on one page
WITH_MAX = 100          # companies named at the same sites
CROWD = 6               # a site naming more companies than this says little about any two of them


def bundle(key):
    """Which file holds a page. site/nat.js computes the same number."""
    h = 0
    for ch in key:
        h = (h * 31 + ord(ch)) % 65521
    return h % BUNDLES


def key_of(legal):
    """'e-target-corp'. A very long name is cut and told apart by a short hash, the same every week."""
    s = re.sub(r'[^a-z0-9]+', '-', legal).strip('-')
    return 'e-' + (s if len(s) <= 80 else s[:72].strip('-') + '-' + hashlib.sha256(legal.encode()).hexdigest()[:6])


def county_words(rows):
    """{(state, 'jefferson')}: 'JEFFERSON CO' in EPA's records is usually the county, not a company."""
    return {(r[2], re.sub(r'\s+(county|parish|borough|census area|municipality)$', '', r[1].lower())) for r in rows}


def legal(name, states, counties=()):
    """The one legal key a name is filed under, or None when it gets no page."""
    if not name or money.GOVERNMENT.search(name) or epa_owners.GOV.search(name) or N.is_person(name):
        return None
    ks = registry.keys_of([name])
    if len(ks) != 1:
        return None
    k = next(iter(ks))
    m = re.match(r'(.+?) co(?: |$)', k)               # 'JEFFERSON CO', 'JEFFERSON CO LANDFILL': the county
    if m and any((st, m.group(1)) in counties for st in states) and not set(k[m.end():].split()) & FORMS:
        return None
    return k if key_of(k) != 'e-' else None


def gather(rest, counties=()):
    """rest: what families.epa_link could not put on a page. -> {page key: {'legal', 'name', 'names', 'states', 'sites', 'cases'}}"""
    memo, by = {}, defaultdict(lambda: {'sites': {}, 'cases': {}, 'n': Counter(), 'states': set()})

    def leg(name, states):
        i = (name, tuple(sorted(states)))
        if i not in memo:
            memo[i] = legal(name, states, counties)
        return memo[i]
    for s in rest['sites']:
        k = leg(s['owner'], (s['state'],))
        if k:
            b = by[k]
            old = b['sites'].get(s['frs'])
            b['sites'][s['frs']] = dict(old, roles=''.join(r for r in 'OPC' if r in old['roles'] + s['roles'])) if old else dict(s)
            b['n'][s['owner']] += 1
            b['states'].add(s['state'])
    for p, c in rest['cases']:
        k = leg(p, c['states'])
        if k:
            b = by[k]
            mine = b['cases'].setdefault(c['case'], (c, []))[1]
            if p not in mine:
                mine.append(p)
            b['n'][p] += 1
            b['states'] |= c['states']
    out = {}
    for k, b in sorted(by.items()):
        sites = list(b['sites'].values())
        if not (len(sites) >= SITES or b['cases'] or any(s['level'] == 2 or s['penalties_5y'] for s in sites)):
            continue
        name = min(b['n'], key=lambda x: (-b['n'][x], x))
        sites.sort(key=lambda s: (-(s['level'] or 0), -(s['penalties_5y'] or 0), -(s['qtrs_nc'] or 0), s['name'] or '', s['frs']))
        cases = [dict({a: v for a, v in c.items() if a != 'states'}, states=sorted(c['states']),
                      parties=mine + [p for p in c['parties'] if p not in mine]) for c, mine in b['cases'].values()]
        cases.sort(key=lambda c: (c['year'] or 0, c['case']), reverse=True)
        out[key_of(k)] = {'legal': k, 'name': name, 'names': sorted(set(b['n']) - {name})[:20], 'states': b['states'], 'sites': sites, 'cases': cases}
    return out


def together(at):
    """at: {frs: [(page, roles, site row), ...]}. -> {(page, page): {'k': sites naming both, 'm': one of them}} in both directions."""
    out = {}
    for frs in sorted(at):
        roles, row = {}, None
        for k, r, s in at[frs]:
            roles[k] = ''.join(x for x in 'OPC' if x in roles.get(k, '') + r)
            row = s
        if not 2 <= len(roles) <= CROWD:
            continue
        for a in roles:
            for b in roles:
                if a != b:
                    e = out.setdefault((a, b), {'k': 0, 'm': {'frs': frs, 'name': row['name'], 'fips': row['fips'], 'a': roles[a], 'b': roles[b]}})
                    e['k'] += 1
    return out


def totals(p):
    """Counts for the page. Penalties are added up only for cases where this name is the only party."""
    st = defaultdict(lambda: [0, 0, 0])
    for s in p['sites']:
        st[s['state']][0] += 1
        st[s['state']][1] += 1 if s['level'] else 0
    for c in p['cases']:
        for x in c['states']:
            st[x][2] += 1
    return {'sites': len(p['sites']), 'flagged': sum(1 for s in p['sites'] if s['level']), 'high': sum(1 for s in p['sites'] if s['level'] == 2),
            'penalized': sum(1 for s in p['sites'] if s['penalties_5y']), 'cases': len(p['cases']),
            'states': sorted(st), 'counties': len({s['fips'] for s in p['sites']}),
            'by_state': [[k, *v] for k, v in sorted(st.items(), key=lambda x: (-x[1][0], -x[1][2], x[0]))]}


def save(nat, pages):
    """Write the bundles. pages: {key: finished page}."""
    d = os.path.join(nat, 'eco')
    os.makedirs(d, exist_ok=True)
    by = defaultdict(dict)
    for k in sorted(pages):
        by[bundle(k)][k] = pages[k]
    for i, v in by.items():
        with open(os.path.join(d, f'{i}.json'), 'w', encoding='utf-8') as f:
            json.dump(v, f, separators=(',', ':'), ensure_ascii=False)


def mark(nat, cols, page_of, keys):
    """Give each county file the page of every owner and case party it names: 'pages': {name: page key}."""
    n = 0
    d = os.path.join(nat, 'c')
    O, C, S = cols.get('own') or [], cols.get('cases') or [], None
    for f in sorted(os.listdir(d)):
        p = os.path.join(d, f)
        with open(p, encoding='utf-8') as fh:
            c = json.load(fh)
        S = c.get('state')
        names = {x[O.index('name')] for x in c.get('own') or []} | {q for x in c.get('cases') or [] for q in x[C.index('parties')]}
        got = {x: k for x in sorted(names) for k in [page_of(x, S)] if k in keys}
        c.pop('pages', None)
        if got:
            c['pages'] = got
            n += len(got)
        with open(p, 'w', encoding='utf-8') as fh:
            json.dump(c, fh, separators=(',', ':'), ensure_ascii=False)
    return n
