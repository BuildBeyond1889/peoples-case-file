import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import national as N  # noqa: E402
import tiles as T  # noqa: E402

sq = lambda x0, y0, s: [[x0, y0], [x0 + s, y0], [x0 + s, y0 + s], [x0, y0 + s], [x0, y0]]  # noqa: E731


def feat(pid, modeled, geom):
    return {'type': 'Feature', 'properties': {'PWSID': pid, 'modeled': modeled}, 'geometry': geom}


FEATS = [feat('KY1', 0, {'type': 'Polygon', 'coordinates': [sq(-83, 37, 0.1)]}),
         feat('KY2', 1, {'type': 'MultiPolygon', 'coordinates': [[sq(-83, 37, 1)], [sq(-81, 37, 0.5)]]}),
         feat('KY3', None, {'type': 'Polygon', 'coordinates': [sq(-83, 37, 0.2)]}),
         feat('XX9', 0, {'type': 'Polygon', 'coordinates': [sq(-83, 37, 0.1)]})]


class WaterAreas(unittest.TestCase):
    def test_features(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, 'a.geojson')
            with open(p, 'w', encoding='utf-8') as fh:
                json.dump({'features': FEATS}, fh)
            out = {f['properties']['k']: f['properties'] for f in T.water_areas(p, {'KY1': [{'21095', '21013'}, 3], 'KY2': [{'21095'}, 0], 'KY3': [{'21095'}, 0]})}
        self.assertEqual(set(out), {'KY1', 'KY2', 'KY3'})                 # a system that isn't in the county files is not drawn
        self.assertEqual((out['KY1']['f'], out['KY1']['hb'], out['KY1']['m']), ('21013,21095', 3, 0))
        self.assertEqual(out['KY2']['m'], 1)
        self.assertNotIn('m', out['KY3'])                                 # source not stated is not called an estimate, or official
        self.assertLess(out['KY2']['o'], out['KY1']['o'])                 # bigger areas are drawn underneath

    def test_area_info(self):
        info = N.Areas(FEATS).info()
        self.assertEqual(info['KY1'], [-82.95, 37.05, 0.1, 0])
        self.assertEqual(info['KY2'], [-81.75, 37.5, 2.5, 1])             # the box covers every part
        self.assertIsNone(info['KY3'][3])
        self.assertEqual((N.MODELED.get('Modeled'), N.MODELED.get('System Sourced'), N.MODELED.get('?')), (1, 0, None))


if __name__ == '__main__':
    unittest.main()
