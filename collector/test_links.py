"""The link index (links.py): every edge is a record's own statement; levels keep past and weak links apart."""
import unittest

import links


def h(c, o, mine, f, t, of=None, ot=None):
    return {'CONTROLLER_ID': c, 'OPERATOR_ID': o, 'MINE_ID': mine, 'MINE_NAME': 'Mine ' + mine, 'CONTROLLER_START_DT': f,
            'CONTROLLER_END_DT': t, 'OPERATOR_START_DT': of or f, 'OPERATOR_END_DT': ot if ot is not None else t}


def page(kind, name, **kw):
    return links.light(dict(kind=kind, name=name, **kw))


class Links(unittest.TestCase):
    def setUp(self):
        gl = {'lei': 'LA', 'name': 'Acme', 'registration': 'issued', 'why': ['w'], 'direct': {'lei': 'LP', 'name': 'Parent', 'status': 'issued'}}
        old = {'lei': 'LB', 'name': 'Beta', 'registration': 'lapsed', 'direct': {'lei': 'LP', 'name': 'Parent', 'status': 'issued'}}
        self.pages = {
            'c-1': page('controller', 'Acme', operators=[{'id': 'A', 'name': 'Op A', 'mines': 3}, {'id': 'A', 'name': 'Op A.', 'mines': 2},
                                                         {'id': 'Z', 'name': 'No page', 'mines': 1}], corporate={'lei': gl}),
            'c-2': page('controller', 'Beta', corporate={'lei': old, 'sec_reports': [{'cik': 9, 'name': 'Filer', 'mines': 1, 'of': 30, 'most': False}]}),
            'c-3': page('controller', 'Gamma'), 'o-A': page('operator', 'Op A'), 'o-B': page('operator', 'Op B'),
            'p-acme': page('parent', 'ACME')}
        rows = [h('1', 'A', 'm1', '01/01/1990', ''), h('2', 'A', 'm2', '01/01/1980', '01/01/1989'),
                h('2', 'B', 'm3', '01/01/1970', '01/01/1975', '01/01/1980', ''),          # B came after Beta left: no link
                h('3', 'B', 'm4', '01/01/1980', '06/01/2001'), h('1', 'Q', 'm4', '06/01/2001', ''),
                h('2', 'Q', 'm6', '01/01/2003', '01/01/2016'), h('3', 'Q', 'm6', '01/01/2008', ''),       # overlap: not a handover
                h('77', 'B', 'm5', '01/01/1980', '')]                                     # a controller with no page
        self.hist = {k: [r for r in rows if r['CONTROLLER_ID'] == k] for k in ('1', '2', '3', '77')}
        self.out = links.build(self.pages, {'c-1': 'c-1', 'p-acme': 'c-1'}, self.hist, {})
        self.e = {(x['a'], x['b'], x['t']): x for x in self.out['edges']}

    def test_edges(self):
        e = self.e
        self.assertEqual((e['c-1', 'o-A', 'run']['k'], e['c-1', 'o-A', 'run']['lv']), (5, 1))         # spellings of one ID added up
        self.assertEqual(e['c-1', 'lei-LP', 'par']['lv'], 1)
        self.assertEqual((e['c-2', 'lei-LP', 'par']['lv'], e['c-2', 'lei-LP', 'par']['old']), (2, 1))  # lapsed: not a current link
        self.assertEqual(e['c-2', 'cik-9', 'ex95']['lv'], 3)
        self.assertEqual(e['c-2', 'o-A', 'ran']['m'], {'id': 'm2', 'name': 'Mine m2', 'f1': '1980-01-01', 't1': '1989-01-01'})
        self.assertNotIn(('c-1', 'o-A', 'ran'), e)
        self.assertNotIn(('c-2', 'o-B', 'ran'), e)
        x = e['c-3', 'c-1', 'hand']
        self.assertEqual((x['lv'], x['m']['t1'], x['m']['f2']), (3, '2001-06-01', '2001-06-01'))
        self.assertNotIn(('c-2', 'c-3', 'hand'), e)
        ids = {n['id'] for n in self.out['nodes']}
        self.assertFalse(ids & {'o-Z', 'o-Q', 'c-77', 'p-acme'})                                        # no page, or joined into another

    def test_suppressed_mine_is_not_an_example(self):
        def scrub(ms):
            ms[:] = [m for m in ms if m['id'] != 'm4']
        out = links.build(self.pages, {}, self.hist, {}, scrub)
        self.assertNotIn('hand', {x['t'] for x in out['edges']})
        self.assertNotIn('m4', str(out))


if __name__ == '__main__':
    unittest.main()
