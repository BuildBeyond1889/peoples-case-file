"""EPA enforcement cases (ICIS via ECHO's case downloads): one record per case, penalties counted ONCE per case.

Reads bulk/epa_cases/case_downloads.zip (public domain, refreshed weekly):
- CASE_ENFORCEMENTS   one row per formal case (administrative or judicial): name, status, outcome, case-level totals
- CASE_PENALTIES      federal and state/local penalty, SEP, compliance action cost, cost recovery, collected
- CASE_FACILITIES     every facility (FRS registry ID) a case covers
- CASE_DEFENDANTS     defendants named in the complaint / settlement
- CASE_ENFORCEMENT_CONCLUSIONS  settlement dates
- CASE_LAW_SECTIONS   statutes cited

Why: ECHO's facility file repeats a multi-facility settlement's penalty at every facility it covers (one case here
covers 856 facilities). Company totals must add up cases, never facility rows.

A case links to its facilities by FRS ID only. Defendants are kept as named in the case (companies only; names
without a legal form are counted, not kept) and are never matched to companies by name here.
"""
import csv
import io
import os
import zipfile
from collections import defaultdict

from .base import Ident, Record, Rel, Source
from .sec import has_form

URL = 'https://echo.epa.gov/enforcement-case-report?id={}'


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


class EPACases(Source):
    name = 'epa_cases'
    META = {
        'entities': 'EPA formal enforcement cases (administrative and judicial), ~137K',
        'records': 'Case name, status, outcome, statutes, case-level penalties / SEPs / compliance costs, facilities covered, defendants as named',
        'jurisdictions': 'United States (EPA-led and some state-led cases reported to ICIS)',
        'freshness': 'EPA refreshes weekly',
        'bulk': True, 'live': False, 'restricted': 'None',
        'redistribution': 'Public domain US government records',
        'completeness': 'Federal formal cases in ICIS; most state enforcement is not here',
    }

    def __init__(self, folder, log=print):
        self.folder, self.log = folder, log

    def _rows(self, z, name):
        with z.open(name) as h:
            yield from csv.DictReader(io.TextIOWrapper(h, encoding='latin-1', newline=''))

    def records(self):
        with zipfile.ZipFile(os.path.join(self.folder, 'case_downloads.zip')) as z:
            pen = {r['CASE_NUMBER']: r for r in self._rows(z, 'CASE_PENALTIES.csv')}
            fac = defaultdict(set)
            for r in self._rows(z, 'CASE_FACILITIES.csv'):
                if (r.get('REGISTRY_ID') or '').strip():
                    fac[r['CASE_NUMBER']].add(r['REGISTRY_ID'].strip())
            dfd = defaultdict(lambda: {'named': set(), 'unnamed': 0})
            for r in self._rows(z, 'CASE_DEFENDANTS.csv'):
                nm = (r.get('DEFENDANT_NAME') or '').strip()
                if nm and has_form(nm):
                    dfd[r['CASE_NUMBER']]['named'].add(nm)
                elif nm:
                    dfd[r['CASE_NUMBER']]['unnamed'] += 1           # may be a person: counted, not kept
            settled = defaultdict(list)
            for r in self._rows(z, 'CASE_ENFORCEMENT_CONCLUSIONS.csv'):
                d = _iso(r.get('SETTLEMENT_ENTERED_DATE')) or _iso(r.get('SETTLEMENT_LODGED_DATE'))
                if d:
                    settled[r['CASE_NUMBER']].append(d)
            laws = defaultdict(set)
            for r in self._rows(z, 'CASE_LAW_SECTIONS.csv'):
                if r.get('STATUTE_CODE'):
                    laws[r['CASE_NUMBER']].add(r['STATUTE_CODE'].strip())
            self.log(f'  epa cases: {len(pen)} penalty rows, {sum(len(v) for v in fac.values())} case-facility links')
            for r in self._rows(z, 'CASE_ENFORCEMENTS.csv'):
                cn = (r.get('CASE_NUMBER') or '').strip()
                if not cn:
                    continue
                p = pen.get(cn, {})
                d = dfd.get(cn)
                facts = {k: v for k, v in {
                    'type': r.get('ACTIVITY_TYPE_DESC'), 'status': r.get('ACTIVITY_STATUS_DESC'), 'status_date': _iso(r.get('ACTIVITY_STATUS_DATE')),
                    'outcome': (r.get('ENF_OUTCOME_DESC') or '').strip() or None, 'fiscal_year': r.get('FISCAL_YEAR') or None,
                    'lead': r.get('LEAD') or None, 'doj_docket': (r.get('DOJ_DOCKET_NMBR') or '').strip() or None,
                    'statutes': sorted(laws.get(cn, ())) or None, 'settlement_dates': sorted(set(settled.get(cn, ()))) or None,
                    'penalty_assessed_total': _num(r.get('TOTAL_PENALTY_ASSESSED_AMT')), 'federal_penalty': _num(p.get('FED_PENALTY')),
                    'state_local_penalty': _num(p.get('ST_LCL_PENALTY')), 'sep': _num(p.get('TOTAL_SEP')),
                    'compliance_action_cost': _num(p.get('COMPLIANCE_ACTION_COST')) or _num(r.get('TOTAL_COMP_ACTION_AMT')),
                    'cost_recovery': _num(r.get('TOTAL_COST_RECOVERY_AMT')), 'penalty_collected': _num(p.get('PENALTY_COLLECTED_AMT')),
                    'facilities_covered': len(fac.get(cn, ())),
                    'defendants_as_named': sorted(d['named']) if d and d['named'] else None,
                    'other_defendants_count': d['unnamed'] if d and d['unnamed'] else None,
                }.items() if v not in (None, '', [])}
                facts['counting_rule'] = 'Case-level amounts: count once per case, never once per covered facility.'
                rec = Record(source=self.name, key=f'EPA_CASE:{cn}', kind='case', name=(r.get('CASE_NAME') or r.get('ACTIVITY_NAME') or cn).strip(),
                             ids=[Ident('EPA_CASE', cn, 'official', 'EPA ICIS')], state=(r.get('STATE_CODE') or '').strip() or None,
                             country='US', status=r.get('ACTIVITY_STATUS_DESC'), url=URL.format(cn), match_by_name=False,
                             facts={'epa_case': facts})
                when = min(settled.get(cn) or [None]) if settled.get(cn) else None
                for frs in sorted(fac.get(cn, ())):
                    f = Record(source=self.name, key=f'FRS:{frs}', kind='facility', name=f'EPA facility {frs}',
                               ids=[Ident('FRS', frs, 'official', 'EPA')], country='US', match_by_name=False)
                    rec.rels.append(Rel('subject_of_enforcement', f, direction='in', start=when, observed=_iso(r.get('ACTIVITY_STATUS_DATE')),
                                        evidence=URL.format(cn), confidence='high', verification='official_record',
                                        source_type=r.get('ACTIVITY_TYPE_DESC'),
                                        note=f"Covered by EPA case {cn} ({r.get('ACTIVITY_TYPE_DESC')}; {(r.get('ENF_OUTCOME_DESC') or '').strip() or 'no outcome recorded'}). "
                                             'Penalties belong to the case, not to each facility.'))
                yield rec
