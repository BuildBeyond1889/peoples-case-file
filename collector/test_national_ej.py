"""National Open EJ Score (collector/national.py ej): distances, state percentiles, missing never zero."""
import os
import tempfile
import unittest

os.environ['TPC_TEST'] = '1'
import national as N  # noqa: E402

MI = 1.609344 / 111.0     # one mile in degrees of latitude


def row(cols, **kw):
    return [kw.get(c) for c in cols]


class NationalEJ(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        # block groups: (geoid, lon, lat, pop, pov_universe, low_income, under5, over64)
        self.bgs = [
            ('210950001001', -83.0, 37.0, 1000, 1000, 600, 50, 200),          # next to a high-priority site
            ('210950001002', -83.0, 37.0 + 2 * MI, 1000, 1000, 100, 50, 100),  # 2 miles away: counts half
            ('210950001003', -83.0, 38.0, 1000, 1000, 100, 50, 100),          # far away
            ('210950001004', -83.0, 38.1, 0, 0, 0, 0, 0),                     # no residents: left out
            ('091104001011', -72.7, 41.7, 500, 500, 50, 20, 50),              # CT planning-region code
        ]
        cen = os.path.join(self.tmp, 'cen.txt')
        with open(cen, 'w', encoding='utf-8') as f:
            f.write('STATEFP,COUNTYFP,TRACTCE,BLKGRPCE,POPULATION,LATITUDE,LONGITUDE\n')
            for g, lon, lat, pop, *_ in self.bgs:
                county = '003' if g[:2] == '09' else g[2:5]            # 2020 centers: old CT county
                f.write(f'{g[:2]},{county},{g[5:11]},{g[11]},{pop},{lat},{lon}\n')
        c17 = os.path.join(self.tmp, 'c17.dat')
        with open(c17, 'w', encoding='latin-1') as f:
            f.write('GEO_ID|' + '|'.join(f'C17002_E00{k}' for k in range(1, 9)) + '\n')
            for g, *_, pu, li, u5, o64 in self.bgs:
                f.write(f'1500000US{g}|{pu}|{li}|0|0|0|0|0|{pu - li}\n')
        b01 = os.path.join(self.tmp, 'b01.dat')
        with open(b01, 'w', encoding='latin-1') as f:
            f.write('GEO_ID|' + '|'.join(f'B01001_E0{k:02d}' for k in range(1, 50)) + '\n')
            for g, _, _, pop, _, _, u5, o64 in self.bgs:
                v = [0] * 49
                v[0], v[2], v[19] = pop, u5, o64
                f.write(f'1500000US{g}|' + '|'.join(map(str, v)) + '\n')
        site = row(N.FAC_COLS, frs='1', lon=-83.0, lat=37.0 + 0.2 * MI, level=2, loc_ok=1, exceed_13q=6)
        far_site = row(N.FAC_COLS, frs='2', lon=-90.0, lat=30.0, level=1, loc_ok=0)   # not drawn: not counted
        self.fac = {'21095': [site, None, far_site]}
        self.mn = {'21095': [row(N.MINE_COLS, id='m', lon=-83.0, lat=37.0, last5=10, loc_ok=1)]}
        self.tr = {}
        self.cty = {'21095': {}, '09110': {}}
        sq = lambda x0, y0, x1, y1: [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]
        areas = N.Areas([
            {'properties': {'PWSID': 'KY1'}, 'geometry': {'type': 'Polygon', 'coordinates': [sq(-83.1, 36.9, -82.9, 37.01)]}},
            {'properties': {'PWSID': 'KY2'}, 'geometry': {'type': 'MultiPolygon', 'coordinates': [[sq(-83.1, 37.9, -82.9, 38.05)]]}},
            {'properties': {'PWSID': 'OLD'}, 'geometry': {'type': 'Polygon', 'coordinates': [sq(-84, 36, -82, 39)]}},  # not an active system
        ])
        self.out, self.stats = N.ej(cen, c17, b01, self.fac, self.mn, self.tr, self.cty, areas, {'KY1': 3, 'KY2': 0})
        self.by = {r[0]: dict(zip(N.EJ_COLS, r)) for rows in self.out.values() for r in rows}

    def test_distance_weights(self):
        self.assertEqual(self.by['210950001001']['sites'], 2.0)   # high counts double, within 1 mile
        self.assertEqual(self.by['210950001002']['sites'], 1.0)   # 1-3 miles: half
        self.assertEqual(self.by['210950001003']['sites'], 0.0)
        self.assertEqual(self.by['210950001001']['n_high'], 1)

    def test_discharges(self):
        self.assertEqual(self.by['210950001001']['exceed'], 6.0)
        self.assertEqual(self.by['210950001002']['exceed'], 3.0)
        self.assertEqual(self.by['210950001001']['n_exceed'], 1)

    def test_drinking_water(self):
        a, b, c = (self.by[g] for g in ('210950001001', '210950001002', '210950001003'))
        self.assertEqual((a['water'], a['water_ids'], a['n_water']), (3, 'KY1', 1))
        self.assertIsNone(b['water'])                                # in no active system's area: no value, not zero
        self.assertIsNone(b['p_water'])
        self.assertEqual(c['water'], 0)                              # served, no violations: a real zero
        self.assertGreater(a['p_water'], c['p_water'])
        self.assertIsNone(self.by['091104001011']['p_water'])
        self.assertEqual(self.stats['water_matched'], 2)

    def test_polygon_holes(self):
        sq = lambda x0, y0, x1, y1: [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]
        a = N.Areas([{'properties': {'PWSID': 'X'}, 'geometry': {'type': 'Polygon', 'coordinates': [sq(0, 0, 1, 1), sq(0.4, 0.4, 0.6, 0.6)]}}])
        self.assertEqual(a.containing(0.2, 0.2), {'X'})
        self.assertEqual(a.containing(0.5, 0.5), set())
        self.assertEqual(a.containing(1.5, 0.5), set())

    def test_ranking_within_state(self):
        a, b, c = (self.by[g]['score'] for g in ('210950001001', '210950001002', '210950001003'))
        self.assertGreater(a, b)
        self.assertGreaterEqual(b, c)
        self.assertEqual(self.by['210950001001']['p_score'], 67)

    def test_missing_is_not_zero(self):
        self.assertIsNone(self.by['210950001001']['p_tri'])        # no TRI anywhere in KY
        self.assertIn('21', self.stats['not_available']['tri'])
        ct = self.by['091104001011']
        self.assertIsNone(ct['p_sites'])                           # nothing in CT: not available
        self.assertIsNotNone(ct['p_vuln'])
        self.assertEqual(ct['score'], ct['p_vuln'])                # only vulnerability available

    def test_no_residents_and_ct_match(self):
        self.assertNotIn('210950001004', self.by)
        self.assertIn('091104001011', self.by)                      # matched by tract + block group
        self.assertEqual(self.stats['block_groups'], 4)


if __name__ == '__main__':
    unittest.main()
