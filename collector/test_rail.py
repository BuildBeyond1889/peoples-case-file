import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_companies as EC  # noqa: E402
import rail  # noqa: E402

CTY = {'21095': {'state': 'KY', 'name': 'Harlan County'}, '09110': {'state': 'CT', 'name': 'Capitol Planning Region'}}


def acc(key, rep, name, joint='1', **k):
    return dict({'incidentkey': key, 'reportkey': rep, 'date': '2020-05-01T00:00:00.000', 'name': name, 'jointcd': joint, 'type': '01', 'statecode': '21', 'countycode': '95', 'countyname': 'HARLAN', 'latitude': '36.8',
                 'longitude': '-83.3', 'hz': '0', 'evac': '0', 'cost': '50000', 'cause': 'T110', 'killed': '0', 'hurt': '0'}, **k)


def cross(rep, **k):
    return dict({'reportkey': rep, 'date': '2021-01-02T00:00:00.000', 'name': 'CSX Transportation', 'statecode': '21', 'countycode': '095', 'kind': 'Public', 'cross': '123456A', 'road': 'MAIN ST', 'user': 'A', 'killed': '1', 'hurt': '0'}, **k)


def cas(name, who, fatal, n, s='21', c='95'):
    return {'name': name, 'statecode': s, 'countycode': c, 'who': who, 'fatality': fatal, 'n': str(n)}


def build(a=(), x=(), c=(), find=lambda *v: '09110'):
    listed, out, counts, st = rail.build({'fra_acc': a, 'fra_cross': x, 'fra_cas': c}, CTY, {'21': 'KY', '09': 'CT'}, find)
    return {f: [dict(zip(rail.COLS, r)) for r in v] for f, v in listed.items()}, [dict(zip(rail.ALL_COLS, r)) for r in out], counts, st


class Rail(unittest.TestCase):
    def test_one_accident_two_railroads(self):
        rows, out, counts, st = build([acc('K1', 'B', 'Norfolk Southern Railway Company', '2', cost='70000'), acc('K1', 'A', 'BNSF Railway Company', hz='2'), acc('K1', 'A', 'BNSF Railway Company', '3')])
        self.assertEqual((len(rows['21095']), rows['21095'][0]['name'], rows['21095'][0]['owners'], rows['21095'][0]['cost']), (1, 'BNSF Railway Company', [['Norfolk Southern Railway Company']], 70000))
        self.assertEqual(sorted((r['name'], r['trains'], r['viol']) for r in out), [('BNSF Railway Company', 1, 1), ('Norfolk Southern Railway Company', 1, 1)])
        self.assertEqual((counts['21095']['rail_trains'], counts['21095']['rail_cost'], counts['21095']['rail_hz'], st['trains'], st['reports']), (1, 70000, 1, 1, 3))

    def test_crossings_come_from_one_form(self):
        rows, _, counts, st = build([acc('K1', 'A', 'BNSF Railway Company', type='07'), acc('K2', 'B', 'BNSF Railway Company', type='08')], [cross('X1'), cross('X1'), cross('X2', kind='Private', user='')])
        self.assertEqual((st['at_crossings'], counts['21095']['rail_trains'], counts['21095']['rail_cross']), (1, 1, 2))      # 08 is where two rail lines cross
        a, b = sorted((r for r in rows['21095'] if r['what'] == 'X'), key=lambda r: r['id'])
        self.assertEqual((a['road'], a['cross'], a['user'], b['road'], b['cross'], b['user']), ('MAIN ST', '123456A', 'car', None, None, 'other'))      # a private crossing's road is never shown

    def test_casualties(self):
        _, out, counts, st = build(c=[cas('BNSF Railway Company', 'A', 'No', 5), cas('BNSF Railway Company', 'E', 'Yes', 2), cas('BNSF Railway Company', 'C', 'Yes', 1), cas('BNSF Railway Company', 'A', 'Yes', 3, '09', '9')])
        self.assertEqual(counts, {'21095': dict.fromkeys(rail.COUNTS, 0) | {'rail_dead': 3, 'rail_tdead': 2, 'rail_hurt': 5, 'rail_whurt': 5}})
        self.assertEqual([(r['state'], r['dead'], r['tdead'], r['wdead'], r['injured'], r['whurt']) for r in out], [('CT', 3, 0, 3, 0, 0), ('KY', 3, 2, 0, 5, 5)])
        self.assertEqual((st['dead'], st['casualties_no_county']), (6, 3))

    def test_connecticut_by_map_point(self):
        rows, _, counts, _ = build([acc('K1', 'A', 'BNSF Railway Company', statecode='09', countycode='3')], [cross('X1', statecode='09', countycode='003')])
        self.assertEqual((list(rows), counts['09110']['rail_total']), (['09110'], 1))

    def test_names(self):
        self.assertEqual(rail.named('Amtrak (National Railroad Passenger Corporation)'), 'National Railroad Passenger Corporation')
        self.assertTrue(EC.legal(rail.named('Amtrak (National Railroad Passenger Corporation)'), ()))
        self.assertEqual(rail.named('CSX Transportation'), 'CSX Transportation')
        self.assertIsNone(rail.named('John Q Smith'))
        self.assertTrue(rail.may_show('Ann Arbor Railroad'))

    def test_never_asks_for_personal_fields(self):
        for k in rail.PAGES:
            for w in ('narrative', 'age', 'gender', 'job', 'injury', 'drug', 'alcohol'):
                self.assertNotIn(w, rail.url(k).lower().replace('damage', ''))


if __name__ == '__main__':
    unittest.main()
