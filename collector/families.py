"""Phase C, step 1: company family pages for every state, built from the checked county files.

    python collector/families.py <nat> --cache <cache>

Writes <nat>/fam/<key>.json, one per company, and adds each key to search.json:
  c-<MSHA controller id>   every mine the company controls now (all states), the operators running them, and the
                           mines it controlled before (dates from MSHA's controller history)
  o-<MSHA operator id>     every mine the company operates now, and who controls each
  e-<name>                 (in bundles, nat/eco) a company name only EPA's records have: see epa_companies.py
  p-<slug>                 every toxic-release facility that reports this parent company (EPA's standardized parent
                           name), with each facility's EPA compliance record and discharge readings over limits

Only official IDs join records: MSHA IDs, and EPA's TRI-to-FRS link. No name guessing between kinds (a controller and a
TRI parent with the same name are not merged here; that is the engine's job, with its matching rules).
People: MSHA controllers/operators who are individuals get no page and are never searchable (same rule as search.json).
"""
import gzip, json, os, re, shutil, sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import national as N  # noqa: E402
import privacy  # noqa: E402
import companies  # noqa: E402
import corporate  # noqa: E402
import registry  # noqa: E402
import money  # noqa: E402
import lda as LDA  # noqa: E402
import links  # noqa: E402
import epa_companies as EC  # noqa: E402
from sections import LATER, SUBS, sources  # noqa: E402
import osha_companies as OC  # noqa: E402


def real_id(v):
    """An MSHA ID, not a placeholder such as '*No_LID'."""
    return bool(v) and re.fullmatch(r'[A-Za-z0-9]+', str(v)) is not None


def slug(name):
    return re.sub(r'[^a-z0-9]+', '-', (name or '').lower()).strip('-')[:80]


def history(path):
    """MSHA's controller/operator history: ({controller_id: [row, ...]} for company controllers, {operator_id: [row, ...]})."""
    ctl, op = defaultdict(list), defaultdict(list)
    for r in N.zip_rows(path, lambda n: n.lower().endswith('.txt'), '|'):
        if r.get('OPERATOR_ID'):
            op[r['OPERATOR_ID']].append(r)
        if (r.get('CONTROLLER_TYPE') or '').upper() != 'PERSON' and r.get('CONTROLLER_ID'):
            ctl[r['CONTROLLER_ID']].append(r)
    return ctl, op


def stints(rows, who):
    """{mine_id: (since, [[from, to], ...])} for one company: when its current stint at each mine began, and any
    earlier ones. MSHA writes 01/01/1950 when it has no start date; N.iso makes that None (unknown), never a guess."""
    since, ended = {}, defaultdict(set)
    for r in rows:
        m, a, b = r.get('MINE_ID'), N.iso(r.get(who + '_START_DT')), (r.get(who + '_END_DT') or '').strip()
        if b:
            ended[m].add((a, N.iso(b)))
        else:
            since[m] = min(filter(None, (since.get(m), a)), default=None)
    return {m: (since.get(m), [list(x) for x in sorted(ended.get(m, ()), key=lambda x: (x[1] or '', x[0] or ''))])
            for m in set(since) | set(ended)}


def family_money(ms):
    """Totals for a corporate family page, each record counted once (pages of one company can share a record)."""
    ue, pac, cl = {}, {}, {}
    for m in ms:
        for r in (m.get('usas') or {}).get('recipients', []):
            ue[r['uei']] = r
        for p in m.get('fec') or []:
            pac[p['id']] = p
        for c in m.get('lda') or []:
            cl[c['id']] = c
    out = {}
    if ue:
        fy = {}
        for r in ue.values():
            for y, v in r['fy'].items():
                t = fy.setdefault(y, {'contracts': 0, 'assistance': 0})
                t['contracts'] = round(t['contracts'] + v['contracts'], 2)
                t['assistance'] = round(t['assistance'] + v['assistance'], 2)
        out['usas'] = {'recipients': len(ue), 'fy': fy}
    if pac:
        out['fec'] = [{'id': p['id'], 'name': p['name'], 'url': p['url'],
                       'to_candidates': {cy: c['to_candidates'] for cy, c in p['cycles'].items()}} for p in pac.values()]
    if cl:
        # never added together: a company's own (in-house) spending report already includes what it pays outside firms
        tot = {'in_house': {}, 'firms': {}}
        for c in cl.values():
            t = tot['in_house' if c['in_house'] else 'firms']
            for y, v in c['years'].items():
                t[y] = round(t.get(y, 0) + v['amt'], 2)
        out['lda'] = {'clients': len(cl), **tot}
    return out


COAL_MAX = 500


def coal_by(rows):
    """{status: permits} over every matched permit (the page lists the first COAL_MAX)."""
    out = defaultdict(int)
    for r in rows:
        out[r['status']] += 1
    return dict(out)


def coal_link(nodes, rows, cache, cols, groups):
    """{page key: [permit, ...]}. Two ways, and the page says which: 'mine' = the permit carries the MSHA ID of a mine this
    company runs or controls now; 'name' = the permit holder has the page's legal name (legal form kept) and the page has mines
    or facilities in that state, and no other company here does (tpc-match-1.0)."""
    if not cols.get('coal'):
        return {}
    p = os.path.join(cache, 'coal_no_county.json')
    if os.path.exists(p):
        rows = rows + [dict(zip(cols['coal'], x), fips=None) for x in json.load(open(p, encoding='utf-8'))]
    company = lambda k: groups[k]['lead'] if k in groups else k  # noqa: E731
    by_mine, by_name = defaultdict(set), defaultdict(set)
    for k, n in nodes.items():
        for m in n.get('mines') or ():
            by_mine[m].add(k)
        for x in registry.keys_of(n['names']):
            for st in n['states']:
                by_name[x, st].add(k)
    out = defaultdict(list)
    for r in rows:
        r = {k: v for k, v in r.items() if k not in ('lon', 'lat', 'updated')}
        hit = {k: 'mine' for k in by_mine.get(r['msha'], ())}
        named = {k for x in registry.keys_of([r['name']]) for k in by_name.get((x, r['state']), ())}
        if len({company(k) for k in named}) == 1:
            hit.update({k: 'name' for k in named})
        for k, via in hit.items():
            out[k].append(dict(r, via=via))
    order = {s: i for i, s in enumerate(('active', 'inactive', 'revoked', 'abandoned', 'none', 'interim', 'released'))}
    for v in out.values():
        v.sort(key=lambda r: (order.get(r['status'], 9), r['state'], r['permit']))
    return dict(out)


LAND_ORDER = {'pending': 0, 'authorized': 1, 'interim': 2, 'closed': 3}


