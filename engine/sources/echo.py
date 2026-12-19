"""EPA ECHO national: every facility EPA regulates, keyed by its FRS registry ID, with compliance rolled up.

Reads ECHO's facility exporter (bulk/epa/echo_exporter.zip, public domain, refreshed weekly): one row per facility
with location, programs (air, water, hazardous waste, drinking water, TRI, greenhouse gas), inspections,
formal enforcement actions, penalties and quarters in noncompliance.

Facilities are matched by FRS ID only, never by name ("Walmart #1234" is not the company). Which company owns or
runs a facility comes from other sources (TRI parent reports, MSHA, SEC, FRS affiliations), each with its own evidence.
"""
import csv
import io
import os
import zipfile

from .base import Ident, Record, Source

DFR = 'https://echo.epa.gov/detailed-facility-report?fid={}'
PROGRAM_IDS = {'NPDES_IDS': 'NPDES', 'AIR_IDS': 'EPA_AIR', 'RCRA_IDS': 'RCRA', 'SDWA_IDS': 'SDWA', 'TRI_IDS': 'TRI', 'GHG_IDS': 'GHG'}


def _num(x):
    try:
        return float(x) if x not in (None, '') else None
    except ValueError:
        return None


def _iso(d):
    d = (d or '').strip()
    if len(d) == 10 and d[2] == '/' and d[5] == '/':
        return f'{d[6:]}-{d[:2]}-{d[3:5]}'
    return d[:10] if len(d) >= 10 and d[4] == '-' else None


class ECHO(Source):
    name = 'echo'
    META = {
        'entities': 'Every facility EPA regulates or tracks (about 1.5M), by FRS registry ID',
        'records': 'Location, programs and permit IDs, inspections, formal actions, penalties, quarters in noncompliance',
        'jurisdictions': 'United States and territories',
        'freshness': 'EPA refreshes the exporter weekly; reloaded on each national ingest',
        'bulk': True, 'live': False,
        'restricted': 'None',
        'redistribution': 'Public domain US government records',
        'completeness': 'National for federally tracked programs; state-only programs may be missing',
    }

    def __init__(self, folder, log=print, states=None, only=None):
        self.folder, self.log, self.states = folder, log, set(states) if states else None
        self.only = only                    # optional set of FRS IDs (priority facilities first)

    def rows(self):
        with zipfile.ZipFile(os.path.join(self.folder, 'echo_exporter.zip')) as z:
            name = next(n for n in z.namelist() if n.lower().endswith('.csv'))
            with z.open(name) as h:
                yield from csv.DictReader(io.TextIOWrapper(h, encoding='latin-1', newline=''))

    def records(self):
        for r in self.rows():
            frs = (r.get('REGISTRY_ID') or '').strip()
            if not frs:
                continue
            st = (r.get('FAC_STATE') or '').strip() or None
            if self.states and st not in self.states:
                continue
            if self.only is not None and frs not in self.only:
                continue
            ids = [Ident('FRS', frs, 'official', 'EPA')]
            tri = (r.get('TRI_IDS') or '').replace(',', ' ').split()
            if len(tri) == 1:                    # TRI is one-per-entity in the matching rules; several stay in facts only
                ids.append(Ident('TRI', tri[0], 'official', 'EPA'))
            lat, lon = _num(r.get('FAC_LAT')), _num(r.get('FAC_LONG'))
            facts = {
                'address': ', '.join(x for x in ((r.get('FAC_STREET') or '').strip(), (r.get('FAC_CITY') or '').strip().title(), st,
                                                  (r.get('FAC_ZIP') or '').strip()) if x) or None,
                'county': (r.get('FAC_COUNTY') or '').strip().title() or None, 'lat': lat, 'lon': lon,
                'active': r.get('FAC_ACTIVE_FLAG') == 'Y', 'major': r.get('FAC_MAJOR_FLAG') == 'Y',
                'naics': (r.get('FAC_NAICS_CODES') or '').split() or None, 'sic': (r.get('FAC_SIC_CODES') or '').split() or None,
                'programs': {scheme: (r.get(col) or '').replace(',', ' ').split() for col, scheme in PROGRAM_IDS.items() if (r.get(col) or '').strip()},
                'inspections_5y': _num(r.get('FAC_INSPECTION_COUNT')), 'last_inspection': _iso(r.get('FAC_DATE_LAST_INSPECTION')),
                'formal_actions_5y': _num(r.get('FAC_FORMAL_ACTION_COUNT')), 'last_formal_action': _iso(r.get('FAC_DATE_LAST_FORMAL_ACTION')),
                'penalties_5y': _num(r.get('FAC_TOTAL_PENALTIES')), 'penalty_count_5y': _num(r.get('FAC_PENALTY_COUNT')),
                'last_penalty': _iso(r.get('FAC_DATE_LAST_PENALTY')), 'last_penalty_amount': _num(r.get('FAC_LAST_PENALTY_AMT')),
                'quarters_in_noncompliance_3y': _num(r.get('FAC_QTRS_WITH_NC')),
                'significant_violator': (r.get('FAC_SNC_FLG') or '') == 'Y' or None,
                'programs_with_significant_violation': (r.get('FAC_PROGRAMS_WITH_SNC') or '').strip().strip('0') or None,
            }
            if facts['penalties_5y']:
                # ECHO repeats one multi-facility case's penalty at every facility in it (e.g. a company-wide settlement):
                # never add these up across facilities; totals per company come from case-level enforcement data.
                facts['penalties_note'] = 'May include a multi-facility settlement counted at each facility; do not sum across facilities.'
            yield Record(source=self.name, key=f'FRS:{frs}', kind='facility', name=(r.get('FAC_NAME') or '').strip() or f'EPA facility {frs}',
                         ids=ids, state=st, city=(r.get('FAC_CITY') or '').strip().title() or None, country='US',
                         url=DFR.format(frs), match_by_name=False, status='active' if facts['active'] else None,
                         facts={'epa_echo': {k: v for k, v in facts.items() if v not in (None, [], {})}})
