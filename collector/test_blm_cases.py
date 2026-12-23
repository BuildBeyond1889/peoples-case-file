"""Federal land cases (blm_cases.py) and how families.py puts them on company pages."""
import json, os, tempfile, unittest

import blm_cases as B
import families
import national as N
from test_coal_permits import AREAS, CTY


def rec(case, holder=None, role='Operator', title=None, disp='Authorized', at=(-83.5, 36.5, 1), typ='380910', state='KY', eff=0, end=None):
    return [case, case, state, typ, 'Surface Management Plan - Mining', disp, 0, title, 'GOLD, LODE', eff, end, holder, role, 12.4, list(at) if at else None]


def run(plans=(), coal=()):
    out, loose, st = B.build({'blm_plans': list(plans), 'blm_coal': list(coal)}, AREAS, CTY, today='2026-12-23')
    return {r[0]: dict(zip(B.COLS, r)) for v in [*out.values(), loose] for r in v}, out, loose, st


class Land(unittest.TestCase):
    def test_company_row(self):
        g, out, loose, st = run([rec('A1', 'Acme Gold Mining LLC', title='Big Pit', end=1893455940000), rec('A2', 'Acme Gold Mining LLC', at=None, state='NV', eff=9e14)])
        r = g['A1']
        self.assertEqual((r['name'], r['role'], r['title'], r['mineral'], r['state'], r['start'], r['end'], r['acres']),
                         ('Acme Gold Mining LLC', 'Operator', 'Big Pit', 'Gold, lode', 'KY', '1970-01-01', '2029-12-31', 12))   # an end date may lie ahead
        self.assertEqual((g['A2']['state'], g['A2']['lon'], g['A2']['start']), ('NV', None, None))       # not mapped: state only; a future start is unknown
        self.assertEqual((len(loose), st['no_county'], list(out)), (1, 1, ['21095']))

    def test_people_never_kept(self):
        g, out, loose, st = run([rec('P1', 'Jane Q Doe', title='Doe Mine'), rec('P2', 'Doe Family Trust', title='Doe Pit'), rec('P3', None, title='Jane Doe'),
                                 rec('P4', 'Jane Q Doe Mining', 'Transferor', 'Old Doe Notice'), rec('P5', 'Doe Agents LLC', 'Agent'),
                                 rec('P6', 'Acme Mining Co', title='Doe Family Claims')])
        self.assertNotIn('Doe', json.dumps([out, loose]))
        self.assertEqual([g[k]['withheld'] for k in ('P1', 'P2', 'P3', 'P4', 'P5')], [1, 1, 0, 0, 0])
        self.assertEqual((g['P6']['name'], g['P6']['title']), ('Acme Mining Co', None))

    def test_private(self):
        self.assertTrue(B.private('Smith Land Trust'))
        self.assertFalse(B.private('Family Mining LLC'))

    def test_titles_without_a_holder(self):
        g, *_ = run([rec('T1', None, title='Red Hill Mine'), rec('T2', None, title='BEOWULF #1')])
        self.assertEqual((g['T1']['title'], g['T2']['title']), ('Red Hill Mine', None))

    def test_not_listed(self):
        g, _, _, st = run(coal=[rec('C1', 'Acme Coal Co', 'Lessee', typ='342701'), rec('C2', None, disp='Closed'), rec('C3', 'Acme Coal Co', 'Lessee', disp='Closed'),
                                rec('C3', 'Acme Coal Co', 'Lessee')])
        self.assertEqual(list(g), ['C3'])
        self.assertEqual((st['split_estate_not_listed'], st['closed_without_company'], st['unreadable']), (1, 1, 1))

    def test_order_and_counts(self):
        _, out, _, _ = run([rec('A1', 'Acme Mining Co'), rec('A2', 'Acme Mining Co', disp='Pending')], [rec('C1', 'Acme Mining Co', 'Lessee')])
        self.assertEqual([r[0] for r in out['21095']], ['A2', 'A1', 'C1'])
        self.assertEqual(B.counts(out['21095']), {'land_cases': 3, 'land_pending': 1})

    def test_shorthand_spelled_out(self):
        r = rec('A1', 'Acme Mining Co')
        r[4], r[8] = 'NON-REG COMP COAL LEASE-LBA', 'URANIUM, (U308 CONTENT)'
        g, *_ = run(coal=[r])
        self.assertEqual((g['A1']['type'], g['A1']['mineral']), ('Coal lease by application', 'Uranium'))

    def test_suppression(self):
        _, out, _, _ = run([rec('A1', 'Acme Mining Co'), rec('A2', 'Acme Mining Co')])
        s = [{'id': 'P-1', 'status': 'confirmed', 'scope': 'record', 'fields': [], 'match': {'file': 'county.json', 'key': 'case', 'value': 'A1'}}]
        d = N.suppress({'fac': [], 'mines': [], 'tri': [], 'water': [], 'land': out['21095']}, s, {})
        self.assertEqual([r[0] for r in d['land']], ['A2'])

    def test_company_pages(self):
        d = tempfile.mkdtemp()
        row = lambda c, st, name, status='authorized': dict(dict.fromkeys(B.COLS), case=c, state=st, name=name, status=status, kind='plan', fips='21095')  # noqa: E731
        nodes = {'c-1': {'names': {'Acme Mining LLC'}, 'states': {'KY'}}, 'o-2': {'names': {'Big Mining Inc'}, 'states': {'KY'}},
                 'o-3': {'names': {'Big Mining Inc'}, 'states': {'KY', 'WV'}}, 'o-4': {'names': {'Acme Mining Inc'}, 'states': {'KY'}}}
        rows = [row('L1', 'KY', 'ACME MINING, LLC'), row('L2', 'WV', 'Acme Mining LLC'), row('L3', 'KY', 'Big Mining Inc'), row('L4', 'WV', 'Big Mining Inc'), row('L5', 'KY', None)]
        with open(os.path.join(d, 'land_no_county.json'), 'w') as f:
            json.dump([[r.get(c) for c in B.COLS] for r in [row('L6', 'KY', 'Acme Mining LLC', 'pending')]], f)
        got = families.land_link(nodes, rows, d, {'land': B.COLS}, {})
        self.assertEqual({k: [r['case'] for r in v] for k, v in got.items()}, {'c-1': ['L6', 'L1'], 'o-3': ['L4']})     # two Big Minings in KY: neither gets L3
        self.assertNotIn('lon', got['c-1'][0])
        self.assertEqual(families.land_link(nodes, rows, d, {}, {}), {})


if __name__ == '__main__':
    unittest.main()
