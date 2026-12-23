"""Pages for company names that only EPA's records have (epa_companies.py)."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import corporate, families, links
import epa_companies as E


def site(frs, owner, st='KY', roles='O', level=0, pen=0, fips='21095'):
    return {'frs': frs, 'name': 'SITE ' + frs, 'fips': fips, 'state': st, 'roles': roles, 'owner': owner, 'active': 1, 'level': level, 'qtrs_nc': 0, 'penalties_5y': pen}


def case(i, parties, states=('KY',), others=0):
    return {'case': i, 'year': 2020, 'parties': list(parties), 'others': others, 'federal': 100, 'states': set(states), 'fips': []}


class Pages(unittest.TestCase):
    def test_who_gets_a_page(self):
        s = [site(str(i), 'Acme Stores Inc') for i in range(3)] + [site('9', 'Two Site LLC'), site('8', 'Two Site LLC'),
             site('7', 'Flagged LLC', level=2), site('6', 'Plain Flag LLC', level=1), site('5', 'Fined LLC', pen=5)]
        got = E.gather({'sites': s, 'cases': [('Sued Co', case('c1', ['Sued Co']))]})
        self.assertEqual(sorted(got), ['e-acme-stores-inc', 'e-fined-llc', 'e-flagged-llc', 'e-sued-co'])

    def test_legal_form_kept_and_no_page_without_one(self):
        self.assertNotEqual(E.legal('Acme Inc', ()), E.legal('Acme LLC', ()))
        self.assertIsNone(E.legal('Acme', ()))

    def test_governments_and_county_abbreviations(self):
        c = {('KY', 'jefferson')}
        for n in ('City of Flint Inc', 'Harlan County Water District Inc', 'State University Corp'):
            self.assertIsNone(E.legal(n, ('KY',), c), n)
        self.assertIsNone(E.legal('Jefferson Co', ('KY',), c))
        self.assertEqual(E.legal('Jefferson Co', ('NV',), c), 'jefferson co')
        self.assertIsNone(E.legal('Jefferson Co. Sanitary Landfill', ('KY',), c))
        self.assertIsNotNone(E.legal('Jefferson Co LLC', ('KY',), c))

    def test_one_site_two_spellings_counts_once(self):
        s = [site('1', 'Acme, Inc.', roles='P'), site('1', 'ACME INC', roles='O'), site('2', 'ACME INC'), site('3', 'ACME INC')]
        p = E.gather({'sites': s, 'cases': []})['e-acme-inc']
        self.assertEqual((len(p['sites']), p['name'], p['names']), (3, 'ACME INC', ['Acme, Inc.']))
        self.assertEqual({x['frs']: x['roles'] for x in p['sites']}['1'], 'OP')

    def test_totals_by_state(self):
        c = case('c1', ['Acme Inc'], ('KY', 'OH'))
        p = E.gather({'sites': [site('1', 'Acme Inc', level=1), site('2', 'Acme Inc', 'OH')], 'cases': [('Acme Inc', c)]})['e-acme-inc']
        t = E.totals(p)
        self.assertEqual((t['sites'], t['cases'], t['flagged'], t['states']), (2, 1, 1, ['KY', 'OH']))
        self.assertEqual(t['by_state'], [['KY', 1, 1, 1], ['OH', 1, 0, 1]])

    def test_keys_are_stable_and_short(self):
        a, b = 'x' * 90 + ' inc', 'x' * 90 + ' llc'
        self.assertNotEqual(E.key_of(a), E.key_of(b))
        self.assertLessEqual(len(E.key_of(a)), 82)
        self.assertEqual(E.key_of('target corp'), 'e-target-corp')
        self.assertEqual(E.bundle('e-target-corp'), E.bundle('e-target-corp'))

    def test_same_site(self):
        a, b = site('1', 'A Inc'), site('1', 'B LLC', roles='P')
        p = E.together({'1': [('e-a-inc', 'O', a), ('e-b-llc', 'P', b)], '2': [('e-a-inc', 'O', a)], '3': [('e-%d' % i, 'O', a) for i in range(7)]})
        self.assertEqual(sorted(p), [('e-a-inc', 'e-b-llc'), ('e-b-llc', 'e-a-inc')])
        self.assertEqual((p['e-a-inc', 'e-b-llc']['m']['a'], p['e-a-inc', 'e-b-llc']['m']['b']), ('O', 'P'))

    def test_never_added_to_an_existing_page(self):
        """A mine operator in Kentucky keeps its Kentucky site; the same name in Ohio is left for a page of its own."""
        nodes = {'o-1': {'names': {'Acme Inc'}, 'states': {'KY'}}}
        rest = {'sites': [], 'cases': []}
        got = families.epa_link(nodes, [site('1', 'Acme Inc'), site('2', 'Acme Inc', 'OH')], [case('c', ['Acme Inc'], ('OH',))], {}, rest)
        self.assertEqual([s['frs'] for s in got['o-1']['sites']], ['1'])
        self.assertEqual(([s['frs'] for s in rest['sites']], len(rest['cases'])), (['2'], 1))

    def test_register_match_needs_a_name_nobody_else_has(self):
        ix = {'acme inc': [{'lei': 'A', 'states': {'KY'}}, {'lei': 'B', 'states': {'TX'}}], 'solo inc': [{'lei': 'C', 'states': {'KY'}}]}
        self.assertIsNotNone(corporate.unique_match({'acme inc'}, ix, {'KY'}))
        self.assertIsNone(corporate.unique_match({'acme inc'}, ix, {'KY'}, alone=True))
        self.assertIsNotNone(corporate.unique_match({'solo inc'}, ix, {'KY'}, alone=True))
        self.assertIsNone(corporate.unique_match({'solo inc'}, ix, {'OH'}, alone=True))

    def test_same_site_link_is_never_a_current_one(self):
        pg = {k: {'name': k, 'kind': 'epa', 'corporate': {}, 'operators': [], 'members': [], 'uei': [], 'sam': []} for k in ('e-a', 'e-b')}
        m = {'frs': '1', 'name': 'S', 'fips': '21095', 'a': 'O', 'b': 'P'}
        lk = links.build(pg, {}, {}, {}, None, {('e-a', 'e-b'): {'k': 2, 'm': m}, ('e-b', 'e-a'): {'k': 2, 'm': m}, ('e-a', 'e-gone'): {'k': 1, 'm': m}})
        self.assertEqual([(x['a'], x['b'], x['t'], x['lv'], x['k']) for x in lk['edges']], [('e-a', 'e-b', 'site', 2, 2)])

    def test_county_files_point_to_pages(self):
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, 'c'))
            p = os.path.join(t, 'c', '21095.json')
            json.dump({'state': 'KY', 'own': [['1', 'O', 'Acme Inc', 'X'], ['2', 'O', 'None LLC', 'X']], 'cases': []}, open(p, 'w'))
            self.assertEqual(E.mark(t, {'own': ['frs', 'roles', 'name', 'program'], 'cases': ['parties']}, lambda n, s: 'e-' + n[:4].lower(), {'e-acme'}), 1)
            self.assertEqual(json.load(open(p))['pages'], {'Acme Inc': 'e-acme'})


if __name__ == '__main__':
    unittest.main()
