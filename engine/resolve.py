"""The one matching engine every source uses.

Order of evidence (strongest first):
  1. Exact identifier already in the registry (LEI, CIK, MSHA ID, state registration number ...) -> verified.
  2. Exact legal name (legal form kept) + the same jurisdiction of formation, or + another corroborating
     fact (same operating state, documented relationship) and nothing contradicting -> strong.
     Why exact name + jurisdiction is strong: registries don't allow two live companies with the same legal
     name in one jurisdiction. It can still be wrong across time (names get reused after dissolution),
     so it's "strong", not "verified".
  3. Exact legal name alone -> probable.   4. Same name without legal form, or very similar -> possible.
Contradictions that block a match: a different identifier in the same scheme, a different jurisdiction of
formation, different legal forms (LLC vs Ltd), different entity kinds.
Never used as proof of sameness: shared registered agent, shared address, shared officer.

Only "verified" and "strong" (with a single strong candidate) attach automatically. Everything else becomes
a new entity plus a reviewable candidate pair. Every decision stores this algorithm version and its signals.
"""
from difflib import SequenceMatcher

from . import normalize as N

ALGO = 'tpc-match-1.0'
# Identifier schemes where one entity has exactly one value (a second value means a different entity).
SINGLE = {'LEI', 'CIK', 'UK_CH', 'KY_SOS', 'FRS', 'MSHA_MINE', 'TRI', 'EPA_CASE'}
CLASSES = ['verified', 'strong', 'probable', 'possible', 'unresolved', 'rejected']


def _jur_compare(a, b):
    """'same' | 'compatible' | 'conflict' | None (unknown)."""
    if not a or not b:
        return None
    if a == b:
        return 'same'
    ca, cb = N.country_of(a), N.country_of(b)
    if ca != cb:
        return 'conflict'
    if '-' in a and '-' in b:
        return 'conflict'
    return 'compatible'


def _form(legal):
    toks = legal.replace('(', ' ').replace(')', ' ').split()
    forms = [t for t in toks if t in N.FORMS.values()]
    return forms[-1] if forms else None


def score(store, rec, n):
    """Compare a Record with existing entity n. Returns (class, signals, contradictions)."""
    e = store.light(n)
    signals, contra = [], []
    if e['kind'] != rec.kind:
        return 'rejected', signals, [f"different kind ({e['kind']} vs {rec.kind})"]
    rec_names = [rec.name] + [x.name for x in rec.names]
    rec_legal = {N.legal_key(x) for x in rec_names if x}
    rec_core = {N.core_key(x) for x in rec_names if x}
    ent_legal = {a['legal'] for a in e['aliases']}
    ent_core = {a['core'] for a in e['aliases']}
    legal_hit = rec_legal & ent_legal
    core_hit = rec_core & ent_core
    if legal_hit:
        signals.append(f'same legal name: {sorted(legal_hit)[0]!r}')
    elif core_hit:
        signals.append(f'same name without legal form: {sorted(core_hit)[0]!r}')
        rf = {_form(x) for x in rec_legal} - {None}
        ef = {_form(x) for x in ent_legal} - {None}
        if rf and ef and not rf & ef:
            contra.append(f"different legal form ({'/'.join(sorted(rf))} vs {'/'.join(sorted(ef))})")
    else:
        best = max((SequenceMatcher(None, a, b).ratio() for a in rec_core for b in ent_core), default=0)
        if best >= 0.88:
            signals.append(f'similar name ({best:.2f})')
        else:
            return 'rejected', signals, [f'names differ ({best:.2f})']
    # identifiers in the same single-valued scheme
    have = {}
    for i in e['identifiers']:
        have.setdefault(i['scheme'], set()).add(i['value'])
    for i in rec.ids:
        if i.scheme in have and i.value not in have[i.scheme]:
            if i.scheme in SINGLE or i.scheme.startswith(('MSHA_', 'REG:')):
                contra.append(f'different {i.scheme} ({i.value} vs {", ".join(sorted(have[i.scheme]))})')
    j = _jur_compare(rec.jurisdiction, e.get('jurisdiction'))
    if j == 'same':
        signals.append(f"same jurisdiction of formation ({rec.jurisdiction})")
    elif j == 'conflict':
        contra.append(f"different jurisdiction of formation ({rec.jurisdiction} vs {e['jurisdiction']})")
    corroborated = j == 'same'
    if rec.region and e.get('jurisdiction') and rec.region == e['jurisdiction']:
        signals.append(f'registered address is in its state of formation ({rec.region})')
        corroborated = True
    if rec.same_registry and legal_hit and any(s in have for s in rec.same_registry):
        signals.append(f"name comes from the same registry as its {'/'.join(s for s in rec.same_registry if s in have)}")
        corroborated = True
    if rec.state and e.get('state') and rec.state == e['state']:
        signals.append(f'both tied to {rec.state} (operates / registered there)')
        corroborated = True
    if contra:
        return 'rejected', signals, contra
    if legal_hit and corroborated:
        return 'strong', signals, contra
    if legal_hit:
        return 'probable', signals, contra
    if core_hit and corroborated:
        return 'probable', signals, contra
    return 'possible', signals, contra


