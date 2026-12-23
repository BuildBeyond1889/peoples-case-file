"""The link index behind "how are these two companies connected?" (site/path.js): nat/links.json.

Every edge is one statement from an official record, carrying what the page needs to show it. Never an edge from
names alone, never a person: only companies that have a page, plus the register (GLEIF) and SEC entries tied to them.
Levels: 1 what records say now; 2 also past, out-of-date or undated links; 3 also mines that passed from one company to another,
and SEC filers that list only a few of a company's mines (a sale, a swap, or a contractor).
"""
from collections import defaultdict

import national as N


def light(d):
    """The parts of a finished (already suppressed) company page that links are made from."""
    u = (d.get('money') or {}).get('usas') or {}
    fam = d['kind'] == 'family'
    return {'name': d.get('name'), 'kind': d['kind'], 'corporate': d.get('corporate') or {}, 'operators': d.get('operators') or [],
            'members': d.get('members') or [] if fam else [], 'uei': [] if fam else [r['uei'] for r in u.get('recipients') or []],
            'sam': [] if fam else [r['uei'] for r in u.get('sam_children') or []]}


def handovers(rows, who, keys, prefix):
    """{(earlier company, later company): [example, ...]} from who had each mine, one after the other."""
    by = defaultdict(set)
    for r in rows:
        k = prefix + (r.get(who + '_ID') or '')
        if k in keys:
            by[r.get('MINE_ID'), r.get('MINE_NAME')].add((N.iso(r.get(who + '_END_DT')), N.iso(r.get(who + '_START_DT')), k))
    out = defaultdict(list)
    for (mid, name), v in by.items():
        v = sorted(v, key=lambda x: (x[0] or '9999', x[1] or ''))
        for (t1, f1, a), (t2, f2, b) in zip(v, v[1:]):
            # a handover only if the first one had ended when the next began (overlapping entries aren't one)
            if a != b and t1 and not (f2 and f2 < t1):
                out[a, b].append({'id': mid, 'name': N.clean(name), 'f1': f1, 't1': t1, 'f2': f2, 't2': t2})
    return out


def build(pages, lead, ctl_hist, op_hist, scrub=None, beside=None):
    """pages {key: light(page)}, lead {key: joined company's main page}; scrub(list) drops suppressed mine records in place;
    beside {(page, page): {'k', 'm'}} from epa_companies.together."""
    at = lambda k: lead.get(k, k)
    nodes, edges = {}, {}

    def node(i, name, **kw):
        if i not in nodes or (not nodes[i]['name'] and name):
            nodes[i] = dict(id=i, name=name, **kw)

    def add(a, b, t, lv, **ev):
        a, b = at(a), at(b)
        if a == b:
            return
        old = edges.get((a, b, t))
        if old is None or (ev.get('k') or 0) > (old.get('k') or 0):
            edges[a, b, t] = dict(a=a, b=b, t=t, lv=lv, **{k: v for k, v in ev.items() if v is not None})

    uei = defaultdict(set)
    for k, p in pages.items():
        if at(k) == k:
            node(k, p['name'])
        for u in p['uei']:
            uei[u].add(k)
    now = set()
    for k, p in pages.items():
        for m in p['members']:
            if m['key'] in pages:
                add(k, m['key'], 'fam', 1, via=m['via'])
        ops = defaultdict(int)
        for o in p['operators']:
            ops['o-' + str(o['id'])] += o['mines']
        for o, c in ops.items():
            if o in pages:
                add(k, o, 'run', 1, k=c)
                now.add((k, o))
        c = p['corporate']
        L = c.get('lei')
        if L:
            node('lei-' + L['lei'], L['name'])
            add(k, 'lei-' + L['lei'], 'lei', 1, why=L.get('why'))
            for t in ('direct', 'ultimate'):
                r = L.get(t)
                if r and not (t == 'ultimate' and (L.get('direct') or {}).get('lei') == r['lei']):
                    old = r.get('status') == 'lapsed' or L.get('registration') == 'lapsed'
                    node('lei-' + r['lei'], r.get('name') or r['lei'])
                    add(k, 'lei-' + r['lei'], 'par', 2 if old else 1, how=t, since=r.get('since'), rep=r.get('reported'), old=1 if old else None, by=L['name'])
        S = c.get('sec')
        if S:
            node('cik-%s' % S['cik'], S['name'])
            add(k, 'cik-%s' % S['cik'], 'cik', 1, why=S.get('why'))
        for r in c.get('sec_parent_lists') or []:
            node('cik-%s' % r['cik'], r['name'])
            add(k, 'cik-%s' % r['cik'], 'ex21', 1, url=r.get('url'), **{'as': r['as']})
        for r in c.get('sec_reports') or []:
            if S and S['cik'] == r['cik']:
                continue
            node('cik-%s' % r['cik'], r['name'] or 'SEC filer %s' % r['cik'])
            add(k, 'cik-%s' % r['cik'], 'ex95', 1 if r['most'] else 3, url=r.get('url'), k=r['mines'], of=r.get('of'))
        for u in p['sam']:
            for q in uei.get(u, ()):
                add(k, q, 'sam', 1)

    # EPA's record names both at the same site. EPA gives no dates for owners, so this is never a level-1 (current) link.
    ex = [dict(e['m'], pair=p, k=e['k']) for p, e in sorted((beside or {}).items()) if p[0] < p[1] and p[0] in pages and p[1] in pages]
    if scrub:
        scrub(ex)
    for m in ex:
        (a, b), k = m['pair'], m['k']
        add(a, b, 'site', 2, k=k, m={x: m[x] for x in ('frs', 'name', 'a', 'b')})

    # who ran a mine for whom, as MSHA's history states it, where that isn't also true now
    ran, seen = defaultdict(dict), {}
    for cid, rows in ctl_hist.items():
        c = 'c-' + cid
        for r in rows if c in pages else ():
            o = 'o-' + (r.get('OPERATOR_ID') or '')
            if o not in pages or (c, o) in now or at(c) == at(o):
                continue
            f = [N.iso(r.get(w + '_START_DT')) for w in ('CONTROLLER', 'OPERATOR')]
            t = [N.iso(r.get(w + '_END_DT')) for w in ('CONTROLLER', 'OPERATOR')]
            f, t = max(f) if all(f) else None, min(filter(None, t), default=None)
            if f and t and f >= t:
                continue                            # the two never overlapped at this mine
            ran[c, o][r.get('MINE_ID')] = {'id': r.get('MINE_ID'), 'name': N.clean(r.get('MINE_NAME')), 'f1': f, 't1': t}
    past = [(a, b, 'ran', 2, None, list(ms.values())) for (a, b), ms in ran.items()]
    allc = (r for rows in ctl_hist.values() for r in rows)
    allo = (r for rows in op_hist.values() for r in rows)
    for role, h in (('controller', handovers(allc, 'CONTROLLER', pages, 'c-')), ('operator', handovers(allo, 'OPERATOR', pages, 'o-'))):
        past += [(a, b, 'hand', 3, role, ms) for (a, b), ms in h.items()]
    for a, b, t, lv, role, ms in past:
        if scrub:
            scrub(ms)
        if ms:
            m = max(ms, key=lambda x: (x['t1'] or '', x['f1'] or '', x['id'] or ''))
            add(a, b, t, lv, role=role, k=len(ms), m=m)

    used = {x for e in edges.values() for x in (e['a'], e['b'])}
    return {'nodes': [nodes[i] for i in sorted(used) if i in nodes],
            'edges': [e for _, e in sorted(edges.items()) if e['a'] in nodes and e['b'] in nodes]}
