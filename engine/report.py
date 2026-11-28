"""Reading the engine: entity profile, tree, who-controlled-when, coverage."""
import json

from .store import COVERAGE_STATES, tpc_id
from .sources.base import RELATIONSHIP_TYPES

SOURCES = ['sec', 'gleif', 'msha', 'epa', 'ky_sos', 'uk_ch', 'courtlistener']
SOURCE_NOTES = {
    'sec': 'SEC lists only companies that file with it (about 8,000 listed companies), their subsidiary lists and 5% ownership filings',
    'gleif': 'only entities that registered an LEI',
    'msha': 'MSHA mine, operator and controller records (national file once loaded with "ingest msha-national")',
    'epa': 'EPA facility records; EPA rarely names owners, so companies are reached through TRI parent reports and program affiliations',
    'ky_sos': 'Kentucky registry (other free state registries are in the separate state index)',
    'uk_ch': 'Companies House register of people with significant control (bulk snapshot, plus the API when a key is set)',
    'courtlistener': 'not yet a plug-in of this engine (the site searches it separately for top Harlan companies)',
}
ID_SOURCE = {'sec': ('CIK',), 'gleif': ('LEI',), 'msha': ('MSHA_OPERATOR', 'MSHA_CONTROLLER', 'MSHA_MINE'),
             'epa': ('FRS', 'TRI'), 'ky_sos': ('KY_SOS',), 'uk_ch': ('UK_CH',)}


def label(store, n):
    e = store.db.execute('SELECT name, kind FROM entity WHERE n=?', (store.canonical(n),)).fetchone()
    return f"{e['name']} [{tpc_id(store.canonical(n))}]"


def in_range(r, date):
    return (not r['start'] or r['start'] <= date) and (not r['end'] or r['end'] >= date)


def when(store, n, date):
    """Relationships of n that were in effect on date (unknown start/end counts as possibly in effect)."""
    out = []
    for r in store.rels(n):
        if in_range(r, date):
            exact = bool(r['start']) and bool(r['end'] or r['end'] is None)
            out.append((r, 'dated' if r['start'] else 'undated (may or may not apply)'))
    return out


def coverage(store, n, ctx):
    """ctx: {'gleif_asked': set(core names), 'ky_asked': set(core names), 'uk_key': bool}"""
    e = store.entity(n)
    from . import normalize as N
    cores = {a['core'] for a in e['aliases']}
    schemes = {i['scheme'] for i in e['identifiers']}
    out = {}
    for s in SOURCES:
        state, note = 'not_searched', SOURCE_NOTES[s]
        if any(x in schemes for x in ID_SOURCE.get(s, ())):
            state = 'found'
        elif s == 'sec' and e['kind'] == 'org':
            state = 'searched_none'
        elif s == 'gleif' and cores & ctx.get('gleif_asked', set()):
            state = 'searched_none'
        elif s == 'ky_sos' and cores & ctx.get('ky_asked', set()):
            state = 'searched_none'
        elif s == 'uk_ch' and not ctx.get('uk_key'):
            state = 'unavailable'
        elif s == 'epa' and any(r['type'] == 'reported_parent' for r in store.rels(n, 'in')):
            state = 'found'
        elif s == 'msha' and e['kind'] in ('org', 'person'):
            state = 'searched_none'
        out[s] = (state, note)
        store.set_coverage(store.canonical(n), s, state, note)
    # ownership disclosure
    excs = [f for f in e['facts'] if f['key'].endswith('_parent_not_reported')]
    parents = [r for r in store.rels(n, 'out') if r['type'] in ('subsidiary_of', 'direct_parent_is', 'ultimate_parent_is', 'controlled_by',
                                                                  'owned_by', 'significant_control_by', 'reported_parent')]
    indiv = [f for f in e['facts'] if f['key'] in ('uk_bulk_individual_pscs', 'psc_individuals_as_filed') and f['value'] not in (None, 'null')]
    if parents:
        own = ('found', f'{len(parents)} documented parent/controller link(s)')
    elif indiv:
        own = ('found', 'controlled by individuals (UK PSC register; counts and control categories only, no names kept)')
    elif excs:
        v = json.loads(excs[0]['value'])
        code = v.get('code') if isinstance(v, dict) else v
        plain = v.get('plain') if isinstance(v, dict) else None
        own = ('withheld' if code in ('NON_PUBLIC', 'BINDING_LEGAL_COMMITMENTS', 'LEGAL_OBSTACLES', 'DISCLOSURE_DETRIMENTAL',
                                       'DETRIMENT_NOT_EXCLUDED', 'CONSENT_NOT_OBTAINED') else 'not_disclosed',
               f'GLEIF: {plain or code}')
    else:
        own = ('not_searched' if out['gleif'][0] == 'not_searched' else 'not_disclosed', 'no parent found in the sources searched')
    out['ownership'] = own
    hist = [r for r in parents if r['start']]
    out['ownership_history'] = ('found', f'{len(hist)} dated link(s)') if hist else ('history_unavailable', 'no dated ownership links yet')
    return out