def candidates(store, rec, fuzzy=False):
    """Existing entities worth comparing with rec, by name."""
    found = set()
    for nm in [rec.name] + [x.name for x in rec.names]:
        if not nm:
            continue
        found.update(store.by_legal(N.legal_key(nm), rec.kind))
        found.update(store.by_core(N.core_key(nm), rec.kind))
        if fuzzy:
            core = N.core_key(nm)
            for n, c in store.by_first(N.first_token(nm), rec.kind):
                if SequenceMatcher(None, core, c).ratio() >= 0.88:
                    found.add(n)
    return sorted(found)


def _bridge_ok(i):
    return i.verification == 'official' or (i.verification == 'cross_reference' and (i.issuer or '').startswith('GLEIF'))


def _compatible(store, a, b):
    ea, eb = store.light(store.canonical(a)), store.light(store.canonical(b))
    if ea['kind'] != eb['kind']:
        return False
    va, vb = {}, {}
    for x in ea['identifiers']:
        va.setdefault(x['scheme'], set()).add(x['value'])
    for x in eb['identifiers']:
        vb.setdefault(x['scheme'], set()).add(x['value'])
    for sch in set(va) & set(vb):
        if (sch in SINGLE or sch.startswith('REG:')) and va[sch] != vb[sch]:
            return False
    return True


def resolve(store, rec, fuzzy=False):
    rec.name = (rec.name or '').strip() or f'{rec.kind} {rec.key}'
    """Attach rec to an entity (existing or new). Returns (entity_n, decision, ranked candidate list)."""
    prev = store.link_of(rec.source, rec.key)
    if prev and prev['decided_by'] == 'user':                 # a person's decision is never overridden
        return store.canonical(prev['entity']), 'manual', []
    if prev and not rec.ids:
        # Same source record seen before (re-run): keep its entity so rebuilds never duplicate companies.
        n = store.canonical(prev['entity'])
        store.add_alias(n, rec.name, rec.source, 'legal' if rec.kind == 'org' else 'as_listed')
        for k, v in (rec.facts or {}).items():
            store.set_fact(n, rec.source, k, v, rec.pulled, rec.url)
        store.put_record(rec)
        return n, prev['decision'], []
    # 1. identifiers
    hits = {}
    for i in rec.ids:
        n = store.find_id(i.scheme, i.value)
        if n:
            hits.setdefault(n, []).append(f'{i.scheme} {i.value}')
    if len(hits) > 1:
        # Two existing entities claim this record's identifiers. If the record is an authoritative bridge (every
        # identifier official, or a registry mapping published by GLEIF from the entity's own LEI registration), the
        # same kind, and no one-per-entity scheme holds different values on the two sides: merge (reversible, audited).
        # Anything weaker (e.g. an EDGAR name cross-reference) is recorded for review instead.
        ns = sorted(hits)
        bridged = []
        if all(_bridge_ok(i) for i in rec.ids if store.find_id(i.scheme, i.value)):
            for other in ns[1:]:
                if _compatible(store, ns[0], other):
                    store.merge(ns[0], other, 'identifier bridge: one authoritative record carries identifiers of both',
                                {'record': f'{rec.source}:{rec.key}', 'identifiers': hits}, by='engine')
                    bridged.append(other)
        for other in ns[1:]:
            if other not in bridged:
                store.put_candidate(ns[0], other, 'probable', [f'one record carries identifiers of both: {hits}'], [], ALGO)
        hits = {ns[0]: sum(hits.values(), [])} if bridged and len(bridged) == len(ns) - 1 else hits
        n, decision = ns[0], 'verified'
        signals, contra = [f'identifier match: {hits[n]}'], [f'identifiers also match {other}' for other in ns[1:]]
    elif hits:
        n = next(iter(hits))
        decision, signals, contra = 'verified', [f'identifier match: {", ".join(hits[n])}'], []
        # an identifier in the record that contradicts the entity's own (e.g. a second LEI) is recorded, not attached
        cls, s2, c2 = score(store, rec, n) if rec.match_by_name else ('verified', [], [])
        contra += [c for c in c2 if c.startswith('different ') and 'name' not in c]
    else:
        n, decision, signals, contra = None, None, [], []
    ranked = []
    if n is None and rec.match_by_name:
        for c in candidates(store, rec, fuzzy=fuzzy):
            cls, s, cc = score(store, rec, c)
            ranked.append({'entity': c, 'class': cls, 'signals': s, 'contradictions': cc})
        ranked.sort(key=lambda r: CLASSES.index(r['class']))
        strong = [r for r in ranked if r['class'] == 'strong']
        others = [r for r in ranked if r['class'] == 'probable']
        if len(strong) == 1 and not others:
            n, decision = strong[0]['entity'], 'strong'
            signals, contra = strong[0]['signals'], strong[0]['contradictions']
    created = False
    if n is None:
        n = store.create(rec.kind, rec.name, rec.jurisdiction, rec.country, rec.state, rec.city, rec.status)
        decision, created = 'new', True
        for r in [r for r in ranked if r['class'] in ('strong', 'probable', 'possible')][:5]:
            if True:
                store.put_candidate(n, r['entity'], 'probable' if r['class'] == 'strong' else r['class'], r['signals'], r['contradictions'], ALGO)
    else:
        store.update_location(n, jurisdiction=rec.jurisdiction, country=rec.country, state=rec.state, city=rec.city, status=rec.status)
    # attach identifiers that don't contradict
    for i in rec.ids:
        owner = store.find_id(i.scheme, i.value)
        if owner is None:
            clash = [x for x in store.ids_of(n, i.scheme) if x['value'] != i.value] if (i.scheme in SINGLE or i.scheme.startswith('REG:')) else []
            if clash:
                contra.append(f'not attached: {i.scheme} {i.value} (entity already has {clash[0]["value"]})')
                continue
            store.add_id(n, i.scheme, i.value, rec.source, i.verification, i.issuer, i.jurisdiction, i.valid_from, i.valid_to)
    store.add_alias(n, rec.name, rec.source, 'legal' if rec.kind == 'org' else 'as_listed')
    for x in rec.names:
        store.add_alias(n, x.name, rec.source, x.kind, x.valid_from, x.valid_to)
    for k, v in (rec.facts or {}).items():
        store.set_fact(n, rec.source, k, v, rec.pulled, rec.url)
    store.put_record(rec)
    store.put_link(rec.source, rec.key, n, decision, ALGO, signals, contra)
    return store.canonical(n), decision, ranked


