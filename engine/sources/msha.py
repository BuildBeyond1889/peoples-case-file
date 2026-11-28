"""MSHA: mines with dated operator and controller history (the Curtain Puller's data), from the site's mines.geojson.

Each history row says: operator X ran the mine from op_start to op_end, and controller Y controlled it from
ctl_start to ctl_end. A controller is credited with the mine only where both ranges overlap.
Controllers that are people stay people: matched only by MSHA controller ID, never by name.
"""
from .. import normalize as N
from .base import Ident, Record, Rel, Source


def _overlap(a1, a2, b1, b2):
    s = max(x for x in (a1, b1) if x) if (a1 or b1) else None
    ends = [x for x in (a2, b2) if x]
    e = min(ends) if ends else None
    if s and e and s > e:
        return None
    return s, e


class MSHA(Source):
    name = 'msha'
    META = {
        'entities': 'Mines, mine operators and mine controllers (companies and individuals)',
        'records': 'Mine IDs, operator and controller history with dates, citations and penalties (rolled up)',
        'jurisdictions': 'United States',
        'freshness': 'Daily site build from MSHA open data',
        'bulk': True, 'live': False,
        'restricted': 'None',
        'redistribution': 'Public domain US government records',
        'completeness': 'Partial: loaded for the Harlan County, KY pilot now; the MSHA files are national (see NATIONWIDE.md)',
    }

    def __init__(self, mines_geojson, families=None):
        self.mines = mines_geojson
        self.families = {f['controller_id']: f for f in (families or [])}

    def party(self, pid, name, ptype, state):
        person = (ptype or '').upper().startswith('P')
        scheme = 'MSHA_CONTROLLER' if pid and str(pid).startswith('C') or ptype else 'MSHA_OPERATOR'
        return Record(source='msha', key=f'{scheme}:{pid}', kind='person' if person else 'org', name=name,
                      ids=[Ident(scheme, str(pid), 'official', 'MSHA')] if pid else [],
                      state=None if person else state, country='US', match_by_name=not person)

    def records(self):
        for f in self.mines.get('features', []):
            p = f['properties']
            mid = (p.get('ids') or {}).get('msha_mine') or (p.get('ids') or {}).get('msha')
            if not mid:
                continue
            state = p.get('state') or 'KY'
            fam_viol = None
            rec = Record(source='msha', key=f'MSHA_MINE:{mid}', kind='mine', name=p.get('name') or f'Mine {mid}',
                         ids=[Ident('MSHA_MINE', str(mid), 'official', 'MSHA')], state=state, country='US',
                         status=p.get('status'), url=p.get('source_url'), pulled=p.get('as_of'),
                         raw={k: v for k, v in p.items() if k != 'history'},
                         facts={'status': p.get('status'), 'kind': p.get('kind'), 'violations': p.get('viol') or p.get('violations')},
                         match_by_name=False)
            for h in p.get('history') or []:
                op = self.party(h.get('operator_id'), h.get('operator'), None, state)
                op.ids = [Ident('MSHA_OPERATOR', str(h['operator_id']), 'official', 'MSHA')] if h.get('operator_id') else []
                op.key = f"MSHA_OPERATOR:{h.get('operator_id')}"
                rec.rels.append(Rel('operated_by', op, start=h.get('op_start'), end=h.get('op_end'), evidence=p.get('source_url'),
                                    confidence='high', verification='official_record', note='MSHA operator history'))
                if h.get('controller_id'):
                    ctl = self.party(h['controller_id'], h.get('controller'), h.get('controller_type') or 'COMPANY', state)
                    ctl.key = f"MSHA_CONTROLLER:{h['controller_id']}"
                    ctl.ids = [Ident('MSHA_CONTROLLER', str(h['controller_id']), 'official', 'MSHA')]
                    if ctl.kind == 'person':
                        ctl.facts = {'label': 'individual, as named in MSHA records'}
                    win = _overlap(h.get('op_start'), h.get('op_end'), h.get('ctl_start'), h.get('ctl_end'))
                    if win:
                        rec.rels.append(Rel('controlled_by', ctl, start=win[0], end=win[1], evidence=p.get('source_url'),
                                            confidence='high', verification='official_record',
                                            note=f"MSHA controller of this mine while {h.get('operator')} operated it"))
                        op.rels.append(Rel('controlled_by', ctl, start=win[0], end=win[1], evidence=p.get('source_url'),
                                           confidence='high', verification='official_record',
                                           note=f"MSHA lists this controller for mine {mid} ({p.get('name')}) during these dates"))
            for x in p.get('epa') or []:
                if not x.get('frs'):
                    continue
                fac = Record(source='epa', key=f"FRS:{x['frs']}", kind='facility', name=x.get('name') or f"EPA facility {x['frs']}",
                             ids=[Ident('FRS', x['frs'], 'official', 'EPA')], country='US', url=x.get('source_url'), match_by_name=False)
                rec.rels.append(Rel('inferred_same_site', fac, evidence=x.get('source_url'), confidence=x.get('confidence') or 'low',
                                    verification='inferred', note='Inferred site match: ' + '; '.join(b.strip() for b in x.get('basis') or [])))
            for k in p.get('ky_permits') or []:
                if not (k.get('permittee') and (k.get('permit') or '').strip()):
                    continue
                holder = Record(source='ky_dmp', key=f"permittee:{N.legal_key(k['permittee'])}", kind='org', name=k['permittee'],
                                state='KY', country='US')
                rec.rels.append(Rel('permit_held_by', holder, start=k.get('issued'), evidence='https://eec.ky.gov/Natural-Resources/Mining/Mine-Permits',
                                    confidence='high', verification='official_record',
                                    note=f"KY mine permit {k['permit']} ({k.get('kind')}, {k.get('acres')} acres): {k.get('status')}"))
            yield rec
        for cid, fam in self.families.items():
            if not fam.get('viol'):
                continue
            ctl = self.party(cid, fam['controller'], fam.get('controller_type'), None)
            ctl.key = f'MSHA_CONTROLLER:{cid}'
            ctl.ids = [Ident('MSHA_CONTROLLER', str(cid), 'official', 'MSHA')]
            ctl.facts = {'msha_citations_while_in_control': fam['viol']}
            yield ctl