def land_link(nodes, rows, cache, cols, groups):
    """{page key: [federal land case, ...]}: the holder has the page's legal name (legal form kept), the page has mines or
    facilities in that state, and no other company here does (tpc-match-1.0). BLM gives no MSHA ID, so there is no other way."""
    if not cols.get('land'):
        return {}
    p = os.path.join(cache, 'land_no_county.json')
    if os.path.exists(p):
        with open(p, encoding='utf-8') as f:
            rows = rows + [dict(zip(cols['land'], x), fips=None) for x in json.load(f)]
    by_name = defaultdict(set)
    for k, n in nodes.items():
        for x in registry.keys_of(n['names']):
            for st in n['states']:
                by_name[x, st].add(k)
    out = defaultdict(list)
    for r in rows:
        named = {k for x in registry.keys_of([r['name']]) for k in by_name.get((x, r['state']), ())}
        if len({groups[k]['lead'] if k in groups else k for k in named}) == 1:
            for k in named:
                out[k].append({c: v for c, v in r.items() if c not in ('lon', 'lat')})
    for v in out.values():
        v.sort(key=lambda r: (LAND_ORDER[r['status']], r['kind'] != 'plan', r['state'], r['case']))
    return dict(out)


def epa_link(nodes, sites, cases, groups, rest=None):
    """{page key: {'sites': [...], 'cases': [...]}}: EPA sites whose owner, operator or parent on EPA's record has the page's
    legal name (legal form kept) in a state where the page has records, and EPA cases naming it as a party there; only when no
    other company here fits (tpc-match-1.0). rest, if given, collects what is left: {'sites': [row], 'cases': [(party, case)]}, and
    'who', which gives the pages a name in some states belongs to."""
    by_name = defaultdict(set)
    for k, n in nodes.items():
        for x in registry.keys_of(n['names']):
            for st in n['states']:
                by_name[x, st].add(k)
    known = {x for x, _ in by_name}
    memo = {}

    def who(name, states):
        if name not in memo:
            memo[name] = registry.keys_of([name]) & known
        hit = {k for x in memo[name] for st in states for k in by_name.get((x, st), ())}
        return hit if len({groups[k]['lead'] if k in groups else k for k in hit}) == 1 else ()
    out = defaultdict(lambda: {'sites': [], 'cases': []})
    for s in sites:
        hit = who(s['owner'], (s['state'],))
        for k in hit:
            out[k]['sites'].append(s)
        if rest is not None and not hit:
            rest['sites'].append(s)
    if rest is not None:
        rest['who'] = who
    for c in cases:
        me = defaultdict(list)
        for p in c['parties']:
            hit = who(p, c['states'])
            for k in hit:
                me[k].append(p)
            if rest is not None and not hit:
                rest['cases'].append((p, c))
        for k, mine in me.items():                    # this company's own name first: some cases have hundreds of parties
            out[k]['cases'].append(dict({a: b for a, b in c.items() if a != 'states'}, parties=mine + [p for p in c['parties'] if p not in mine]))
    for v in out.values():
        v['sites'].sort(key=lambda s: (-(s.get('level') or 0), -(s.get('penalties_5y') or 0), -(s.get('qtrs_nc') or 0), s.get('name') or ''))
        v['cases'].sort(key=lambda c: (c['year'] or 0, c['case']), reverse=True)
    return dict(out)


OSHA_MAX = 500
# the Labor Department's two files and Medicare's nursing homes: each row's number and date, and what is added up on a page
LABOR = {'osha': ('insp', 'date', ('viol', 'serious', 'willful', 'repeat', 'open', 'penalty', 'deaths')),
         'wage': ('case', 'end', ('viol', 'workers', 'back', 'penalty', 'minors')),
         'nuke': ('id', 'date', ('viol', 'site', 'counted')),                  # nuclear (NRC, EIA): one row per plant it runs or owns, one per enforcement action that names it
         'well': ('id', 'date', ('wells', 'active', 'idle', 'orphan', 'plugged', 'new', 'other', 'first')),      # oil and gas wells (state files): one row per county and company
         'plant': ('id', 'date', ('run', 'own', 'run_mw', 'own_mw', 'co2')),      # power plants (EIA, eGRID): one row per plant and company
         'rail': ('id', 'date', ('trains', 'crossings', 'cost', 'dead', 'wdead', 'tdead', 'injured', 'whurt')),      # railroads (FRA): one row per accident, and one per state with the casualty totals
         'truck': ('id', 'date', ('crashes', 'fatal', 'dead', 'injured', 'insp', 'iviol', 'ioos')),      # trucks and buses (FMCSA): one row per carrier with its totals, and one per deadly crash or spill
         'labor': ('id', 'date', ('open', 'remedy', 'fired', 'refuse')),      # unfair labor charges (NLRB): one row per charge
         'health': ('id', 'date', ('hospitals', 'agencies', 'hospices', 'low', 'cuts', 'warns')),      # hospitals and the like (Medicare): one row per provider and company
         'ban': ('id', 'date', ('health', 'federal')),      # companies barred from federal work or health programs: one row per ban
         'nonprofit': ('id', 'date', ('orgs', 'revenue', 'leaders', 'lobby')),      # nonprofits (IRS): one row per organization
         'court': ('id', 'date', ('cases', 'open', 'mass', 'group', 'gov', 'won')),      # federal lawsuits (FJC): one row per kind of suit and court state, with totals
         'raise': ('id', 'date', ('raises', 'sold', 'insiders')),      # private fundraising (SEC Form D): one row per offering
         'bank': ('id', 'date', ('banks', 'orders', 'fine', 'complaints', 'late', 'paid')),      # banks and lenders: one row per bank, order, and company's complaint totals
         'recall': ('id', 'date', ('recalls', 'serious', 'letters', 'open')),      # FDA recalls and warning letters: one row each
         'goods': ('id', 'date', ('recalls', 'cars', 'deadly', 'stop', 'asked', 'penalties', 'fine')),      # product and car recalls, product safety penalties: one row each
         'trade': ('id', 'date', ('orders', 'compete', 'deceive')),      # FTC consent orders: one row each
         'state': ('id', 'date', ('orders', 'judgments', 'fine')),      # state environmental orders: one row each
         'seccase': ('id', 'date', ('cases', 'court', 'admin')),      # SEC cases: one row each
         'meat': ('id', 'date', ('plants', 'slaughter', 'over')),      # meat, poultry and egg plants: one row each
         'pipe': ('id', 'date', ('spills', 'sig', 'killed', 'hurt', 'bbl', 'cost', 'cases', 'fine', 'miles', 'services')),      # pipelines (PHMSA): one row per accident, enforcement case and state gas system
         'care': ('ccn', 'fined', ('harm', 'ij', 'fined', 'abuse'))}       # nursing homes (Medicare): one row per home and company
CARE_MAX = 400
STORE_NO = re.compile(r'[\s,]*#\s*\d+$')         # 'MENARDS INC #3102': the number is a store's, not part of the company's name


