"""MSHA national: every US mine, with dated operator and controller history and rolled-up enforcement.

Reads MSHA's own open-data files (bulk/msha/*.zip, public domain):
- Mines.txt                     every mine ever assigned an MSHA ID (location, type, status, commodity)
- ControllerOperatorHistory.txt who operated each mine and who controlled the operator, with dates
- Violations.txt                every citation and order (rolled up per mine and per controller, by year)
- AssessedViolations.txt        penalties proposed and paid (rolled up the same way)

Controllers that are people stay people (matched by MSHA controller ID only, never by name).
Operators whose name carries no legal form (sole proprietors) are matched by MSHA operator ID only.
A controller is credited with a mine only where its control dates overlap the operator's dates.
"""
import csv
import io
import os
import zipfile
from collections import defaultdict

from .base import Ident, Record, Rel, Source
from .msha import _overlap
from .sec import has_form

URL = 'https://arlweb.msha.gov/OpenGovernmentData/OGIMSHA.asp'
MINE_URL = 'https://www.msha.gov/data-and-reports/mine-data-retrieval-system?mine_id={}'


def _iso(d):
    d = (d or '').strip()
    if len(d) == 10 and d[2] == '/' and d[5] == '/':
        return f'{d[6:]}-{d[:2]}-{d[3:5]}'
    return None


def _rows(path):
    with zipfile.ZipFile(path) as z:
        with z.open(z.namelist()[0]) as h:
            yield from csv.DictReader(io.TextIOWrapper(h, encoding='latin-1', newline=''), delimiter='|')


def _money(x):
    try:
        return float(x or 0)
    except ValueError:
        return 0.0


