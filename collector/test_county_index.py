import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import county_index as I

BASE = {'ej_people': 100, 'epa_readings_over_limits': 3, 'tri_lbs': 0, 'water_health_last5': 1, 'epa_cases': 2, 'mine_citations': 5,
        'osha_inspections': 0, 'well_total': 0}


class CountyIndex(unittest.TestCase):
    def make(self, t):
        rows = {'40037': ('OK', {**BASE, 'well_total': 9, 'well_orphan': 4}), '20001': ('KS', {**BASE, 'well_total': 7, 'well_orphan': 0, 'osha_inspections': 2, 'osha_serious': 6}),
                '01001': ('AL', BASE), '40001': ('OK', BASE)}
        os.makedirs(os.path.join(t, 'c'))
        for i, (s, c) in rows.items():
            with open(os.path.join(t, 'c', i + '.json'), 'w') as f:
                json.dump({'fips': i, 'state': s, 'counts': c}, f)
        with open(os.path.join(t, 'counties.json'), 'w') as f:
            json.dump({'rows': [[i] for i in rows]}, f)
        with open(os.path.join(t, 'meta.json'), 'w') as f:
            json.dump({'stats': {'well': {'by_state': {'OK': {'wells': 9, 'orphan': 4}, 'KS': {'wells': 7, 'orphan': 0}}}}}, f)

    def read(self, t):
        with open(os.path.join(t, 'cty.json')) as f:
            d = json.load(f)
        with open(os.path.join(t, 'meta.json')) as f:
            return {r[0]: dict(zip(d['cols'], r)) for r in d['rows']}, json.load(f)

    def test_no_data_is_not_zero(self):
        with tempfile.TemporaryDirectory() as t:
            self.make(t)
            I.build(t)
            r, meta = self.read(t)
            self.assertEqual([(r[i]['wells'], r[i]['orphans']) for i in ('40037', '40001', '20001', '01001')], [(9, 4), (0, 0), (7, None), (None, None)])
            self.assertEqual((r['20001']['osha_serious'], r['01001']['osha_serious']), (6, 0))      # inspected nowhere: a real zero
            self.assertNotIn('wage_back', r['40037'])                                               # source not read: not offered
            self.assertEqual(meta['county_index']['states'], {'wells': ['KS', 'OK'], 'orphans': ['OK']})
            self.assertEqual(I.problems(t, meta), [])

    def test_nursing_home_citations_are_added(self):
        v = I.values({'care_homes': 2, 'care_harm': 3, 'care_ij': 4}, 'OK', {})
        self.assertEqual((v['care_serious'], v['care_fined'], v['pop']), (7, 0, None))

    def test_check_finds_a_wrong_file(self):
        with tempfile.TemporaryDirectory() as t:
            self.make(t)
            self.assertEqual(I.problems(t, {}), [])                       # a build from before this file existed
            I.build(t)
            _, meta = self.read(t)
            p = os.path.join(t, 'cty.json')
            with open(p) as f:
                d = json.load(f)
            d['rows'][0][1] += 1
            with open(p, 'w') as f:
                json.dump(d, f)
            self.assertEqual(I.problems(t, meta), ['cty.json: 40037 differs from its county file'])
            os.remove(p)
            self.assertTrue(I.problems(t, meta)[0].startswith('cty.json unreadable'))


if __name__ == '__main__':
    unittest.main()