def labor_sort(v, sect):
    """What was cited first, then the clean ones, each newest first."""
    i, d, _ = LABOR[sect]
    v.sort(key=lambda r: (r[d], r[i]), reverse=True)
    if sect == 'well':                 # most wells first
        v.sort(key=lambda r: (-r['wells'] - r['first'], r['id']))
        return v
    if sect == 'plant':                # biggest first, working ones before planned ones
        v.sort(key=lambda r: (-r['mw'], -r['new_mw'], r['id']))
        return v
    if sect == 'health':               # the ones it owns or runs before the ones it only lends to or serves, hospitals first
        v.sort(key=lambda r: (not r['stake'], 'HAS'.index(r['kind']), not r['viol'], r['state'], r['id']))
        return v
    if sect == 'bank':                 # complaint totals, then its banks (biggest first), then orders, newest first
        v.sort(key=lambda r: ('TKA'.index(r['what']), -(r['assets'] or 0)))
        return v
    if sect == 'court':                # the most suits first
        v.sort(key=lambda r: (-r['cases'], r['id']))
        return v
    if sect == 'nonprofit':            # biggest first
        v.sort(key=lambda r: (-r['revenue'], r['id']))
        return v
    if sect == 'truck':                # each carrier's totals, most crashes first, then the crashes, newest first
        v.sort(key=lambda r: (r['what'] != 'P', -r['crashes']))
        return v
    if sect == 'rail':                 # its totals by state, then the serious accidents, each newest first
        v.sort(key=lambda r: (r['what'] != 'P', -r['dead'] - r['injured'], not r['viol']))
        return v
    if sect == 'pipe':                 # its gas systems, then the serious records, each newest first
        v.sort(key=lambda r: (r['what'] != 'S', -r['miles'], not r['viol']))
        return v
    v.sort(key=lambda r: not (r['stake'] if sect == 'care' else r['site'] if sect == 'nuke' else r['viol'] or r.get('deaths')))
    return v


def osha_link(rows, who, eco, words, rest=None, sect='osha'):
    """{page key: [inspection, ...]}: the employer has the page's legal name (legal form kept) in a state where the page has records, and no
    other company here does (tpc-match-1.0). who: epa_link's; a name none of those pages has goes to the page of the EPA name, by the same rule.
    A row with no state of its own can say which states its operator is in ('states', pipelines).
    rest, if given, collects what is left: 'rows': [(legal key, name, inspection)], and 'at': {(name, state): legal key or page keys}."""
    out, memo = defaultdict(list), {}
    for r in rows:
        k = r['name'], r.get('states') or r['state']
        if k not in memo:
            sts = tuple(k[1].split()) or ('',)
            nm = STORE_NO.sub('', r['name'])
            hit, x = who(nm, sts), None
            if not hit and (x := EC.legal(nm, sts, words)):
                e = EC.key_of(x)
                hit = {e} if e in eco and eco[e]['states'] & set(sts) else ()
            memo[k] = sorted(hit), x, nm
        hit, x, nm = memo[k]
        for p in hit:
            out[p].append(r)
        if rest is not None and x and not hit:
            rest['rows'].append((x, nm, r))
    if rest is not None:
        rest['at'] = {k: hit or x for k, (hit, x, _) in memo.items()}
    for v in out.values():
        labor_sort(v, sect)
    return dict(out)


def total(v):
    """A sum; megawatts keep one decimal. An amount the record doesn't give adds nothing."""
    s = sum(x or 0 for x in v)
    return round(s, 1) if isinstance(s, float) else s


def osha_block(v, most, sect='osha'):
    """Totals over every matched inspection (or wage case), and the first ones as a table."""
    c = list(v[0]) if v else []
    w = v
    if sect == 'health':              # the same: 'cited' is how many it owns or runs
        w = [r for r in v if r['stake']]
    if sect == 'care':                # a lender's or supplier's page never adds up the fines of homes it doesn't own or run
        w, most = [r for r in v if r['stake']], CARE_MAX
    return dict({'cols': c, 'rows': [[r[k] for k in c] for r in v[:most]], 'total': len(v), 'cited': len(w) if sect in ('care', 'health') else sum(1 for r in v if r['viol']), 'states': sorted({r['state'] for r in v if r['state']})},
                **{k: total(r[k] for r in w) for k in LABOR[sect][2]})


