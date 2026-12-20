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
        self.assertFalse(os.path.exists(os.path.join(self.d, 'fam', 'o-O2.json')))     # 1 company mine: no page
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


if __name__ == '__main__':
    unittest.main()