def show(store, n, ctx=None, depth_rels=60):
    n = store.canonical(n)
    e = store.entity(n)
    L = [f"{e['name']}  [{e['id']}]  ({e['kind']})"]
    loc = ', '.join(x for x in [e.get('city'), e.get('state'), e.get('jurisdiction') and f"formed in {e['jurisdiction']}", e.get('country')] if x)
    if loc:
        L.append('  ' + loc)
    if len(e['members']) > 1:
        L.append(f"  merged records: {', '.join(e['members'])}")
    L.append('  Identifiers:')
    for i in e['identifiers']:
        L.append(f"    {i['scheme']:16} {i['value']:24} {i['verification']:16} via {i['source']}")
    names = sorted({(a['name'], a['kind']) for a in e['aliases']})
    L.append('  Names: ' + '; '.join(f'{a} ({k})' for a, k in names[:12]) + (' ...' if len(names) > 12 else ''))
    links = store.db.execute(f"SELECT source, key, decision, signals, contradictions FROM link WHERE entity IN ({','.join('?'*len(e['members']))})",
                             [int(m[4:]) for m in e['members']]).fetchall()
    L.append('  How records were matched:')
    for l in links[:12]:
        L.append(f"    {l['source']}:{l['key']} -> {l['decision']}  {', '.join(json.loads(l['signals'] or '[]'))}"
                 + (f"  !! {'; '.join(json.loads(l['contradictions']))}" if json.loads(l['contradictions'] or '[]') else ''))
    if len(links) > 12:
        L.append(f'    ... {len(links) - 12} more')
    rels = store.rels(n)
    L.append(f'  Relationships ({len(rels)}):')
    for r in sorted(rels, key=lambda r: (r['type'], r['start'] or ''))[:depth_rels]:
        a, b = label(store, r['subject']), label(store, r['object'])
        span = f"{r['start'] or '?'} to {r['end'] or ('present?' if r['start'] else '?')}"
        L.append(f"    {a} {RELATIONSHIP_TYPES.get(r['type'], r['type'])} {b}  [{span}; {r['confidence']}, {r['verification']}, {r['source']}]")
    if len(rels) > depth_rels:
        L.append(f'    ... {len(rels) - depth_rels} more')
    cands = store.candidates_of(n)
    if cands:
        L.append('  Possibly the same company (NOT merged, needs review):')
        for c in cands:
            L.append(f"    {c['class']:9} {label(store, c['other'])}  {', '.join(c['signals'])}"
                     + (f"  !! {'; '.join(c['contradictions'])}" if c['contradictions'] else ''))
    facts = [f for f in e['facts'] if f['key'] not in ('insiders_as_filed',)]
    if facts:
        L.append('  Facts:')
        for f in facts[:14]:
            L.append(f"    {f['source']}.{f['key']} = {f['value'][:140]}")
    if ctx is not None:
        L.append('  Coverage:')
        for k, (st, note) in coverage(store, n, ctx).items():
            L.append(f"    {k:18} {COVERAGE_STATES[st]:48} {note}")
    return '\n'.join(L)
