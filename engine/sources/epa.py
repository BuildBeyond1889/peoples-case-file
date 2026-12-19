"""EPA: ECHO facilities and TRI facilities (with the parent company the facility itself reports to TRI)."""
from .. import normalize as N
from .base import Ident, Record, Rel, Source


class EPA(Source):
    name = 'epa'
    META = {
        'entities': 'EPA-regulated facilities (FRS IDs) and the parent companies TRI reporters name',
        'records': 'Compliance, inspections, enforcement, penalties, silence flags; TRI releases and reported parents',
        'jurisdictions': 'United States',
        'freshness': 'Daily site build (ECHO, Envirofacts)',
        'bulk': True, 'live': False,
        'restricted': 'None',
        'redistribution': 'Public domain US government records',
        'completeness': 'Partial: pilot areas (Harlan County KY, Genesee County MI) now; ECHO Exporter is national (NATIONWIDE.md). '
                        'ECHO does not reliably name owners/operators; TRI parents are self-reported names, not verified ownership',
    }

    def __init__(self, facilities_geojson, tri_geojson):
        self.fac = facilities_geojson
        self.tri = tri_geojson

    def records(self):
        seen = set()
        for f in (self.tri or {}).get('features', []):
            p = f['properties']
            ids = p.get('ids') or {}
            t = p.get('tri') or {}
            frs = ids.get('frs')
            rec = Record(source='epa', key=f"FRS:{frs}" if frs else f"TRI:{ids.get('tri')}", kind='facility', name=p.get('name'),
                         ids=[x for x in [Ident('FRS', frs, 'official', 'EPA') if frs else None,
                                          Ident('TRI', ids.get('tri'), 'official', 'EPA TRI') if ids.get('tri') else None] if x],
                         city=(p.get('city') or '').title() or None, country='US', url=p.get('source_url'), pulled=p.get('as_of'),
                         raw=p, facts={'tri': t, 'flags': p.get('flags')}, match_by_name=False)
            for key, label in (('parent', 'US parent'), ('foreign_parent', 'foreign parent')):
                if t.get(key):
                    par = Record(source='epa_tri_parent', key=f"{rec.key}:{key}:{N.legal_key(t[key])}", kind='org', name=t[key],
                                 raw={'facility': rec.key, 'reported_as': label, 'name': t[key]})
                    rec.rels.append(Rel('reported_parent', par, evidence=p.get('source_url'), confidence='medium', verification='self_reported',
                                        note=f'The facility names this {label} in its own TRI report. Self-reported; not verified ownership.'))
            seen.add(frs)
            yield rec
        for f in (self.fac or {}).get('features', []):
            p = f['properties']
            frs = (p.get('ids') or {}).get('frs')
            if not frs or frs in seen:
                continue
            yield Record(source='epa', key=f'FRS:{frs}', kind='facility', name=p.get('name'),
                         ids=[Ident('FRS', frs, 'official', 'EPA')], country='US', url=p.get('source_url'), pulled=p.get('as_of'),
                         raw=p, facts={k: p.get(k) for k in ('penalties', 'flags', 'snc', 'formal_actions_5y', 'qtrs_noncompliance', 'last_inspection')},
                         match_by_name=False)
