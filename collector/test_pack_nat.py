import gzip, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pack_nat


class Pack(unittest.TestCase):
    def test_same_bytes_and_flag(self):
        with tempfile.TemporaryDirectory() as t:
            body = {'c/21095.json': '{"name":"Harlan"}', 'fam/c-1.json': '{"name":"Acme \u2013 Coal"}', 'search.json': '{"rows":[]}',
                    'counties.json': '{"rows":[]}', 'meta.json': '{"built":"2026-12-21"}'}
            for k, v in body.items():
                os.makedirs(os.path.dirname(os.path.join(t, k)), exist_ok=True)
                with open(os.path.join(t, k), 'wb') as f:
                    f.write(v.encode())
            self.assertEqual(pack_nat.pack(t)[0], 3)
            for k in ('c/21095.json', 'fam/c-1.json', 'search.json'):
                self.assertFalse(os.path.exists(os.path.join(t, k)))
                with gzip.open(os.path.join(t, k + '.gz')) as f:
                    self.assertEqual(f.read(), body[k].encode())
            self.assertTrue(os.path.exists(os.path.join(t, 'counties.json')))
            with open(os.path.join(t, 'meta.json')) as f:
                self.assertEqual(json.load(f), {'built': '2026-12-21', 'gz': True})
            self.assertEqual(pack_nat.pack(t)[0], 0)      # running it twice is harmless


if __name__ == '__main__':
    unittest.main()
