"""Joining family pages into one company (companies.py): the engine's legal-name rule plus corroboration, unique only."""
import unittest

import companies as C


def node(names, states, links=()):
    return {'names': set(names), 'states': set(states), 'links': set(links)}


class Join(unittest.TestCase):
    def test_rules(self):
        nodes = {
            'c-1': node(['Acme Coal Company'], ['KY'], ['o-1']),
            'o-1': node(['Acme Coal Co', 'Acme Coal Company'], ['WV'], ['c-1']),     # MSHA record ties them
            'p-acme-coal-co': node(['ACME COAL CO'], ['KY']),                       # same legal name + KY
            'c-2': node(['Beta Mining LLC'], ['PA']),
            'p-beta-mining-inc': node(['BETA MINING INC'], ['PA']),                  # LLC vs Inc: kept apart
            'c-3': node(['Gamma Sand Inc'], ['TX']),
            'p-gamma-sand-inc': node(['GAMMA SAND INC'], ['OH']),                    # nothing corroborates: maybe only
            'c-4': node(['Delta Stone Inc'], ['GA']),
            'c-5': node(['Delta Stone Inc'], ['GA']),                                # two controllers: two companies
            'p-delta-stone-inc': node(['DELTA STONE INC'], ['GA']),                  # two candidates: none joined
            'c-6': node(['Echo Rock'], ['UT']),
            'p-echo-rock-llc': node(['ECHO ROCK LLC'], ['UT']),                      # no legal form on one side: maybe
        }
        g, maybe = C.join(nodes)
        self.assertEqual(g['o-1']['lead'], 'c-1')
        self.assertEqual(sorted(g['c-1']['members']), ['c-1', 'o-1', 'p-acme-coal-co'])
        self.assertTrue(any('MSHA record ties them' in w for w in g['c-1']['why']['c-1']['o-1']))
        for k in ('c-2', 'p-beta-mining-inc', 'c-3', 'c-4', 'c-5', 'p-delta-stone-inc', 'c-6'):
            self.assertNotIn(k, g, k)
        self.assertNotIn('p-beta-mining-inc', [m['key'] for m in maybe.get('c-2', [])])
        self.assertIn('p-gamma-sand-inc', [m['key'] for m in maybe['c-3']])
        self.assertTrue(any('more than one' in w for m in maybe['p-delta-stone-inc'] for w in m['why']))
        self.assertIn('p-echo-rock-llc', [m['key'] for m in maybe['c-6']])


if __name__ == '__main__':
    unittest.main()
