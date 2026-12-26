"""Phase C, step 2: join a company's family pages (MSHA controller, MSHA operator, TRI parent) into one company.

Uses the engine's name rules as they are (engine/normalize.py, algorithm tpc-match-1.0 in docs/ENGINE.md), read-only:
  joined ("strong")    same legal name (legal form kept: LLC != Inc) AND a corroborating fact: an MSHA record ties
                       them (the operator runs a mine the controller controls), or both are tied to the same state
                       (mines or facilities there). Only when it is the ONLY strong candidate of that kind on both
                       sides, and a company never holds two IDs of one scheme (two MSHA controller IDs = two companies).
  tie-breaker          (Lu, Dec 23 2026) several strong candidates, but an MSHA record ties exactly one controller to one
                       operator, both ways, and both go by that legal name now: those two are joined. The other IDs with
                       the name stay "possibly the same". It never adds a second ID of one scheme or undoes a join.
  possibly the same    same legal name with nothing corroborating, or the same name without the legal form and no
                       clashing legal form. Shown on both pages as "possibly the same, not joined". Never merged.
  everything else      kept apart. A similar-looking name is never evidence; nor is a shared address or person.
"""
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from engine import normalize as EN  # noqa: E402

ALGO = 'tpc-match-1.0 (engine/normalize.py legal names; collector/companies.py), plus the MSHA tie-breaker'
TIED = 'an MSHA record ties them (this operator runs mines this controller controls)'
KIND = {'c': 'MSHA mine controller', 'o': 'MSHA mine operator', 'p': 'parent company reported to EPA (TRI)', 'e': 'company name in EPA records', 'w': 'company name in Labor Department, Medicare, nuclear, well, power plant or pipeline records'}
ORDER = {'c': 0, 'p': 1, 'o': 2}          # which page leads a joined company


def _form(legal):
    t = [x for x in legal.split() if x in EN.FORMS.values()]
    return t[-1] if t else None


def join(nodes):
    """nodes: {key: {'names': set, 'states': set, 'links': set of keys an official record ties it to}}.
    Keys start with c-, o- or p-. Returns (groups, maybe): groups {key: {'lead', 'members', 'why'}} for every key in a
    joined company (2+ members); maybe {key: [{'key', 'why'}]}."""
    legal, core = defaultdict(set), defaultdict(set)
    info = {}
    for k, n in nodes.items():
        lk = {EN.legal_key(x) for x in n['names'] if x} - {''}
        ck = {EN.core_key(x) for x in n['names'] if x} - {''}
        info[k] = (lk, ck)
        for x in lk:
            legal[x].add(k)
        for x in ck:
            core[x].add(k)
    strong = defaultdict(lambda: defaultdict(dict))     # strong[a][kind of b][b] = why
    maybe = defaultdict(dict)
    for k, (lk, ck) in info.items():
        for x in lk:
            for b in legal[x]:
                if b[0] == k[0]:
                    continue                             # same scheme, different ID: two companies
                why = [f'same legal name ({x!r})']
                if b in nodes[k]['links'] or k in nodes[b]['links']:
                    why.append(TIED)
                common = sorted(nodes[k]['states'] & nodes[b]['states'])
                if common:
                    why.append('both tied to ' + ', '.join(common[:6]) + (' …' if len(common) > 6 else ''))
                if len(why) > 1:
                    strong[k][b[0]][b] = why
                else:
                    maybe[k][b] = why + ['nothing else ties them']
        lf = {_form(x) for x in lk} - {None}
        for x in ck:
            for b in core[x]:
                if b[0] == k[0] or b in maybe[k] or any(b in s for s in strong[k].values()):
                    continue
                bf = {_form(y) for y in info[b][0]} - {None}
                if lf and bf and not lf & bf:
                    continue                             # LLC vs Inc: different legal forms are different companies
                maybe[k][b] = [f'same name without the legal form ({x!r})']
    # accept a pair only if each is the other's only strong candidate of that kind
    edges = []
    for a, by_kind in strong.items():
        for kind, cands in by_kind.items():
            if len(cands) != 1:
                for b, why in cands.items():
                    maybe[a][b] = why + ['more than one company matches, so none is joined']
                continue
            (b, why), = cands.items()
            back = strong[b].get(a[0], {})
            if len(back) == 1 and a in back and a < b:
                edges.append((a, b, why))
            elif len(back) != 1:
                maybe[a][b] = why + ['more than one company matches, so none is joined']
    # tie-breaker: MSHA itself ties one controller to one operator of the same name, though other IDs share the name
    done = {k for e in edges for k in e[:2]}
    kinds_in = defaultdict(set)                          # who each page is already joined to, by kind (one step is enough: the
    for a, b, _ in edges:                                # group check below still refuses two IDs of one kind)
        kinds_in[a].add(b[0])
        kinds_in[b].add(a[0])
    tied = lambda k, kind: [b for b, w in strong[k].get(kind, {}).items() if TIED in w] if k in strong else []
    now = lambda k: EN.legal_key(nodes[k].get('name') or '')
    ties = []
    for a in list(strong):
        if a[0] != 'c':
            continue
        t = tied(a, 'o')
        if len(t) == 1 and tied(t[0], 'c') == [a] and now(a) and now(a) == now(t[0]) and 'o' not in kinds_in[a] and 'c' not in kinds_in[t[0]]:
            ties.append((a, t[0], strong[a]['o'][t[0]] + ['other MSHA IDs have this name too; this is the only one MSHA’s records tie to it']))
    parent = {}

    def find(x):
        while parent.get(x, x) != x:
            x = parent[x]
        return x
    whys = defaultdict(dict)
    for a, b, why in edges:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra
        whys[a][b] = why
        whys[b][a] = why
    held = defaultdict(set)
    for k in done:
        held[find(k)].add(k)
    for a, b, why in ties:
        ra, rb = find(a), find(b)
        ga, gb = held.get(ra) or {a}, held.get(rb) or {b}
        if ra == rb or {k[0] for k in ga} & {k[0] for k in gb}:
            continue                                     # would put two IDs of one kind in one company
        parent[rb] = ra
        held[ra] = ga | gb
        whys[a][b] = why
        whys[b][a] = why
        edges.append((a, b, why))
    members = defaultdict(list)
    for k in {k for e in edges for k in e[:2]}:
        members[find(k)].append(k)
    groups = {}
    for ks in members.values():
        kinds = [k[0] for k in ks]
        if len(kinds) != len(set(kinds)):                # two IDs of one scheme by a chain: do not join
            for a in ks:
                for b, why in whys[a].items():
                    maybe[a][b] = why + ['joining would put two IDs of one kind in one company']
            continue
        ks.sort(key=lambda k: ORDER[k[0]])
        g = {'lead': ks[0], 'members': ks, 'why': {a: whys[a] for a in ks}, 'algo': ALGO}
        for k in ks:
            groups[k] = g
    out_maybe = {}
    for a, d in maybe.items():
        rows = [{'key': b, 'why': why} for b, why in sorted(d.items()) if not (a in groups and b in groups[a]['members'])]
        if rows:
            out_maybe[a] = rows[:20]
    return groups, out_maybe
