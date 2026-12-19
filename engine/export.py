"""Website data contract: one JSON file per entity (contract 'tpc-entity-1'), read by the site's future #e/TPC-... page.

  simple        what an ordinary reader needs: who it is, who controls it now (per latest filing), who controlled it
                before, main subsidiaries, US facilities/mines, what we don't know. Plain words, template-built.
  investigator  everything: identifiers with issuers, names with dates, every relationship with source, evidence,
                dates, control class, verification, confidence and status; unmerged candidates; match decisions;
                coverage per source; facts.
Every relationship links to its evidence URL. Nothing in here is written by AI.
"""
import json

from .report import coverage
from .sources.base import RELATIONSHIP_TYPES
from .store import COVERAGE_STATES, tpc_id

CONTRACT = 'tpc-entity-1'
CONTROL_UP = ('significant_control_by', 'controlled_by', 'subsidiary_of', 'direct_parent_is', 'ultimate_parent_is', 'owned_by')


def _rel(store, r, me):
    other = r['object'] if r['subject'] == me else r['subject']
    o = store.light(other)
    return {'type': r['type'], 'reads': RELATIONSHIP_TYPES.get(r['type'], r['type']), 'direction': 'out' if r['subject'] == me else 'in',
            'other': {'id': tpc_id(other), 'name': o['name'], 'kind': o['kind'], 'jurisdiction': o.get('jurisdiction')},
            'start': r['start'], 'end': r['end'], 'observed': r['observed'], 'status': r.get('status'),
            'control': r.get('control'), 'natures': json.loads(r['natures']) if r.get('natures') else None,
            'source': r['source'], 'source_type': r.get('source_type'), 'evidence': r['evidence'], 'confidence': r['confidence'],
            'verification': r['verification'], 'note': r['note'], 'discovered': r['discovered'], 'last_verified': r.get('last_verified')}


def entity_json(store, n, ctx=None):
    n = store.canonical(n)
    e = store.entity(n)
    rels = [_rel(store, r, n) for r in store.rels(n)]
    up = [r for r in rels if r['direction'] == 'out' and r['type'] in CONTROL_UP]
    now_ = [r for r in up if not r['end']]
    before = [r for r in up if r['end']]
    subs = [r for r in rels if r['direction'] == 'in' and r['type'] in CONTROL_UP]
    sites = [r for r in rels if r['other']['kind'] in ('mine', 'facility')]
    cov = coverage(store, n, ctx or {})
    unknown = [f"{k}: {COVERAGE_STATES[st]}" + (f' ({note})' if note else '') for k, (st, note) in cov.items()
               if st not in ('found',)]
    facts = {f"{f['source']}.{f['key']}": json.loads(f['value']) if f['value'] else None for f in e['facts']}
    lines = [f"{e['name']} is a {e['kind'] if e['kind'] != 'org' else 'company'}" +
             (f" formed in {e['jurisdiction']}" if e.get('jurisdiction') else '') + '.']
    if now_:
        lines.append('Latest filings list as controlling it: ' + '; '.join(f"{r['other']['name']} ({r['reads']}, since {r['start'] or 'unknown date'})" for r in now_[:5]) + '.')
    if before:
        lines.append('Earlier: ' + '; '.join(f"{r['other']['name']} ({r['start'] or '?'} to {r['end']})" for r in before[:5]) + '.')
    if subs:
        lines.append(f'{len(subs)} companies are recorded under it.')
    return {
        'contract': CONTRACT, 'id': tpc_id(n), 'name': e['name'], 'kind': e['kind'],
        'simple': {
            'summary': lines,
            'controllers_now': now_, 'controllers_before': before,
            'subsidiaries': sorted(subs, key=lambda r: r['other']['name'])[:50], 'subsidiaries_total': len(subs),
            'sites': sites[:100],
            'unknowns': unknown,
            'caution': 'Linked to, not "did this". A corporate connection is a lead, not a finding of misconduct.',
        },
        'investigator': {
            'identifiers': e['identifiers'], 'names': e['aliases'], 'merged_records': e['members'],
            'relationships': rels,
            'possibly_same': [{'id': tpc_id(c['other']), 'name': store.light(c['other'])['name'], 'class': c['class'],
                               'signals': c['signals'], 'contradictions': c['contradictions']} for c in store.candidates_of(n)],
            'matches': [dict(r) for r in store.db.execute(
                f"SELECT source, key, decision, algo, signals, contradictions, decided, decided_by FROM link WHERE entity IN ({','.join('?' * len(e['members']))})",
                [int(m[4:]) for m in e['members']])],
            'coverage': {k: {'state': st, 'label': COVERAGE_STATES[st], 'note': note} for k, (st, note) in cov.items()},
            'facts': facts,
        },
    }