class MSHANational(Source):
    name = 'msha_national'
    META = {
        'entities': 'Every US mine with an MSHA ID, its operators and controllers (companies and individuals)',
        'records': 'Mine location/type/status, dated operator and controller history, citations, orders and penalties (rolled up)',
        'jurisdictions': 'United States (all states and territories)',
        'freshness': 'MSHA refreshes the files weekly; reloaded on each national ingest',
        'bulk': True, 'live': False,
        'restricted': 'None',
        'redistribution': 'Public domain US government records',
        'completeness': 'National: every mine MSHA has assigned an ID since the 1970s, active and abandoned',
    }

    def __init__(self, folder, since_year=2000, log=print):
        self.folder, self.since, self.log = folder, since_year, log

    def _path(self, n):
        return os.path.join(self.folder, n)

    def rollups(self):
        """Per mine and per controller: citations, S&S citations, orders, assessed and paid penalties, by calendar year."""
        mine = defaultdict(lambda: defaultdict(lambda: [0, 0, 0, 0.0, 0.0]))
        ctl = defaultdict(lambda: defaultdict(lambda: [0, 0, 0, 0.0, 0.0]))
        n = 0
        for r in _rows(self._path('Violations.zip')):
            y = (r.get('CAL_YR') or '').strip()
            if not y.isdigit() or int(y) < self.since:
                continue
            order = 'order' in (r.get('CIT_ORD_SAFE') or '').lower()
            ss = (r.get('SIG_SUB') or '') == 'Y'
            for agg, k in ((mine, r.get('MINE_ID')), (ctl, r.get('CONTROLLER_ID'))):
                if k:
                    a = agg[k][y]
                    a[0] += 1; a[1] += ss; a[2] += order
            n += 1
        self.log(f'  msha violations rolled up: {n}')
        n = 0
        for r in _rows(self._path('AssessedViolations.zip')):
            y = (r.get('ISSUE_DT') or '')[-4:]
            if not y.isdigit() or int(y) < self.since:
                continue
            a = mine[r.get('MINE_ID')][y] if r.get('MINE_ID') else None
            if a:
                a[3] += _money(r.get('CURRENT_ASSESSMENT_AMT') or r.get('PROPOSED_PENALTY_AMT'))
                a[4] += _money(r.get('PAID_PROPOSED_PENALTY_AMT'))
            n += 1
        self.log(f'  msha assessments rolled up: {n}')
        return mine, ctl

    @staticmethod
    def _facts(by_year):
        if not by_year:
            return None
        tot = [sum(v[i] for v in by_year.values()) for i in range(5)]
        return {'citations': tot[0], 'significant_and_substantial': tot[1], 'orders': tot[2],
                'penalties_assessed': round(tot[3], 2), 'penalties_paid': round(tot[4], 2),
                'by_year': {y: {'citations': v[0], 'ss': v[1], 'orders': v[2], 'assessed': round(v[3], 2), 'paid': round(v[4], 2)}
                            for y, v in sorted(by_year.items())}}

    def party(self, scheme, pid, name, person, state):
        rec = Record(source=self.name, key=f'{scheme}:{pid}', kind='person' if person else 'org', name=name or f'{scheme} {pid}',
                     ids=[Ident(scheme, str(pid), 'official', 'MSHA')], country='US',
                     state=None if person else state, match_by_name=(not person) and has_form(name))
        if person:
            rec.facts = {'label': 'individual, as named in MSHA records'}
        return rec

    def records(self):
        hist = defaultdict(list)
        for r in _rows(self._path('ControllerOperatorHistory.zip')):
            if r.get('MINE_ID'):
                hist[r['MINE_ID']].append(r)
        mine_roll, ctl_roll = self.rollups()
        for m in _rows(self._path('Mines.zip')):
            mid = m.get('MINE_ID')
            if not mid:
                continue
            st = (m.get('STATE') or '').strip() or None
            try:
                lon, lat = float(m.get('LONGITUDE') or ''), float(m.get('LATITUDE') or '')
            except ValueError:
                lon = lat = None
            rec = Record(source=self.name, key=f'MSHA_MINE:{mid}', kind='mine', name=(m.get('CURRENT_MINE_NAME') or '').strip() or f'Mine {mid}',
                         ids=[Ident('MSHA_MINE', mid, 'official', 'MSHA')], state=st, country='US', status=m.get('CURRENT_MINE_STATUS'),
                         url=MINE_URL.format(mid), match_by_name=False,
                         facts={'coal_or_metal': {'C': 'coal', 'M': 'metal/nonmetal'}.get(m.get('COAL_METAL_IND'), m.get('COAL_METAL_IND')),
                                'mine_type': m.get('CURRENT_MINE_TYPE'), 'status': m.get('CURRENT_MINE_STATUS'),
                                'status_date': _iso(m.get('CURRENT_STATUS_DT')), 'county': (m.get('FIPS_CNTY_NM') or '').strip() or None,
                                'commodity': m.get('PRIMARY_SIC') or None, 'employees': m.get('NO_EMPLOYEES') or None,
                                'lat': lat, 'lon': lon, 'msha_enforcement_since_' + str(self.since): self._facts(mine_roll.get(mid))})
            for h in hist.get(mid, []):
                oid = h.get('OPERATOR_ID')
                if not oid:
                    continue
                op = self.party('MSHA_OPERATOR', oid, h.get('OPERATOR_NAME'), False, st)
                o1, o2 = _iso(h.get('OPERATOR_START_DT')), _iso(h.get('OPERATOR_END_DT'))
                rec.rels.append(Rel('operated_by', op, start=o1, end=o2, evidence=URL, confidence='high',
                                    verification='official_record', note='MSHA operator history'))
                cid = h.get('CONTROLLER_ID')
                if cid:
                    person = (h.get('CONTROLLER_TYPE') or '').upper().startswith('P')
                    ctl = self.party('MSHA_CONTROLLER', cid, h.get('CONTROLLER_NAME'), person, None)
                    if cid in ctl_roll:
                        ctl.facts[f'msha_citations_while_in_control_since_{self.since}'] = self._facts(ctl_roll[cid])
                    win = _overlap(o1, o2, _iso(h.get('CONTROLLER_START_DT')), _iso(h.get('CONTROLLER_END_DT')))
                    if win:
                        note = f"MSHA controller of this mine while {h.get('OPERATOR_NAME')} operated it"
                        rec.rels.append(Rel('controlled_by', ctl, start=win[0], end=win[1], evidence=URL, confidence='high',
                                            verification='official_record', note=note))
                        op.rels.append(Rel('controlled_by', ctl, start=win[0], end=win[1], evidence=URL, confidence='high',
                                           verification='official_record', note=f'MSHA lists this controller for mine {mid} during these dates'))
            yield rec
