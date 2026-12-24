"""Company family pages (families.py): joins by official ID only; individuals get no page; suppressions apply."""
import json, os, tempfile, unittest, zipfile
from unittest import mock

import families
import national as N


def mine(mid, ctl, cid, op, oid, cit, person=0, op_person=0, status='Active'):
    r = dict.fromkeys(N.MINE_COLS)
    r.update(id=mid, name='Mine ' + mid, kind='coal', status=status, operator=op, operator_id=oid, controller=ctl,
             controller_id=cid, controller_person=person, citations=cit, sig_sub=1, last5=1, proposed=10, paid=5,
             operator_person=op_person)
    return [r[c] for c in N.MINE_COLS]


def tri(tid, frs, parent, lbs):
    r = dict.fromkeys(N.TRI_COLS)
    r.update(tri=tid, frs=frs, name='Plant ' + tid, parent=parent, lbs=lbs, year=2025, carcinogen_lbs=1)
    return [r[c] for c in N.TRI_COLS]


class Families(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.d, 'c'))
        meta = {'built': '2026-12-20', 'cols': {'fac': N.FAC_COLS, 'mines': N.MINE_COLS, 'tri': N.TRI_COLS},
                'sources': {'msha_mines': {}, 'tri': {}, 'echo': {}}}
        json.dump(meta, open(os.path.join(self.d, 'meta.json'), 'w'))
        json.dump({'rows': [['21095', 'Harlan', 'KY'], ['54005', 'Boone', 'WV']]}, open(os.path.join(self.d, 'counties.json'), 'w'))
        fac = dict.fromkeys(N.FAC_COLS)
        fac.update(frs='110', name='Plant T1', level=2, qtrs_nc=4, formal_5y=1, penalties_5y=100,
                   dmr=[{'id': 'KY1', 'exceedances': 3}])
        c1 = {'fac': [[fac[c] for c in N.FAC_COLS]], 'tri': [tri('T1', '110', 'ACME HOLDINGS INC', 50)],
              'mines': [mine('1', 'Coal Co LLC', 'C1', 'Op A LLC', 'O1', 10), mine('2', 'John Smith', 'P9', 'Op A LLC', 'O1', 3, person=1),
                        mine('3', 'Coal Co LLC', 'C1', 'Jane Doe', 'O7', 4, op_person=1)]}
        c2 = {'fac': [], 'tri': [tri('T2', None, 'ACME HOLDINGS INC', 20)],
              'mines': [mine('4', 'Coal Co LLC', 'C1', 'Op B Inc', 'O2', 7, status='Abandoned'), mine('5', 'X', '*No_LID', 'Op B Inc', '*No_LID', 1)]}
        json.dump(c1, open(os.path.join(self.d, 'c', '21095.json'), 'w'))
        json.dump(c2, open(os.path.join(self.d, 'c', '54005.json'), 'w'))
        json.dump({'cols': ['kind', 'id', 'name', 'counties'], 'rows': [['controller', 'C1', 'Coal Co LLC', ['21095']],
                   ['parent', None, 'ACME HOLDINGS INC', ['21095']]]}, open(os.path.join(self.d, 'search.json'), 'w'))

    def page(self, k):
        d = json.load(open(os.path.join(self.d, 'fam', k + '.json')))
        for t in ('mines', 'past', 'facilities'):
            if t in d:
                d[t] = [dict(zip(d[t]['cols'], r)) for r in d[t]['rows']]
        return d

    def test_names_from_labor_records(self):
        """A page that is only a name gets awards and a parent of its own; one that shares a mine company's name gets no parent."""
        import gzip
        cols = ['case', 'name', 'fips', 'state', 'end', 'viol', 'back', 'penalty', 'workers', 'minors']
        row = lambda i, nm, f, s: [i, nm, f, s, '2025-01-01', 1, 5, 0, 1, 0]
        rows = [row(1, 'Zed Bakery LLC', '21095', 'KY'), row(2, 'Op B Inc', '21095', 'KY'), row(3, 'Zed Holdings Inc', '54005', 'WV')]
        with gzip.open(os.path.join(self.d, 'wage_rows.json.gz'), 'wt') as f:
            json.dump({'cols': cols, 'rows': rows}, f)
        p = os.path.join(self.d, 'meta.json')
        m = json.load(open(p))
        m['cols']['wage'] = cols
        m['sources'].update(whd={}, usas={}, sec_ex={})
        json.dump(m, open(p, 'w'))
        os.makedirs(os.path.join(self.d, 'wh'))
        rec = lambda nm, st: [nm, None, None, st, 10.0, 1, 0, [], []]
        usas = {(2025, 'contracts'): {'rec': {'U1': rec('ZED BAKERY LLC', 'KY'), 'U2': rec('OP B INC', 'KY'), 'U3': rec('OP B INC', 'WV')}}}
        co = {7: {'cik': 7, 'name': 'Zed Holdings Inc', 'tickers': [], 'exchanges': [], 'inc': 'DE', 'hq': 'LEXINGTON, KY', 'edgar': '', 'states': {'DE', 'KY', 'WV'}, 'former': [], 'subs_src': None}}
        subs = {'zed bakery llc': [('Zed Bakery LLC', 7)], 'op b inc': [('Op B Inc', 7)]}
        os.makedirs(os.path.join(self.d, 'sec', 'c'))
        for n in ('meta', 'index'):
            json.dump({}, open(os.path.join(self.d, 'sec', n + '.json'), 'w'))
        with mock.patch.object(families.corporate, 'load_sec', lambda d: (co, {}, subs)):
            st = families.build(self.d, self.d, os.path.join(self.d, 'sec'), None, {'usas': usas, 'meta': {}})
        w = {}
        for f in os.listdir(os.path.join(self.d, 'wp')):
            w.update(json.load(open(os.path.join(self.d, 'wp', f)))['pages'])
        zed, twin = w['w-zed-bakery-llc'], w['w-op-b-inc']
        self.assertEqual((zed['money']['usas']['recipients'][0]['uei'], zed['corporate']['sec_parent_lists'][0]['cik'], zed['sources']), ('U1', 7, {'whd': 1, 'usas': 1, 'sec_ex': 1}))
        self.assertEqual([r['uei'] for r in twin['money']['usas']['recipients']], ['U2'])
        self.assertNotIn('corporate', twin)                 # which of the two companies it is, nothing says
        self.assertEqual([r['uei'] for r in self.page('o-O2')['money']['usas']['recipients']], ['U3'])
        self.assertEqual((st['name_pages']['pages'], st['name_pages']['matched'], st['name_pages']['parent']), (3, 3, 1))
        fam = json.load(open(os.path.join(self.d, 'fam', 'f-s7.json')))
        self.assertLessEqual({'w-zed-bakery-llc', 'w-zed-holdings-inc'}, {x['key'] for x in fam['members']})
        lk = json.load(open(os.path.join(self.d, 'links.json')))
        self.assertIn('w-zed-bakery-llc', json.dumps(lk))

    def test_dates(self):
        """Start dates and earlier stints from MSHA's history; the 1950 stand-in is unknown; no individual's name or ID gets through."""
        cols = ['CONTROLLER_ID', 'CONTROLLER_NAME', 'CONTROLLER_START_DT', 'CONTROLLER_END_DT', 'CONTROLLER_TYPE', 'MINE_ID', 'MINE_NAME',
                'MINE_STATUS', 'OPERATOR_ID', 'OPERATOR_NAME', 'OPERATOR_START_DT', 'OPERATOR_END_DT']
        rows = [['C1', 'Coal Co LLC', '03/01/1990', '', 'COMPANY', '1', 'Mine 1', 'Active', 'O1', 'Op A LLC', '05/01/2001', ''],
                ['C1', 'Coal Co LLC', '03/01/1990', '', 'COMPANY', '1', 'Mine 1', 'Active', 'O8', 'Old Op Inc', '03/01/1990', '05/01/2001'],
                ['C1', 'Coal Co LLC', '01/01/1980', '01/01/1985', 'COMPANY', '1', 'Mine 1', 'Active', 'O8', 'Old Op Inc', '01/01/1980', '01/01/1985'],
                ['C1', 'Coal Co LLC', '01/01/1950', '', 'COMPANY', '4', 'Mine 4', 'Abandoned', 'O2', 'Op B Inc', '01/01/1950', ''],
                ['P7', 'Mary Roe', '01/01/1990', '01/01/1995', 'PERSON', '9', 'Mine 9', 'Abandoned', 'O1', 'Op A LLC', '01/01/1990', '01/01/1995']]
        with zipfile.ZipFile(os.path.join(self.d, 'ControllerOperatorHistory.zip'), 'w') as z:
            z.writestr('h.txt', '\n'.join('|'.join(r) for r in [cols] + rows))
        with mock.patch.object(families.privacy, 'load_suppressions', return_value=[]):
            families.build(self.d, self.d)
        c = {m['id']: m for m in self.page('c-C1')['mines']}
        self.assertEqual((c['1']['since'], c['1']['earlier'], c['1']['op_since']), ('1990-03-01', [['1980-01-01', '1985-01-01']], '2001-05-01'))
        self.assertEqual((c['4']['since'], c['4']['op_since']), (None, None))
        self.assertIsNone(c['3']['since'])                             # not in the history at all: unknown
        o = self.page('o-O1')
        self.assertEqual([(p['id'], p['from'], p['to']) for p in o['past']], [('9', '1990-01-01', '1995-01-01')])
        self.assertEqual({m['id']: m['ctl_since'] for m in o['mines']}, {'1': '1990-03-01', '2': None})
        self.assertNotIn('Roe', open(os.path.join(self.d, 'fam', 'o-O1.json')).read())

    def test_pages(self):
        with mock.patch.object(families.privacy, 'load_suppressions', return_value=[]):
            st = families.build(self.d, self.d)
        c = self.page('c-C1')
        self.assertEqual(c['totals']['mines'], 3)
        self.assertEqual(c['totals']['states'], ['KY', 'WV'])
        self.assertEqual(c['totals']['citations'], 21)
        self.assertEqual(c['mines'][0]['status'], 'Active')
        self.assertEqual([o['id'] for o in c['operators']], ['O1', 'O2'])     # the individual operator is not listed
        self.assertEqual([m['operator_person'] for m in c['mines'] if m['id'] == '3'], [1])
        self.assertFalse(os.path.exists(os.path.join(self.d, 'fam', 'c-P9.json')))      # individual controller: no page
        self.assertFalse(os.path.exists(os.path.join(self.d, 'fam', 'o-O7.json')))
        self.assertFalse(any('No_LID' in f for f in os.listdir(os.path.join(self.d, 'fam'))))
        self.assertTrue(os.path.exists(os.path.join(self.d, 'fam', 'o-O1.json')))      # 2 mines
        o2 = self.page('o-O2')                                                         # one company mine: a page of its own
        self.assertEqual((o2['totals']['mines'], o2['mines'][0]['id'], o2['mines'][0]['controller']), (1, '4', 'Coal Co LLC'))
        self.assertEqual((st['operators'], st['operators_one_mine']), (2, 1))
        p = self.page('p-acme-holdings-inc')
        self.assertEqual(p['totals']['facilities'], 2)
        self.assertEqual(p['totals']['epa_linked'], 1)                 # joined by FRS ID only
        self.assertEqual(p['totals']['readings_over_limits'], 3)
        self.assertEqual(p['facilities'][0]['epa']['level'], 2)
        self.assertIsNone(p['facilities'][1]['epa'])
        s = json.load(open(os.path.join(self.d, 'search.json')))
        self.assertEqual([r[4] for r in s['rows']], ['c-C1', 'p-acme-holdings-inc'])
        self.assertEqual(st['controllers'], 1)

    def test_suppression(self):
        sup = [{'id': 'P-0001', 'status': 'confirmed', 'scope': 'record', 'fields': [], 'match': {'file': 'county.json', 'key': 'id', 'value': '1'}},
               {'id': 'P-0002', 'status': 'confirmed', 'scope': 'record', 'fields': [], 'match': {'file': 'family.json', 'key': 'id', 'value': 'O1'}}]
        with mock.patch.object(families.privacy, 'load_suppressions', return_value=sup):
            families.build(self.d, self.d)
        self.assertEqual([m['id'] for m in self.page('c-C1')['mines']], ['3', '4'])
        self.assertFalse(os.path.exists(os.path.join(self.d, 'fam', 'o-O1.json')))

    def test_one_mine_operator_whose_mine_is_suppressed_gets_no_page(self):
        sup = [{'id': 'P-0003', 'status': 'confirmed', 'scope': 'record', 'fields': [], 'match': {'file': 'county.json', 'key': 'id', 'value': '4'}}]
        with mock.patch.object(families.privacy, 'load_suppressions', return_value=sup):
            st = families.build(self.d, self.d)
        self.assertFalse(os.path.exists(os.path.join(self.d, 'fam', 'o-O2.json')))
        self.assertEqual(st['operators_one_mine'], 0)


if __name__ == '__main__':
    unittest.main()
