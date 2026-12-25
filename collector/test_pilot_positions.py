"""Pilot mines whose MSHA position is outside their county, and the state permit record with no number."""
import json, os, unittest
from unittest import mock

os.environ['TPC_TEST'] = '1'
import collect as C  # noqa: E402

SQ = lambda x0, y0, x1, y1: {'type': 'Polygon', 'coordinates': [[[x0, y0], [x0, y1], [x1, y1], [x1, y0], [x0, y0]]]}  # noqa: E731


def mine(mid, lon, lat):
    return {'geometry': {'coordinates': [lon, lat]}, 'properties': {'name': 'Pine Mine', 'operator': 'Acme Coal', 'history': [], 'ids': {'msha_mine': mid}}}


def site(frs, lon, lat):
    return {'geometry': {'coordinates': [lon, lat]}, 'properties': {'name': 'Acme prep plant', 'sic': '1221', 'ids': {'frs': frs}}}


class Positions(unittest.TestCase):
    def test_harlan_outline(self):
        ms = [mine('in', -83.32, 36.84), mine('edge', -83.2364, 37.0489), mine('tenn', -83.25, 36.25), mine('mich', -83.2194, 47.4689)]
        self.assertEqual(C.mark_off_county(ms), 2)
        off = [m['properties'].get('off_county_km') for m in ms]
        self.assertEqual(off[:2], [None, None])
        self.assertTrue(45 < off[2] < 52 and 1150 < off[3] < 1175)

    def test_distance(self):
        self.assertEqual(C.km_outside((0.5, 0.5), SQ(0, 0, 1, 1)), 0)
        self.assertAlmostEqual(C.km_outside((0.5, 1.1), SQ(0, 0, 1, 1)), 11.12, 1)

    def test_permits(self):
        box = lambda no, *b: {'geometry': SQ(*b), 'properties': {'PermitNo': no, 'Type_Flag': 'ACT'}}  # noqa: E731
        body = json.dumps({'features': [box(' ', -84, 36, -82, 38), box(None, -84, 36, -82, 38), box('8480001', -83.4, 36.8, -83.3, 36.9)]}).encode()
        a, b, off = mine('a', -83.35, 36.85), mine('b', -83.1, 36.85), mine('off', -83.36, 36.86)
        off['properties']['off_county_km'] = 40
        near, far = site('n', -83.36, 36.86), site('f', -83.0, 36.85)
        with mock.patch.object(C, 'fetch', return_value=('u', body)), mock.patch.object(C, 'archive'):
            stats, layer = C.ky_permits([a, b, off], [near, far], [0, 0, 0, 0])
        self.assertEqual((stats['permit_areas'], len(layer['features'])), (1, 1))
        self.assertEqual([[r['permit'] for r in m['properties'].get('ky_permits', [])] for m in (a, b, off, near, far)], [['8480001'], [], [], ['8480001'], []])
        C.link_mines_epa([a, b, off], [near, far])
        self.assertEqual([[e['frs'] for e in m['properties'].get('epa', [])] for m in (a, b, off)], [['n'], [], []])


if __name__ == '__main__':
    unittest.main()
