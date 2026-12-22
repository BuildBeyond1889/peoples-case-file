"""State registers (registry.py): same legal name with its legal form + something running in that state, one candidate only,
and never against GLEIF, SEC or a joined page."""
import gzip
import os
import tempfile
import unittest

import registry as R

HEAD = 'entityid,entityname,entitytype,entitystatus,entityformdate,jurisdictonofformation\n'
ROWS = ['1,Alpha Coal LLC,FLLC,Good Standing,2001-02-03T00:00:00.000,DE', '2,Alpha Coal Inc.,FPC,Good Standing,1999-01-01T00:00:00.000,NV',
        '3,"Beta Mining, Inc.",DPC,Good Standing,1980-01-01T00:00:00.000,CO', '4,BETA MINING INC,FPC,Good Standing,2010-01-01T00:00:00.000,Delaware',
        '5,Gamma Stone Company,FPC,Exists,bad,United States', '6,Delta Sand LLC,FLLC,Good Standing,2020-01-01T00:00:00.000,DELAWARE',
        '7,Epsilon,FPC,Good Standing,2020-01-01T00:00:00.000,DE']


def page(name, live=('CO',)):
    return {'names': {name}, 'live_states': set(live)}


class Registry(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        p = os.path.join(self.d.name, 'x.csv.gz')
        with gzip.open(p, 'wt', encoding='utf-8') as f:
            f.write(HEAD + '\n'.join(ROWS) + '\n')
        self.idx = {'CO': R.load('CO', p, {R.EN.legal_key(r.split(',FPC')[0].split(',DPC')[0].split(',FLLC')[0].split(',', 1)[1].strip('"')) for r in ROWS})}

    def tearDown(self):
        self.d.cleanup()

    def link(self, nodes, corp=None, groups=None):
        return R.link(nodes, self.idx, corp, groups)

    def test_match_keeps_the_legal_form(self):
        out, _ = self.link({'c-1': page('ALPHA COAL, L.L.C.'), 'c-2': page('Alpha Coal Incorporated'), 'c-3': page('Alpha Coal Corp')})
        self.assertEqual((out['c-1'][0]['home'], out['c-2'][0]['home']), ('US-DE', 'US-NV'))
        self.assertNotIn('c-3', out)

    def test_needs_something_running_in_that_state(self):
        self.assertEqual(self.link({'c-1': page('Alpha Coal LLC', ('KY',)), 'c-2': page('Alpha Coal LLC', ())})[0], {})

    def test_two_registrations_with_the_name_match_neither(self):
        out, st = self.link({'c-1': page('Beta Mining Inc')})
        self.assertEqual((out, st['more_than_one']), ({}, 1))

    def test_unreadable_home_state_and_bare_names_are_left_out(self):
        self.assertEqual(self.link({'c-1': page('Gamma Stone Co'), 'c-2': page('Epsilon')})[0], {})

    def test_disagreement_with_lei_or_sec_drops_it(self):
        n = {'c-1': page('Alpha Coal LLC')}
        self.assertEqual(self.link(n, {'c-1': {'lei': {'jur': 'US-WV'}}})[0], {})
        self.assertEqual(self.link(n, {'c-1': {'sec': {'inc': 'NV'}}})[0], {})
        out, st = self.link(n, {'c-1': {'lei': {'jur': 'US-DE'}}})
        self.assertEqual((len(out), st['confirmed_by_lei_or_sec'], st['home_state_new']), (1, 1, 0))
        self.assertIn('c-1', self.link(n, {'c-1': {'lei': {'jur': 'US'}}})[0])

    def test_joined_pages_must_agree(self):
        n = {'c-1': page('Alpha Coal LLC'), 'o-2': page('Alpha Coal LLC', ())}
        g = {k: {'members': ['c-1', 'o-2']} for k in n}
        self.assertEqual(self.link(n, {'o-2': {'lei': {'jur': 'US-WV'}}}, g)[0], {})

    def test_place(self):
        self.assertEqual([R.place(x) for x in ('DE', 'Delaware', 'Ireland', 'FC', 'ON', 'United States', '', None)],
                         ['US-DE', 'US-DE', 'IE', None, None, None, None, None])

    def test_connecticut_home_needs_its_columns_to_agree(self):
        def h(cit, place='', state='', country=''):
            return R.ct_home({'citizenship': cit, 'formation_place': place, 'state_or_territory_formation': state, 'country_formation': country})
        self.assertEqual([h('Domestic'), h('Domestic', 'CT', 'Connecticut', 'United States'), h('Foreign', 'DELAWARE', 'DE', 'USA'),
                          h('Foreign', '', 'NY'), h('Foreign', '', '', 'Canada')], ['US-CT', 'US-CT', 'US-DE', 'US-NY', 'CA'])
        self.assertEqual([h('Domestic', 'NY', 'Connecticut'), h('Foreign', 'DE', 'NY'), h('Foreign', 'CT'), h('Foreign'), h('', 'DE', 'DE'),
                          h('Foreign', '', 'DE', 'Canada'), h('Foreign', '', '', 'Georgia')], [None] * 7)

    def test_connecticut_file_loads(self):
        p = os.path.join(self.d.name, 'ct.csv.gz')
        with gzip.open(p, 'wt', encoding='utf-8') as f:
            f.write(','.join(R.columns('CT')) + '\n0115328,ALPHA COAL LLC,LLC,Active,1981-03-09T00:00:00.000,DE,Foreign,DE,United States\n')
        idx = {'CT': R.load('CT', p, {'alpha coal llc'})}
        out, _ = R.link({'c-1': page('Alpha Coal LLC', ('CT',)), 'c-2': page('Alpha Coal LLC')}, idx)
        self.assertEqual(list(out), ['c-1'])
        self.assertEqual((out['c-1'][0]['home'], out['c-1'][0]['since'], out['c-1'][0]['number']), ('US-DE', '1981-03-09', '0115328'))

    def test_only_public_facts_are_requested(self):
        for st in R.REG:
            for c in R.columns(st):
                self.assertNotRegex(c, r'agent|address|first|last|associated|representative|city|zip|mail|phone|owned|gender|race')
        self.assertNotIn('address', self.idx['CO']['alpha coal llc'][0]['url'])


if __name__ == '__main__':
    unittest.main()
