"""EPA FRS affiliations: who EPA programs record as a facility's owner, operator or parent company.

Reads NATIONAL_ORGANIZATION_FILE.CSV from bulk/epa/national_combined.zip (public domain). Each row says: for EPA
program X (RCRA, TRI, NPDES, air...), facility FRS Y lists organization Z as OWNER / OPERATOR / PARENT COMPANY, sometimes
with dates and a DUNS number.

Rules:
- Only OWNER, OPERATOR, OWNER/OPERATOR and PARENT COMPANY rows; mailing addresses, transporters, contacts are skipped.
- Only priority facilities (those with an EPA enforcement case, a formal action, a penalty, or a significant-violator
  flag in ECHO), so the national graph grows where it matters first.
- Everything stays `self_reported` / medium confidence: one FRS ID can lump several businesses at one address.
- Organization names are matched to companies only by the engine's normal rules (exact legal name plus corroboration).
- A name with no legal form that doesn't look like a government body is likely a person: the name is NOT stored;
  the facility only gets a count of such owners/operators. Phone numbers, emails and contact people are never read.
"""
import csv
import io
import os
import re
import zipfile
from collections import defaultdict

from .. import normalize as N
from .base import Ident, Record, Rel, Source
from .sec import has_form

GOV = re.compile(r'\b(city|county|state|commonwealth|department|dept|authority|district|university|college|school|board|'
                 r'commission|village|town|township|borough|parish|agency|bureau|tribe|tribal|nation|federal|united states|u\.?s\.?|'
                 r'navy|army|air force|corps|municipal|public|utilities|water|sewer|port|airport|hospital|church)\b', re.I)
KEEP = {'OWNER': ('owned_by',), 'OPERATOR': ('operated_by',), 'OWNER/OPERATOR': ('owned_by', 'operated_by'),
        'PARENT COMPANY': ('reported_parent',)}
MON = {m: i for i, m in enumerate(['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'], 1)}


def _date(d, this_year=2026):
    d = (d or '').strip().upper()
    m = re.match(r'^(\d{2})-([A-Z]{3})-(\d{2})$', d)
    if m and m.group(2) in MON:
        yy = int(m.group(3))
        y = 2000 + yy if yy <= this_year % 100 else 1900 + yy
        return f'{y}-{MON[m.group(2)]:02d}-{int(m.group(1)):02d}'
    if len(d) == 10 and d[2] == '/' and d[5] == '/':
        return f'{d[6:]}-{d[:2]}-{d[3:5]}'
    return None


def priority_facilities(epa_folder, cases_folder, log=print):
    """FRS IDs with an enforcement case, a formal action, a penalty or a significant-violation flag."""
    out = set()
    p = os.path.join(cases_folder, 'case_downloads.zip')
    if os.path.exists(p):
        with zipfile.ZipFile(p) as z, z.open('CASE_FACILITIES.csv') as h:
            for r in csv.DictReader(io.TextIOWrapper(h, encoding='latin-1', newline='')):
                if (r.get('REGISTRY_ID') or '').strip():
                    out.add(r['REGISTRY_ID'].strip())
    n_cases = len(out)
    with zipfile.ZipFile(os.path.join(epa_folder, 'echo_exporter.zip')) as z:
        name = next(n for n in z.namelist() if n.lower().endswith('.csv'))
        with z.open(name) as h:
            for r in csv.DictReader(io.TextIOWrapper(h, encoding='latin-1', newline='')):
                if (r.get('FAC_SNC_FLG') == 'Y' or float(r.get('FAC_FORMAL_ACTION_COUNT') or 0) > 0
                        or float(r.get('FAC_TOTAL_PENALTIES') or 0) > 0):
                    out.add((r.get('REGISTRY_ID') or '').strip())
    out.discard('')
    log(f'  priority facilities: {len(out)} ({n_cases} from enforcement cases)')
    return out


class FRSAffiliations(Source):
    name = 'frs_affiliation'
    META = {
        'entities': 'Organizations EPA programs list as owner / operator / parent company of a facility',
        'records': 'Facility FRS ID, program and program ID, affiliation type, dates, organization name and state',
        'jurisdictions': 'United States',
        'freshness': 'FRS national file, refreshed by EPA periodically',
        'bulk': True, 'live': False, 'restricted': 'None',
        'redistribution': 'Public domain US government records',
        'completeness': 'Partial and self-reported by program; loaded for priority facilities first',
    }

    def __init__(self, epa_folder, cases_folder, log=print, priority=None):
        self.epa, self.cases, self.log = epa_folder, cases_folder, log
        self.priority = priority

    def rows(self):
        with zipfile.ZipFile(os.path.join(self.epa, 'national_combined.zip')) as z, z.open('NATIONAL_ORGANIZATION_FILE.CSV') as h:
            yield from csv.DictReader(io.TextIOWrapper(h, encoding='latin-1', newline=''))

    def records(self):
        pri = self.priority if self.priority is not None else priority_facilities(self.epa, self.cases, self.log)
        by_fac = defaultdict(dict)        # frs -> {(type, legal, start, end): (row, name)}
        people = defaultdict(int)
        for r in self.rows():
            frs = (r.get('REGISTRY_ID') or '').strip()
            aff = (r.get('AFFILIATION_TYPE') or '').strip().upper()
            if aff not in KEEP or frs not in pri:
                continue
            nm = re.sub(r'\s+', ' ', (r.get('ORG_NAME') or '')).strip()
            if not nm:
                continue
            if not has_form(nm) and not GOV.search(nm):
                people[frs] += 1                     # likely a person: name not kept
                continue
            for t in KEEP[aff]:
                k = (t, N.legal_key(nm), _date(r.get('START_DATE')), _date(r.get('END_DATE')))
                by_fac[frs].setdefault(k, (r, nm))
        self.log(f'  affiliations kept for {len(by_fac)} facilities; {sum(people.values())} person-like names not stored')
        for frs in sorted(set(by_fac) | set(people)):
            fac = Record(source=self.name, key=f'FRS:{frs}', kind='facility', name=f'EPA facility {frs}',
                         ids=[Ident('FRS', frs, 'official', 'EPA')],
                         country='US', match_by_name=False)
            if people.get(frs):
                fac.facts = {'frs_unnamed_owner_operator_count': people[frs]}
            for (t, legal, start, end), (r, nm) in by_fac.get(frs, {}).items():
                st = (r.get('STATE_CODE') or '').strip() or None
                org = Record(source=self.name, key=f'org:{legal}:{st or ""}', kind='org', name=nm,
                             state=st if st in N.US else None, country='US' if st in N.US else None,
                             match_by_name=has_form(nm),     # government bodies: kept, but only joined by identifiers
                             facts={'duns_as_reported_to_epa': (r.get('DUNS_NUMBER') or '').strip()} if (r.get('DUNS_NUMBER') or '').strip() else {})
                fac.rels.append(Rel(t, org, start=start, end=end, evidence=f"https://frs-public.epa.gov/ords/frs_public2/fii_query_detail.disp_program_facility?p_registry_id={frs}",
                                    confidence='medium', verification='self_reported', source_type=f"{r.get('AFFILIATION_TYPE')} ({r.get('PGM_SYS_ACRNM')})",
                                    note=f"As reported to EPA {r.get('PGM_SYS_ACRNM')} ({r.get('PGM_SYS_ID')}) as {r.get('AFFILIATION_TYPE')}. "
                                         'One FRS facility can combine several businesses at one address.'))
            yield fac