def build(nat, cache, sec_dir=None, gleif=None, money_in=None, reg_files=None):
    meta = json.load(open(os.path.join(nat, 'meta.json'), encoding='utf-8'))
    cols = meta['cols']
    F, M, T = ({c: i for i, c in enumerate(cols[k])} for k in ('fac', 'mines', 'tri'))
    idx = {r[0]: r for r in json.load(open(os.path.join(nat, 'counties.json'), encoding='utf-8'))['rows']}
    ctl, op, par = defaultdict(list), defaultdict(list), defaultdict(list)
    names, variants = {}, defaultdict(set)
    fac_by_frs = {}
    mine_fips = {}
    coal_rows, land_rows, own_rows, case_rows = [], [], [], {}
    for f in sorted(idx):
        d = json.load(open(os.path.join(nat, 'c', f + '.json'), encoding='utf-8'))
        st = idx[f][2]
        for x in d.get('fac') or []:
            fac_by_frs.setdefault(x[F['frs']], (f, x))
        coal_rows += [dict(zip(cols['coal'], x), fips=f) for x in d.get('coal') or []]
        land_rows += [dict(zip(cols['land'], x), fips=f) for x in d.get('land') or []]
        for frs, roles, nm, _ in d.get('own') or []:
            s = fac_by_frs[frs][1]
            own_rows.append({'frs': frs, 'name': s[F['name']], 'fips': f, 'state': st, 'roles': roles, 'owner': nm, 'active': s[F['active']], 'level': s[F['level']],
                             'qtrs_nc': s[F['qtrs_nc']], 'penalties_5y': s[F['penalties_5y']]})
        for x in d.get('cases') or []:
            c = dict(zip(cols['cases'], x))
            if c['parties']:
                old = case_rows.setdefault(c['case'], dict({k: v for k, v in c.items() if k != 'frs'}, fips=[], states=set()))
                old['fips'].append(f)
                old['states'].add(st)
        for x in d.get('mines') or []:
            mine_fips[x[M['id']]] = f
            row = {'id': x[M['id']], 'name': x[M['name']], 'fips': f, 'state': st, 'kind': x[M['kind']], 'type': x[M['type']],
                   'status': x[M['status']], 'operator': x[M['operator']], 'operator_id': x[M['operator_id']],
                   'operator_person': 1 if x[M['operator_person']] else 0,
                   'controller': None if x[M['controller_person']] else x[M['controller']],
                   'controller_id': None if x[M['controller_person']] else x[M['controller_id']],
                   'citations': x[M['citations']], 'sig_sub': x[M['sig_sub']], 'last5': x[M['last5']],
                   'proposed': x[M['proposed']], 'paid': x[M['paid']], 'last_citation': x[M['last_citation']]}
            if real_id(x[M['controller_id']]) and not x[M['controller_person']]:
                ctl[x[M['controller_id']]].append(row)
                names['c-' + x[M['controller_id']]] = x[M['controller']]
                variants['c-' + x[M['controller_id']]].add(x[M['controller']])
            if real_id(x[M['operator_id']]) and not x[M['operator_person']]:
                op[x[M['operator_id']]].append(row)
                names['o-' + x[M['operator_id']]] = x[M['operator']]
                variants['o-' + x[M['operator_id']]].add(x[M['operator']])
        for x in d.get('tri') or []:
            if x[T['parent']]:
                par[slug(x[T['parent']])].append((f, st, x))
                names['p-' + slug(x[T['parent']])] = x[T['parent']]
                variants['p-' + slug(x[T['parent']])].add(x[T['parent']])
    hist, op_hist = {}, {}
    p_hist = os.path.join(cache, 'ControllerOperatorHistory.zip')
    if os.path.exists(p_hist):
        hist, op_hist = history(p_hist)
    when = {'c-' + k: stints(hist.get(k, ()), 'CONTROLLER') for k in ctl}
    when.update({'o-' + k: stints(op_hist.get(k, ()), 'OPERATOR') for k in op})
    began = lambda key, mine: when.get(key, {}).get(mine, (None, []))
    out_dir = os.path.join(nat, 'fam')
    shutil.rmtree(out_dir, ignore_errors=True)       # no stale pages from an earlier run
    os.makedirs(out_dir)
    pick = lambda ks: {k: meta['sources'][k] for k in ks if k in meta['sources']}
    src_m, src_p = pick(('msha_mines', 'msha_history', 'msha_viol')), pick(('tri', 'echo', 'npdes_eff'))
    stats = defaultdict(int)

    def mine_totals(rows):
        return {'mines': len(rows), 'active': sum(1 for r in rows if r['status'] == 'Active'),
                'states': sorted({r['state'] for r in rows}), 'counties': len({r['fips'] for r in rows}),
                'citations': sum(r['citations'] or 0 for r in rows), 'sig_sub': sum(r['sig_sub'] or 0 for r in rows),
                'last5': sum(r['last5'] or 0 for r in rows), 'proposed': sum(r['proposed'] or 0 for r in rows),
                'paid': sum(r['paid'] or 0 for r in rows)}

    def table(rows):
        """[dict, ...] -> {'cols': [...], 'rows': [[...], ...]} (smaller files; the site turns rows back into objects)."""
        if not rows:
            return {'cols': [], 'rows': []}
        c = list(rows[0])
        return {'cols': c, 'rows': [[r.get(k) for k in c] for r in rows]}

    has = {}                                          # {page: the kinds of record it has}, for the search filter
    any_of = lambda ks: ''.join(sorted(set().union(*(has.get(k, '') for k in ks))))  # noqa: E731
    sup, keys, pages = privacy.load_suppressions(), set(), {}
    # Phase C step 2: which pages are one company (companies.py, the engine's legal-name rules)
    nodes = {}
    for cid, rows in ctl.items():
        nodes['c-' + cid] = {'name': names['c-' + cid], 'names': variants['c-' + cid], 'states': {r['state'] for r in rows},
                             'links': {'o-' + r['operator_id'] for r in rows if real_id(r['operator_id']) and not r['operator_person']}}
    for oid, rows in op.items():
        nodes['o-' + oid] = {'name': names['o-' + oid], 'names': variants['o-' + oid], 'states': {r['state'] for r in rows},
                             'links': {'c-' + r['controller_id'] for r in rows if real_id(r['controller_id'])}}
    for pid, items in par.items():
        nodes['p-' + pid] = {'names': variants['p-' + pid], 'states': {st for _, st, _ in items}, 'links': set()}
    groups, maybe = companies.join(nodes)
    # Phase C step 3: global company register (GLEIF LEI) and SEC filers, and through them corporate families
    for k, n in nodes.items():
        rows = (ctl if k[0] == 'c' else op).get(k[2:], []) if k[0] in 'co' else []
        n['mines'] = {r['id'] for r in rows}
        n['active'] = {r['id'] for r in rows if r['status'] == 'Active'}
        # states where it has something running or idle: an abandoned mine says nothing about a company registered there today
        n['live_states'] = n['states'] if k[0] == 'p' else {r['state'] for r in rows if r['status'] and 'abandon' not in r['status'].lower()}
    # only the name the page shows: MSHA can file several companies' names under one ID, and another one's home state isn't this one's
    shown = {k: dict(n, names={names[k]}) for k, n in nodes.items()}
    p_loose = os.path.join(cache, 'cases_no_county.json')
    if cols.get('cases') and os.path.exists(p_loose):
        with open(p_loose, encoding='utf-8') as fh:
            for st, x in json.load(fh):
                c = dict(zip(cols['cases'], x))
                if c['parties'] and st:
                    case_rows.setdefault(c['case'], dict({k: v for k, v in c.items() if k != 'frs'}, fips=[], states={st}))
    rest = {'sites': [], 'cases': []}
    epa = epa_link(shown, own_rows, case_rows.values(), groups, rest)
    # names only EPA's records have (epa_companies.py): each gets its own page, never joined to these
    eco = EC.gather(rest, EC.county_words(idx.values()))
    by_legal = defaultdict(set)
    for k, n in shown.items():
        for x in registry.keys_of(n['names']):
            by_legal[x].add(groups[k]['lead'] if k in groups else k)
    wtwins = defaultdict(list)
    twins = defaultdict(list)                   # an existing page -> the leftover page of the same legal name
    for k, p in eco.items():
        p['same'] = sorted(by_legal.get(p['legal'], ()))
        for t in p['same']:
            twins[t].append(k)
        names[k] = p['name']
    labor, left, lcols, only = {}, {}, {}, {}
    for sect in LABOR:
        labor[sect], left[sect], p = {}, {'rows': [], 'at': {}}, os.path.join(cache, sect + '_rows.json.gz')
        if cols.get(sect) and os.path.exists(p):
            with gzip.open(p, 'rt', encoding='utf-8') as fh:
                o = json.load(fh)
            labor[sect] = osha_link((dict(zip(o['cols'], x)) for x in o['rows']), rest['who'], eco, EC.county_words(idx.values()), left[sect], sect)
            stats[sect + '_rows'] = len({r[LABOR[sect][0]] for v in labor[sect].values() for r in v})
            stats[sect + '_links'] = sum(map(len, labor[sect].values()))
            lcols[sect] = o['cols']
            del o
        stats[sect + '_pages'] = len(labor[sect])
    if lcols:
        only = OC.gather(**{t: v.pop('rows') for t, v in left.items()})          # employers no page here covers
        for k, p in only.items():
            names[k] = p['name']
            e = EC.key_of(p['legal'])
            p['same'] = sorted(by_legal.get(p['legal'], ())) + [e] * (e in eco)
            for t in p['same']:
                wtwins[t].append(k)
    # The pages that are only a name (EPA's records; Labor Department, Medicare, nuclear, state well, power plant and pipeline records). `alone`: see corporate.unique_match.
    bare = {k: {'names': {p['name']}, 'states': p['states'], 'live_states': p['states'], 'alone': True} for k, p in [*eco.items(), *only.items()]}
    single = {k: bare[k] for k, p in [*eco.items(), *only.items()] if not p['same']}
    sec = corporate.load_sec(sec_dir) if sec_dir and os.path.isdir(os.path.join(sec_dir, 'c')) else None
    # A name-only page is tied to a register entry or SEC filer only if that name is the only one of its kind there. One that shares
    # its name with an existing page is left to that page.
    corp, cfam = corporate.link(dict(nodes, **single), sec, gleif)
    if sec:
        sm = json.load(open(os.path.join(sec_dir, 'meta.json'), encoding='utf-8'))
        meta['sources']['sec_ex'] = {'title': 'SEC EDGAR: listed companies, annual-report subsidiaries (Exhibit 21), mine-safety exhibits (Exhibit 95)',
                                     'url': 'https://www.sec.gov/edgar/search/', 'pulled': sm.get('as_of'), 'raw_published': True,
                                     'sha256': __import__('hashlib').sha256(open(os.path.join(sec_dir, 'index.json'), 'rb').read()).hexdigest(),
                                     'note': f"{sm.get('companies')} companies, built by home/sec_national.py (sec-data branch)"}
    if gleif:
        meta['sources'].update(gleif.get('meta', {}))
    # State registers (registry.REG): where the company was formed
    regs, rstats = {}, {}
    wanted = {x for n in [*shown.values(), *single.values()] for x in registry.keys_of(n['names'])}
    for st, (path, src) in (reg_files or {}).items():
        regs[st] = registry.load(st, path, wanted)
        meta['sources']['reg_' + st.lower()] = src
    reg, rstats = registry.link(shown, regs, corp, groups)
    nreg, nrstats = registry.link(single, regs, corp)
    reg.update(nreg)
    # Phase C step 4: federal awards (USAspending), company PACs (FEC), lobbying (LDA)
    money_in = money_in or {}
    mon, mstats = money.link(nodes, corp, groups, money_in.get('usas'), money_in.get('fec'), money_in.get('lda'), bare)
    for v in mon.values():             # a sole proprietorship under a person's name is never listed as a SAM.gov child
        u = v.get('usas')
        if u and u['sam_children']:
            u['sam_children'] = [r for r in u['sam_children'] if not N.is_person(r['name'])]
    meta['sources'].update(money_in.get('meta', {}))
    coal = coal_link(shown, coal_rows, cache, cols, groups)
    stats['coal_pages'] = len(coal)
    land = land_link(shown, land_rows, cache, cols, groups)
    stats['land_pages'] = len(land)
    stats['epa_site_pages'] = sum(1 for v in epa.values() if v['sites'])
    stats['epa_case_pages'] = sum(1 for v in epa.values() if v['cases'])
    src_l = {t: sources(meta, t) for t in LABOR}
    # companies EPA's record names at the same site
    at, lead_of = defaultdict(list), lambda k: groups[k]['lead'] if k in groups else k
    for k, v in epa.items():
        for s in v['sites']:
            at[s['frs']].append((lead_of(k), s['roles'], s))
    for k, p in eco.items():
        for s in p['sites']:
            at[s['frs']].append((k, s['roles'], s))
    pairs = EC.together(at)
    beside = defaultdict(list)
    for (a, b), e in pairs.items():
        beside[a].append((b, e))
    for v in beside.values():
        v.sort(key=lambda x: (-x[1]['k'], names[x[0]]))
    MKEYS = [k for k in ('usas', 'fec', 'lda') if k in meta['sources']]
    if money_in.get('lda_issues'):
        meta['lda_issues'] = money_in['lda_issues']
    ref = lambda k: {'key': k, 'name': names[k], 'kind': companies.KIND[k[0]]}

    def near(key, obj):
        """The companies named at the same EPA sites, and the pages with the same legal name that nothing ties to this one."""
        if lead_of(key) == key and beside.get(key):
            v = beside[key]
            obj['beside'] = [dict(ref(b), sites=e['k'], mine=e['m']['a'], theirs=e['m']['b'], frs=e['m']['frs'], site=e['m']['name'], fips=e['m']['fips']) for b, e in v[:EC.WITH_MAX]]
            obj['beside_total'] = len(v)
        same = only[key]['same'] if key in only else (eco[key]['same'] if key in eco else twins.get(key, [])) + wtwins.get(key, [])
        if same:
            obj['same_name'] = [dict(ref(k), **({'sites': len(eco[k]['sites']), 'cases': len(eco[k]['cases']), 'states': sorted(eco[k]['states'])} if k in eco else {'inspections': len(only[k]['osha']), 'wage_cases': len(only[k]['wage']), 'homes': len(only[k]['care']), 'nuclear': len(only[k]['nuke']), 'wells': sum(r['wells'] + r['first'] for r in only[k]['well']), 'plants': len(only[k]['plant']), 'pipelines': len(only[k]['pipe']), 'more': {t: len(only[k][t]) for t in LATER if only[k][t]}, 'states': sorted(only[k]['states'])} if k in only else {})) for k in same]

    def tie(key, obj, flat=False):
        """What the registers, SEC filings, awards, PAC and lobbying records say, where matched, with their sources."""
        def src(ks):
            obj['sources'] = dict(obj['sources'], **{k: 1 if flat else meta['sources'][k] for k in ks if k in meta['sources']})
        if key in corp:
            c = dict(corp[key])
            fids = c.pop('families', [])
            if fids:
                c['families'] = [{'id': f, 'name': cfam[f]['name'], 'pages': len(cfam[f]['members'])} for f in fids]
            obj['corporate'] = c
            src([k for k in meta['sources'] if k.startswith('gleif_') or k == 'sec_ex'])
        if key in reg:
            obj['registry'] = reg[key]
            src(['reg_' + x['state'].lower() for x in reg[key]])
        if key in mon:
            obj['money'] = mon[key]
            src(MKEYS)

    def write(key, obj):
        """Apply privacy suppressions (file 'family.json', and the county rules, since these rows come from the same
        records), turn row lists into tables, write. A record-scope match on the page itself drops the page."""
        if key in groups:
            g = groups[key]
            obj['company'] = {'lead': g['lead'], 'members': [ref(k) for k in g['members']],
                              'why': [{'a': x, 'b': y, 'why': w} for x in g['members'] for y, w in g['why'][x].items() if x < y],
                              'rule': g['algo']}
            stats['joined'] += 1
        if key in maybe:
            obj['maybe'] = [dict(ref(m['key']), why=m['why']) for m in maybe[key]]
        tie(key, obj)
        stats['corp'] += key in corp
        if key in coal:
            obj['coal'] = coal[key]
            obj['sources'] = dict(obj['sources'], osmre=meta['sources']['osmre'])
        if key in land:
            obj['land'] = land[key]
            obj['sources'] = dict(obj['sources'], **{k: v for k, v in meta['sources'].items() if k.startswith('blm_')})
        if key in epa:
            if epa[key]['sites']:
                obj['epa_sites'] = epa[key]['sites']
            if epa[key]['cases']:
                obj['epa_cases'] = epa[key]['cases']
            obj['sources'] = dict(obj['sources'], **{k: v for k, v in meta['sources'].items() if k in ('frs_org', 'epa_cases', 'echo')})
        for sect in LABOR:
            if key in labor[sect]:
                obj[sect] = labor[sect][key]
                obj['sources'] = dict(obj['sources'], **src_l[sect])
        near(key, obj)
        if sup:
            box = [obj]
            for fname in ('county.json', 'family.json'):
                for sid, c in privacy.apply_suppressions(box, fname, sup).items():
                    stats['sup:' + sid] += c
            if not box or obj['kind'] == 'operator' and not obj['mines']:      # its only mine is suppressed: no page
                return
        pages[key] = links.light(obj)
        for k in ('mines', 'past', 'facilities'):
            if k in obj:
                obj[k] = table(obj[k])
        if obj.get('coal'):
            obj['coal'] = dict(table(obj['coal'][:COAL_MAX]), total=len(obj['coal']), by=coal_by(obj['coal']))
        if obj.get('land'):
            obj['land'] = dict(table(obj['land'][:COAL_MAX]), total=len(obj['land']), by=coal_by(obj['land']))
        for sect in LABOR:
            if obj.get(sect):
                obj[sect] = osha_block(obj[sect], OSHA_MAX, sect)
        if obj.get('epa_sites'):
            v = obj['epa_sites']
            obj['epa_sites'] = dict(table(v[:COAL_MAX]), total=len({s['frs'] for s in v}), rows_total=len(v), flagged=len({s['frs'] for s in v if s['level']}))
        if obj.get('epa_cases'):
            v = obj['epa_cases']
            obj['epa_cases'] = dict(table(v[:COAL_MAX]), total=len(v), alone=sum(1 for c in v if len(c['parties']) == 1 and not c['others']),
                                    federal_alone=sum(c['federal'] or 0 for c in v if len(c['parties']) == 1 and not c['others']))
        has[key] = OC.has(obj)
        with open(os.path.join(out_dir, key + '.json'), 'w', encoding='utf-8') as fh:
            json.dump(obj, fh, separators=(',', ':'), ensure_ascii=False)
        stats[key[0]] += 1
        keys.add(key)

    def before(hrows, who, now):
        """Mines a company no longer has, newest end first, one row per stint."""
        out, seen = [], set()
        for h in sorted(hrows, key=lambda h: N.iso(h.get(who + '_END_DT')) or '', reverse=True):
            k = (h.get('MINE_ID'), N.iso(h.get(who + '_START_DT')))
            if k[0] in now or k in seen:
                continue
            seen.add(k)
            out.append({'id': k[0], 'name': N.clean(h.get('MINE_NAME')), 'fips': mine_fips.get(k[0]), 'from': k[1],
                        'to': N.iso(h.get(who + '_END_DT')), 'status': h.get('MINE_STATUS') or None})
            if who == 'CONTROLLER':
                out[-1]['operator'] = N.clean(h.get('OPERATOR_NAME'))
        return out

    def dated(rows, me, other, idcol, col):
        """Each mine row plus when this company's stint began, its earlier stints there, and when the other side's began."""
        return [dict(r, since=began(me, r['id'])[0], earlier=began(me, r['id'])[1] or None,
                     **{col: began(other + str(r[idcol]), r['id'])[0]}) for r in rows]

    for cid, rows in ctl.items():
        rows.sort(key=lambda r: (r['status'] != 'Active', -(r['citations'] or 0)))
        past_u = before(hist.get(cid, []), 'CONTROLLER', {r['id'] for r in rows})
        for p in past_u:
            p['operator_person'] = 1 if N.is_person(p['operator']) else 0
        ops = defaultdict(int)
        for r in rows:
            if real_id(r['operator_id']) and not r['operator_person']:
                ops[(r['operator_id'], r['operator'])] += 1
        write('c-' + cid, {'kind': 'controller', 'id': cid, 'name': names['c-' + cid], 'as_of': meta['built'], 'sources': src_m,
                           'totals': mine_totals(rows), 'mines': dated(rows, 'c-' + cid, 'o-', 'operator_id', 'op_since'), 'past': past_u[:500], 'past_total': len(past_u),
                           'operators': [{'id': k[0], 'name': k[1], 'mines': v} for k, v in sorted(ops.items(), key=lambda kv: -kv[1])]})
    for oid, rows in op.items():
        rows.sort(key=lambda r: (r['status'] != 'Active', -(r['citations'] or 0)))
        past_u = before(op_hist.get(oid, []), 'OPERATOR', {r['id'] for r in rows})
        write('o-' + oid, {'kind': 'operator', 'id': oid, 'name': names['o-' + oid], 'as_of': meta['built'], 'sources': src_m,
                           'totals': mine_totals(rows), 'mines': dated(rows, 'o-' + oid, 'c-', 'controller_id', 'ctl_since'),
                           'past': past_u[:500], 'past_total': len(past_u)})
    for pid, items in par.items():
        facs = []
        for f, st, x in items:
            site = fac_by_frs.get(x[T['frs']]) if x[T['frs']] else None
            sx = site[1] if site else None
            facs.append({'tri': x[T['tri']], 'frs': x[T['frs']], 'name': x[T['name']], 'fips': f, 'state': st, 'city': x[T['city']],
                         'year': x[T['year']], 'lbs': x[T['lbs']], 'carcinogen_lbs': x[T['carcinogen_lbs']], 'pfas': x[T['pfas']],
                         'chemicals': x[T['chemicals']], 'foreign_parent': x[T['foreign_parent']],
                         'epa': None if not sx else {'level': sx[F['level']], 'flags': [fl if isinstance(fl, str) else fl for fl in (sx[F['flags']] or [])],
                                                     'qtrs_nc': sx[F['qtrs_nc']], 'formal_5y': sx[F['formal_5y']],
                                                     'penalties_5y': sx[F['penalties_5y']], 'status': sx[F['status']],
                                                     'readings_over_limits': sum(e['exceedances'] for e in (sx[F['dmr']] or [])) if 'dmr' in F else None,
                                                     'permits': sx[F['permits']] if 'permits' in F else None}})
        facs.sort(key=lambda r: -(r['lbs'] or 0))
        ep = [r['epa'] for r in facs if r['epa']]
        tot = {'facilities': len(facs), 'states': sorted({r['state'] for r in facs}), 'counties': len({r['fips'] for r in facs}),
               'lbs': sum(r['lbs'] or 0 for r in facs), 'carcinogen_lbs': sum(r['carcinogen_lbs'] or 0 for r in facs),
               'pfas_facilities': sum(1 for r in facs if r['pfas']), 'epa_linked': len(ep),
               'flagged': sum(1 for x in ep if x['level']), 'high': sum(1 for x in ep if x['level'] == 2),
               'readings_over_limits': sum(x['readings_over_limits'] or 0 for x in ep),
               'foreign_parents': sorted({r['foreign_parent'] for r in facs if r['foreign_parent']})}
        write('p-' + pid, {'kind': 'parent', 'id': pid, 'name': names['p-' + pid], 'as_of': meta['built'], 'sources': src_p,
                           'totals': tot, 'facilities': facs})
    done = {}
    src_e = pick(('frs_org', 'epa_cases', 'echo'))
    for k, p in eco.items():
        obj = {'kind': 'epa', 'id': k[2:], 'name': p['name'], 'also': p['names'], 'as_of': meta['built'], 'sources': src_e}
        near(k, obj)
        tie(k, obj)
        obj.update(epa_sites=p['sites'], epa_cases=p['cases'])
        for sect in LABOR:
            if k in labor[sect]:
                obj[sect] = labor[sect][k]
                obj['sources'] = dict(obj['sources'], **src_l[sect])
        if sup:
            box = [obj]
            for fname in ('county.json', 'family.json'):
                for sid, c in privacy.apply_suppressions(box, fname, sup).items():
                    stats['sup:' + sid] += c
            if not box or not obj['epa_sites'] and not obj['epa_cases']:
                continue
        v, cs = obj['epa_sites'], obj['epa_cases']
        obj['totals'] = EC.totals({'sites': v, 'cases': cs})
        for sect in LABOR:
            if obj.get(sect):
                obj[sect] = osha_block(obj[sect], OSHA_MAX, sect)
        one = [c for c in cs if len(c['parties']) == 1 and not c['others']]
        obj['epa_sites'] = dict(table(v[:EC.SITE_MAX]), total=len(v), rows_total=len(v), flagged=obj['totals']['flagged'])
        obj['epa_cases'] = dict(table(cs[:COAL_MAX]), total=len(cs), alone=len(one), federal_alone=sum(c['federal'] or 0 for c in one))
        pages[k] = links.light(obj)
        done[k] = obj
        keys.add(k)
    shutil.rmtree(os.path.join(nat, 'eco'), ignore_errors=True)
    EC.save(nat, done)
    has.update((k, OC.has(d)) for k, d in done.items())
    stats['e'] = len(done)
    with open(os.path.join(nat, 'names.json'), 'w', encoding='utf-8') as fh:      # the search list for these pages
        json.dump({'cols': ['id', 'name', 'sites', 'cases', 'states', 'has'], 'rows': [[k[2:], d['name'], d['totals']['sites'], d['totals']['cases'], ' '.join(d['totals']['states']), OC.has(d)]
                                                                             for k, d in sorted(done.items())]}, fh, separators=(',', ':'), ensure_ascii=False)
    wdone = {}
    for k, p in only.items():
        obj = {'kind': 'employer', 'id': k[2:], 'name': p['name'], 'also': p['names'], 'as_of': meta['built'], 'sources': {x: 1 for t in LABOR if p[t] for x in src_l[t]}}
        near(k, obj)
        tie(k, obj, True)
        for sect in LABOR:
            if p[sect]:
                obj[sect] = labor_sort(p[sect], sect)
        if sup:
            box = [obj]
            for fname in ('county.json', 'family.json'):
                for sid, c in privacy.apply_suppressions(box, fname, sup).items():
                    stats['sup:' + sid] += c
            if not box or not any(obj.get(t) for t in LABOR):
                continue
        obj['totals'] = {'states': sorted({s for t in LABOR for r in obj.get(t) or [] for s in OC.states_of(r)})}
        for sect in LABOR:
            if obj.get(sect):
                obj['totals'][sect] = Counter(r['state'] for r in obj[sect]).most_common()
                obj[sect] = osha_block(obj[sect], OC.ROWS_MAX, sect)
                del obj[sect]['cols']                  # the same for every page: kept once per bundle
            else:
                obj.pop(sect, None)
        wdone[k] = obj
        if obj.get('corporate') or obj.get('money'):              # only these can be linked to another company
            pages[k] = links.light(obj)
            keys.add(k)
    OC.save(nat, wdone, lcols)
    has.update((k, OC.has(d)) for k, d in wdone.items())
    w_of = {p['legal']: k for k, p in only.items()}
    for sect, sub in SUBS.items():
        if sect in lcols:
            at = left[sect]['at']
            stats[sect + '_named_links'] = OC.mark(nat, sub, sect, cols[sect], lambda nm, st: (lambda v: w_of.get(v) if isinstance(v, str) else lead_of(v[0]) if v else None)(at.get((nm, st))), keys | set(wdone))
        stats['w_' + sect] = sum(d[sect]['total'] for d in wdone.values() if sect in d)
    stats['w'], stats['w_multi'] = len(wdone), sum(1 for d in wdone.values() if len(d['totals']['states']) > 1)
    words = EC.county_words(idx.values())
    memo = {}

    def page_of(name, st):
        if (name, st) not in memo:
            hit = rest['who'](name, (st,))
            x = None if hit else EC.legal(name, (st,), words)
            memo[name, st] = lead_of(min(hit)) if hit else EC.key_of(x) if x else None
        return memo[name, st]
    stats['named_links'] = EC.mark(nat, cols, page_of, keys)
    stats['o_single'] = sum(1 for k, rows in op.items() if len(rows) == 1 and 'o-' + k in keys)
    kfips = {'c-' + k: {r['fips'] for r in v} for k, v in ctl.items()}
    kfips.update({'o-' + k: {r['fips'] for r in v} for k, v in op.items()})
    kfips.update({'p-' + k: {f for f, _, _ in v} for k, v in par.items()})
    kfips.update({k: {s['fips'] for s in eco[k]['sites']} for k in done})
    kfips.update({k: {r['fips'] for t in LABOR for r in only[k][t] if r.get('fips')} for k in wdone if k in corp})
    fam_rows = []
    for fid, f in cfam.items():               # one small page per corporate family (2+ of our pages)
        mem = [dict(ref(k), via=f['via'].get(k, []), lei=(corp[k].get('lei') or {}).get('lei'), sec=(corp[k].get('sec') or {}).get('cik'))
               for k in f['members'] if k in keys]
        if len(mem) < 2:
            continue
        fobj = {'kind': 'family', 'id': fid, 'name': f['name'], 'lei': f['lei'], 'cik': f['cik'], 'as_of': meta['built'],
                'members': mem, 'sources': {k: meta['sources'][k] for k in meta['sources'] if k.startswith('gleif_') or k in ['sec_ex'] + MKEYS}}
        fm = family_money([mon.get(m['key']) or {} for m in mem])
        if fm:
            fobj['money'] = fm
        with open(os.path.join(out_dir, 'f-' + fid + '.json'), 'w', encoding='utf-8') as fh:
            json.dump(fobj, fh, separators=(',', ':'), ensure_ascii=False)
        stats['f'] += 1
        has['f-' + fid] = any_of(m['key'] for m in mem)
        fam_rows.append(['family', fid, f['name'], sorted(set().union(*(kfips.get(m['key'], set()) for m in mem))), 'f-' + fid, None, None, has['f-' + fid]])
    # search.json: point each company row at its page
    sp = os.path.join(nat, 'search.json')
    s = json.load(open(sp, encoding='utf-8'))
    for c in ('page', 'company', 'records', 'has'):
        if c not in s['cols']:
            s['cols'].append(c)
    pi = s['cols'].index('page')
    for r in s['rows']:
        key = {'controller': 'c-' + str(r[1]), 'operator': 'o-' + str(r[1]), 'parent': 'p-' + slug(r[2])}.get(r[0])
        key = key if key in keys else None
        g = groups.get(key) if key else None
        r[pi:] = [key, g['lead'] if g else None, len(g['members']) if g else None, any_of(g['members']) if g else has.get(key, '')]
    s['rows'] = [r for r in s['rows'] if r[0] != 'family'] + fam_rows
    with open(sp, 'w', encoding='utf-8') as fh:
        json.dump(s, fh, separators=(',', ':'), ensure_ascii=False)
    def scrub(ms):
        for fname in ('county.json', 'family.json'):
            for sid, c in privacy.apply_suppressions(ms, fname, sup).items():
                stats['sup:' + sid] += c

    lk = links.build(pages, {k: g['lead'] for k, g in groups.items()}, hist, op_hist, scrub if sup else None, pairs)
    with open(os.path.join(nat, 'links.json'), 'w', encoding='utf-8') as fh:
        json.dump(lk, fh, separators=(',', ':'), ensure_ascii=False)
    meta['families'] = {'controllers': stats['c'], 'operators': stats['o'], 'operators_one_mine': stats['o_single'], 'with_coal_permits': stats['coal_pages'], 'with_land_cases': stats['land_pages'], 'with_osha': stats['osha_pages'], 'osha_inspections_on_pages': stats['osha_rows'],
                        'with_wage': stats['wage_pages'], 'wage_cases_on_pages': stats['wage_rows'], 'employer_wage_cases': stats['w_wage'],
                        'with_homes': stats['care_pages'], 'home_links_on_pages': stats['care_links'], 'employer_home_links': stats['w_care'], 'care_county_names_linked': stats['care_named_links'],
                        'with_nuclear': stats['nuke_pages'], 'employer_nuclear_links': stats['w_nuke'],
                        'with_plants': stats['plant_pages'], 'employer_plant_links': stats['w_plant'], 'plant_county_names_linked': stats['plant_named_links'],
                        'with_pipelines': stats['pipe_pages'], 'employer_pipeline_links': stats['w_pipe'], 'pipe_county_names_linked': stats['pipe_named_links'],
                        **{t: {'pages': stats[t + '_pages'], 'employer_links': stats['w_' + t], 'county_names_linked': stats[t + '_named_links']} for t in LATER},
                        'with_wells': stats['well_pages'], 'employer_wells': stats['w_well'], 'well_county_names_linked': stats['well_named_links'], 'wage_county_names_linked': stats['wage_named_links'],
                        'employer_names': stats['w'], 'employer_names_multi_state': stats['w_multi'], 'employer_inspections': stats['w_osha'], 'osha_county_names_linked': stats['osha_named_links'],
                        'with_epa_sites': stats['epa_site_pages'], 'with_epa_cases': stats['epa_case_pages'],
                        'parents': stats['p'], 'epa_names': stats['e'], 'epa_names_multi_state': sum(1 for d in done.values() if len(d['totals']['states']) > 1),
                        'epa_names_with_lei_or_sec': sum(1 for k in done if k in corp), 'beside': sum(1 for a, b in pairs if a < b), 'county_names_linked': stats['named_links'], 'built': meta['built'],
                        'corporate_pages': stats['f'], 'pages_with_lei_or_sec': stats['corp'],
                        'with_lei': sum(1 for v in corp.values() if 'lei' in v), 'with_sec': sum(1 for v in corp.values() if 'sec' in v),
                        'with_sec_mine_exhibit': sum(1 for v in corp.values() if 'sec_reports' in v),
                        'with_sec_subsidiary_listing': sum(1 for v in corp.values() if 'sec_parent_lists' in v),
                        'with_federal_awards': mstats.get('usas', 0), 'with_pac': mstats.get('fec', 0), 'with_lobbying': mstats.get('lda', 0),
                        'state_registers': dict(rstats, states=sorted(regs)),
                        'joined_pages': stats['joined'], 'companies_joined': len({g['lead'] for g in groups.values()}),
                        'pages_with_possible_matches': len(maybe), 'join_rule': companies.ALGO,
                        'links': len(lk['edges']), 'linked_nodes': len(lk['nodes']),
                        'suppressions_applied': {k[4:]: v for k, v in stats.items() if k.startswith('sup:')}}
    nd = [k for k in [*done, *wdone] if k in corp or k in reg or k in mon]
    meta['families']['name_pages'] = {'pages': len(done) + len(wdone), 'matched': len(nd), 'lei_or_sec': sum(1 for k in nd if k in corp), 'registers': sum(1 for k in nd if k in reg),
                                      'parent': sum(1 for k in nd if k in corp and (corp[k].get('sec_parent_lists') or {'direct', 'ultimate'} & set(corp[k].get('lei') or ()))),
                                      **{n: sum(1 for k in nd if t in mon.get(k, ())) for n, t in (('awards', 'usas'), ('pac', 'fec'), ('lobbying', 'lda'))},
                                      'register_disagrees': nrstats.get('home_state_disagrees', 0)}
    with open(os.path.join(nat, 'meta.json'), 'w', encoding='utf-8') as fh:
        json.dump(meta, fh, separators=(',', ':'), ensure_ascii=False)
    N.log('Family pages:', meta['families'])
    return meta['families']


