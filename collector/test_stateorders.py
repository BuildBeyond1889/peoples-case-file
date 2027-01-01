import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stateorders as S  # noqa: E402

D = f'{int(S.N.TODAY[:4]) - 1}-03-04T00:00:00.000'
CTY = {'48201': {'state': 'TX', 'name': 'Harris County'}, '09190': {'state': 'CT', 'name': 'Western Connecticut'}, '10005': {'state': 'DE', 'name': 'Sussex County'}}


class Areas:
    def containing(self, x, y):
        return ['10005'] if x < 0 else []


def tx(i, name='ACME REFINING, INC.', county='HARRIS', program='AIR QUALITY'):
    return {'program': program, 'tceqdocketno': i, 'respondent_name': name, 'county': county, 'order_date': D, 'penalty_assessed': '5000', 'payable_amount': '4000'}


class StateOrders(unittest.TestCase):
    def build(self, **files):
        listed, out, counts, st = S.build(files, {('CT', 'bethel'): '09190'}, CTY, Areas())
        return listed, [dict(zip(S.ALL_COLS, r)) for r in out], counts, st

    def test_texas(self):                               # a repeated row is one order; a person is counted, never named; a licence case is left out
        listed, out, counts, st = self.build(state_tx=[tx('A'), tx('A'), tx('B', 'Jane Doe'), tx('C', county='*MULTIPLE'), tx('D', program='OCCUPATIONAL LICENSING')], state_txj=[dict(tx('E'), tceqdocketno=None, district_court_docket_no='D-1')])
        self.assertEqual([(x['id'], x['fips'], x['fine'], x['pay'], x['about'], x['judgments']) for x in out], [('TXOA', '48201', 5000, 4000, 'air', 0), ('TXOC', None, 5000, 4000, 'air', 0), ('TXJD-1', '48201', 5000, 4000, 'air', 1)])
        self.assertEqual(counts['48201'], {'state_total': 3, 'state_judgments': 1, 'state_fines': 15000, 'state_private': 1})
        self.assertNotIn('Doe', repr(listed) + repr(out))

    def test_others(self):
        ct = [{'date_issued': D, 'respondent': 'Acme LLC', 'town': 'Bethel', 'deep_program': 'Air', 'penalty_amount': '1,750', 'path': {'url': 'https://portal.ct.gov/x/COAR1.pdf'}, 'violation_description': 'Jane Doe did it'}]
        de = [{'date_of_order': D, 'sitename': 'James Thompson & Co., Inc. and Alphatex, LLC', 'penalty': '30000', 'enforcement_order_number': '7', 'the_geom': {'coordinates': [-75.2, 38.6]}, 'link': 'https://elsewhere.example/x'}]
        _, out, counts, st = self.build(state_ct=ct, state_de=de)
        self.assertEqual([(x['name'], x['state'], x['fips'], x['fine'], bool(x['url'])) for x in out], [('Acme LLC', 'CT', '09190', 1750, True), ('James Thompson & Co., Inc.', 'DE', '10005', 30000, False), ('Alphatex, LLC', 'DE', '10005', 30000, False)])
        self.assertEqual((st['orders'], counts['10005']['state_fines']), (2, 30000))      # two companies, one order, one fine

    def test_blank_amount(self):                        # a list without an amount must not stop the company pages
        import families
        ct = [{'date': D, 'respondent': 'Acme LLC', 'town': 'Bethel', 'program': 'Air', 'path': {'url': 'https://portal.ct.gov/x/A1.pdf'}}]
        _, out, _, _ = self.build(state_ct1=ct)
        self.assertIsNone(out[0]['fine'])
        b = families.osha_block(out + [dict(out[0], fine=500)], 50, 'state')
        self.assertEqual((b['fine'], b['orders'], b['total']), (500, 2, 2))


if __name__ == '__main__':
    unittest.main()