def ingest(store, rec, fuzzy=False):
    """Resolve a record and its relationships (and their targets)."""
    n, decision, _ = resolve(store, rec, fuzzy=fuzzy)
    for r in rec.rels:
        m = ingest(store, r.other, fuzzy=fuzzy)
        subj, obj = (n, m) if r.direction == 'out' else (m, n)
        store.add_rel(subj, r.type, obj, rec.source, r.confidence, r.verification, r.start, r.end, r.observed,
                      rec.key, r.evidence or rec.url, None, r.note, r.control, r.natures, r.status, r.source_type)
    return n


def search(store, query, kinds=('org',), fuzzy=True, limit=20):
    """Rank entities for a free-text name, explaining each match. An identifier query resolves directly."""
    q = query.strip()
    up = q.upper()
    direct = None
    if up.startswith('TPC-'):
        direct = store.canonical(int(up[4:]))
    elif len(up) == 20 and up.isalnum():
        direct = store.find_id('LEI', up)
    elif up.startswith('CIK') or (up.isdigit() and len(up) <= 10):
        direct = store.find_id('CIK', str(int(''.join(ch for ch in up if ch.isdigit()))))
    if direct:
        return [{'entity': direct, 'class': 'verified', 'signals': [f'identifier {q}'], 'contradictions': []}]
    from .sources.base import Record
    out = {}
    for kind in kinds:
        rec = Record(source='search', key=q, kind=kind, name=q)
        for c in candidates(store, rec, fuzzy=fuzzy):
            e = store.entity(c)
            legal = {a['legal'] for a in e['aliases']}
            core = {a['core'] for a in e['aliases']}
            if N.legal_key(q) in legal:
                cls, sig = 'strong', ['same legal name as typed']
            elif N.core_key(q) in core:
                cls, sig = 'probable', ['same name, legal form differs or not typed']
            else:
                r = max(SequenceMatcher(None, N.core_key(q), x).ratio() for x in core)
                cls, sig = 'possible', [f'similar name ({r:.2f})']
            ids = sorted({i['scheme'] for i in e['identifiers']})
            sig.append('identifiers: ' + (', '.join(ids) if ids else 'none'))
            out[c] = {'entity': c, 'class': cls, 'signals': sig, 'contradictions': []}
    ranked = sorted(out.values(), key=lambda r: (CLASSES.index(r['class']), -len(store.ids_of(r['entity']))))
    return ranked[:limit]