def load_registers(cache):
    """Each state's register on its own: one being down never blocks the other, or the build."""
    out = {}
    for st in registry.REG:
        try:
            out[st] = registry.download(st, cache)
        except Exception as e:
            N.log(f'{st} business register not available:', repr(e))
    return out


def load_money(cache):
    """Each source on its own: one being down never blocks the others (and its section is then left out)."""
    import datetime as dt
    out, src = {}, {}
    try:
        u = money.usas_load(cache)
        out['usas'] = u
        src['usas'] = {'title': 'USAspending.gov award data archive: federal contracts and assistance by fiscal year (prime transactions)',
                       'url': 'https://www.usaspending.gov/download_center/award_data_archive', 'raw_published': False,
                       'pulled': max(v['meta']['updated_date'] for v in u.values()),
                       'files': sorted(v['meta']['file_name'] for v in u.values()),
                       'note': 'net obligations per federal fiscal year (Oct-Sep); assistance to individuals not read'}
    except Exception as e:
        N.log('USAspending not available:', repr(e))
    try:
        f = money.fec_load(cache)
        out['fec'] = f
        src['fec'] = {'title': 'FEC bulk data: committee master, PAC summaries, committee contributions to candidates',
                      'url': 'https://www.fec.gov/data/browse-data/?tab=bulk-data', 'raw_published': True,
                      'pulled': dt.date.today().isoformat(), 'files': sorted(x for p in f['files'].values() for x in p.values())}
    except Exception as e:
        N.log('FEC not available:', repr(e))
    y = dt.date.today().year
    years = [y - 2, y - 1, y]
    if LDA.complete(cache, years):
        rows = LDA.load(cache, years)
        out['lda'] = money.lda_clients(rows)
        src['lda'] = {'title': 'Lobbying Disclosure Act reports (LD-2), lda.gov API', 'url': 'https://lda.gov/api/', 'raw_published': True,
                      'pulled': max(r['posted'] for r in rows), 'years': years,
                      'note': 'quarterly reports with activity; an amendment replaces the report it amends; lobbyists\u2019 names not read'}
    else:
        N.log('LDA: the three-year pull is not complete yet; lobbying left out this run')
    out['meta'] = src
    out['lda_issues'] = LDA.issue_names() if 'lda' in out else {}
    return out


if __name__ == '__main__':
    a = sys.argv
    cache = a[a.index('--cache') + 1] if '--cache' in a else os.path.join(a[1], '..', 'nat-cache')
    gl = None
    if '--no-gleif' not in a:
        try:
            paths, gm = corporate.gleif_download(cache)
            gl = dict(paths, meta=gm)
        except Exception as e:                   # GLEIF down: build without it, say so
            N.log('GLEIF not available:', repr(e))
    mi = load_money(cache) if '--money' in a else None
    build(a[1], cache, a[a.index('--sec') + 1] if '--sec' in a else None, gl, mi,
          load_registers(cache) if '--registers' in a else None)
