import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import truck as K  # noqa: E402


NAMES = {1: ('ACME TRUCKNG', 'IN'), 2: ('JANE DOE', 'OH'), 3: ('RICHARD ROE', 'OH'), 4: ('BIG BUS INC', 'OH')}


def row(rep, dot, dead=0, hurt=0, st='OH', cty='35', hz='N', kind='T'):
    n = NAMES.get(dot, ('', ''))
    return dict(crash_carrier_name=n[0], crash_carrier_state=n[1], report_state=st, county_code=cty, report_number=rep, report_date='20260301', dot_number=str(dot), truck_bus_ind=kind, hazmat_released=hz, vehicles_in_accident='2', fatalities=str(dead), injuries=str(hurt))


def co(dot, name, st='OH', rating=''):
    return dict(dot_number=str(dot), legal_name=name, phy_state=st, power_units='9', safety_rating=rating, safety_rating_date='20200102')


ROWS = [row('A1', 1, 2, 1), row('A1', 2, 2, 1), row('A2', 1, 0, 3), row('A3', '', 1), row('A4', 3, 1, cty='999'), row('A5', 4, 0, 1, hz='Y', kind='B')]
CENSUS = [co(1, 'ACME TRUCKING LLC', 'IN', rating='C')]
OOS = [dict(legal_name='UNFIT FREIGHT LLC', dot_number='5', oos_date='2024-05-06', oos_reason='Unsatisfactory = Unfit'), dict(legal_name='X', dot_number='1', oos_date='2024-05-06', oos_reason='New Entrant Revoked - Failure of Safety Audit')]
INSP = [dict(dot_number='1', n='10', viol='7', oos='2')]


class Truck(unittest.TestCase):
    def setUp(self):
        crash, order = K.crashes(ROWS), K.orders(OOS)
        self.want = K.wanted(crash, order)
        self.listed, out, self.counts, self.st = K.build(crash, order, CENSUS, INSP, {'39035': {}}, {'39': 'OH'})
        self.out = [dict(zip(K.ALL_COLS, r)) for r in out]

    def test_one_crash_once(self):                      # two trucks in one crash: one crash, its deaths counted once
        self.assertEqual(self.counts['39035'], dict(truck_total=4, truck_fatal=2, truck_dead=3, truck_hurt=5, truck_bus=1, truck_hz=1))
        self.assertEqual((self.st['crashes'], self.st['dead'], self.st['no_county']), (5, 4, 1))

    def test_listed(self):                              # only deadly ones and spills; people's names never, but counted
        v = {r[0]: dict(zip(K.COLS, r)) for r in self.listed['39035']}
        self.assertEqual(sorted(v), ['OH A1', 'OH A3', 'OH A5'])
        self.assertEqual((v['OH A1']['names'], v['OH A1']['hidden']), ([['ACME TRUCKING LLC', 'IN']], 1))
        self.assertEqual((v['OH A3']['names'], v['OH A3']['hidden']), ([], 1))

    def test_company(self):
        p = {r['name']: r for r in self.out if r['what'] == 'P'}
        self.assertEqual(sorted(p), ['ACME TRUCKING LLC', 'BIG BUS INC', 'UNFIT FREIGHT LLC'])
        a = p['ACME TRUCKING LLC']
        self.assertEqual([a[k] for k in ('crashes', 'fatal', 'dead', 'injured', 'insp', 'iviol', 'ioos', 'rating', 'order', 'states', 'state')], [2, 1, 2, 4, 10, 7, 2, 'C', None, 'IN', ''])
        self.assertEqual([p['UNFIT FREIGHT LLC'][k] for k in ('order', 'ordered', 'viol')], ['U', '2024-05-06', 1])

    def test_nobody_named(self):
        self.assertNotIn('DOE', repr(self.out) + repr(self.listed))
        self.assertNotIn('ROE', repr(self.out) + repr(self.listed))

    def test_wanted(self):
        self.assertEqual(self.want, [1, 2, 3, 4, 5])


if __name__ == '__main__':
    unittest.main()
