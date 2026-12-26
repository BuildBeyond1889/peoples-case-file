import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_companies as EC, families, osha as O, osha_companies as OC
from sections import LATER


def row(nr, name, st='KY', **k):
    return dict(dict.fromkeys(O.ALL_COLS, 0), insp=nr, name=name, state=st, date='2024-01-01', type='H', **k)


class OshaCompanies(unittest.TestCase):
    def test_only_what_is_left(self):
        nodes = {'c-1': {'names': {'Acme Coal Co'}, 'states': {'KY'}}, 'o-2': {'names': {'Twin Inc'}, 'states': {'KY'}}, 'o-3': {'names': {'Twin Inc'}, 'states': {'KY'}}}
        eco = {'e-beta-inc': {'name': 'Beta Inc', 'states': {'OH'}, 'legal': 'beta inc'}}
        rest, left = {'sites': [], 'cases': []}, {'rows': [], 'at': {}}
        families.epa_link(nodes, [], [], {}, rest)
        got = families.osha_link([row(1, 'Acme Coal Co'), row(2, 'ACME COAL CO', 'WV'), row(3, 'Twin Inc'), row(4, 'Beta Inc', 'OH'), row(5, 'Beta Inc', 'KY'), row(6, 'Solo LLC'), row(7, 'SOLO, LLC #12', 'OH'),
                                  row(8, 'Solo Inc'), row(9, 'City of Harlan')], rest['who'], eco, set(), left)
        self.assertEqual({k: [r['insp'] for r in v] for k, v in got.items()}, {'c-1': [1], 'e-beta-inc': [4]})
        only = OC.gather(left['rows'])
        self.assertEqual({k: sorted(r['insp'] for r in p['osha']) for k, p in only.items()},
                         {'w-acme-coal-co': [2], 'w-twin-inc': [3], 'w-beta-inc': [5], 'w-solo-llc': [6, 7], 'w-solo-inc': [8]})      # LLC and Inc stay apart; a government gets none
        self.assertEqual(only['w-solo-llc']['states'], {'KY', 'OH'})
        self.assertEqual((left['at']['Acme Coal Co', 'KY'], left['at']['SOLO, LLC #12', 'OH'], left['at']['City of Harlan', 'KY']), (['c-1'], only['w-solo-llc']['legal'], None))

    def test_one_address_each(self):
        a, b = OC.gather([('a+b inc', 'Acme Inc', row(1, 'x')), ('a-b inc', 'Acme Inc', row(2, 'x'))]), EC.key_of('a+b inc')
        p = OC.gather([('acme co inc', x, row(i, x)) for i, x in enumerate(['Acme Co Inc', 'Acme Co Inc', 'ACME CO., INC.', 'Acme Company Inc'])])['w-acme-co-inc']
        self.assertEqual((p['name'], p['names']), ('Acme Co Inc', ['Acme Company Inc']))
        self.assertEqual((a, b), ({}, 'e-a-b-inc'))                       # a name that isn't the key's own is never shown

    def test_words(self):
        self.assertEqual(OC.words("J. F. O'Shea & Co"), ['jf', 'oshea', 'co'])
        self.assertEqual(OC.words('D & E Construction Inc'), ['de', 'construction', 'inc'])
        self.assertEqual(OC.words('3M Company'), ['3m', 'company'])
        self.assertEqual(OC.starts('Dollar General LLC'), {'dol', 'gen'})
        self.assertEqual(OC.starts('Co Inc'), {'co', 'inc'})

    def test_has(self):
        self.assertEqual(OC.has({'kind': 'controller', 'coal': {'rows': []}, 'land': {'rows': []}, 'osha': {}, 'money': {'lda': {'x': 1}}}), 'BKM')
        self.assertEqual(OC.has({'kind': 'parent', 'facilities': [1], 'epa_sites': {'total': 1}, 'pipe': {'total': 2}}), 'ELT')

    def test_files(self):
        page = lambda nm, st: {'name': nm, 'osha': {'total': 3, 'cited': 1}, 'totals': {'states': st}}
        rd = lambda *p: json.load(open(os.path.join(*p), encoding='utf-8'))
        with tempfile.TemporaryDirectory() as t:
            OC.save(t, {'w-dollar-barn-llc': page('Dollar Barn LLC', ['KY', 'OH']), 'w-red-barn-inc': page('Red Barn Inc', ['KY']),
                        'w-general-window-inc': {'name': 'General Window Inc', 'wage': {'total': 2, 'back': 900}, 'totals': {'states': ['TN']}}}, {'osha': ['insp']})
            self.assertEqual(rd(t, 'ws', f"{EC.bundle('win')}.json")['win'], [['general-window-inc', 'General Window Inc', 0, 0, 'TN', 2, 900, 0, 0, 0, 0, 0, 'W', *[0] * len(LATER)]])
            self.assertEqual(rd(t, 'ws', 'index.json'), {'bar': 2, 'dol': 1, 'red': 1, 'gen': 1, 'win': 1})
            self.assertEqual(rd(t, 'ws', f"{EC.bundle('dol')}.json")['dol'], [['dollar-barn-llc', 'Dollar Barn LLC', 3, 1, 'KY OH', 0, 0, 0, 0, 0, 0, 0, 'O', *[0] * len(LATER)]])
            self.assertEqual(rd(t, 'wp', f"{EC.bundle('w-red-barn-inc')}.json")['pages']['w-red-barn-inc']['name'], 'Red Barn Inc')
            os.makedirs(os.path.join(t, 'os'))
            json.dump({'rows': [['21095', 'Harlan County', 'KY']]}, open(os.path.join(t, 'counties.json'), 'w'))
            json.dump({'fips': '21095', 'osha': [[1, 'Red Barn Inc'], [2, None], [3, 'Nobody Inc']]}, open(os.path.join(t, 'os', '21095.json'), 'w'))
            self.assertEqual(OC.mark(t, 'os', 'osha', ['insp', 'name'], lambda nm, st: 'w-red-barn-inc' if nm[0] == 'R' and st == 'KY' else 'w-gone', {'w-red-barn-inc'}), 1)
            self.assertEqual(rd(t, 'os', '21095.json')['pages'], {'Red Barn Inc': 'w-red-barn-inc'})
            OC.save(t, {}, {})
            self.assertFalse(os.path.exists(os.path.join(t, 'wp')))


if __name__ == '__main__':
    unittest.main()
