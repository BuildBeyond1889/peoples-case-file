"""LEI and SEC links (corporate.py): same legal name + corroboration, unique only; mine exhibits join only with
most of a page's active mines and a shared first name word; parents are relationships, not sameness."""
import csv, io, json, os, tempfile, unittest, zipfile

import corporate as K


def zcsv(path, rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('x.csv', buf.getvalue())


def ent(lei, name, region, other=None, status='ACTIVE'):
    r = {'LEI': lei, 'Entity.LegalName': name, 'Entity.LegalJurisdiction': 'US-DE', 'Entity.LegalAddress.Region': region,
         'Entity.LegalAddress.Country': 'US', 'Entity.HeadquartersAddress.Region': region, 'Entity.HeadquartersAddress.Country': 'US',
         'Entity.EntityStatus': status, 'Registration.RegistrationStatus': 'ISSUED', 'Registration.LastUpdateDate': '2026-05-01T00:00:00Z'}
    for i in range(1, 6):
        r[f'Entity.OtherEntityNames.OtherEntityName.{i}'] = other if (other and i == 1) else ''
        r[f'Entity.OtherEntityNames.OtherEntityName.{i}.type'] = 'PREVIOUS_LEGAL_NAME' if (other and i == 1) else ''
    return r


class Corporate(unittest.TestCase):
    def setUp(self):
        d = self.d = tempfile.mkdtemp()
        zcsv(os.path.join(d, 'lei2.zip'), [ent('L1', 'Rock Co Inc', 'US-KY'), ent('L2', 'Rock Holdings Inc', 'US-OH'),
                                           ent('L3', 'Twin Sand LLC', 'US-TX'), ent('L4', 'Twin Sand LLC', 'US-TX'),
                                           ent('L5', 'Newname Lime Corp', 'US-PA', other='Oldname Lime Corp'),
                                           ent('L6', 'Far Stone Inc', 'US-WA')])
        zcsv(os.path.join(d, 'rr.zip'), [{'Relationship.StartNode.NodeID': 'L1', 'Relationship.EndNode.NodeID': 'L2',
                                          'Relationship.RelationshipType': t, 'Relationship.RelationshipStatus': 'ACTIVE',
                                          'Relationship.Period.1.startDate': '2020-01-01', 'Registration.LastUpdateDate': '2026-01-01',
                                          'Registration.RegistrationStatus': 'PUBLISHED'}
                                         for t in ('IS_DIRECTLY_CONSOLIDATED_BY', 'IS_ULTIMATELY_CONSOLIDATED_BY')])
        zcsv(os.path.join(d, 'repex.zip'), [{'LEI': 'L5', 'Exception.Category': 'DIRECT_ACCOUNTING_CONSOLIDATION_PARENT',
                                             'Exception.Reason.1': 'NATURAL_PERSONS'}])
        s = os.path.join(d, 'sec')
        for x in ('c', 's'):
            os.makedirs(os.path.join(s, x))
        for c in ({'cik': 1, 'name': 'BIG COAL CORP', 'inc': 'DE', 'hq': 'ST LOUIS, MO', 'subs_src': {'url': 'u21'}},
                  {'cik': 2, 'name': 'HELPER SERVICES INC', 'inc': 'DE', 'hq': 'NEW YORK, NY'}):
            json.dump(c, open(os.path.join(s, 'c', f"{c['cik']}.json"), 'w'))
        json.dump({'m1': [{'cik': 1, 'url': 'u95'}], 'm2': [{'cik': 1, 'url': 'u95'}], 'm3': [{'cik': 2, 'url': 'h95'}],
                   'm9': [{'cik': 1, 'url': 'u95'}]}, open(os.path.join(s, 'mines.json'), 'w'))
        json.dump({'x': [['Elk Hollow Coal, LLC', 1, 'BIG COAL CORP']]}, open(os.path.join(s, 's', 'e.json'), 'w'))
        self.sec = K.load_sec(s)
        self.gl = {k: os.path.join(d, k + '.zip') for k in ('lei2', 'rr', 'repex')}

    def test_link(self):
        nodes = {
            'c-1': {'names': {'Rock Co Inc'}, 'states': {'KY'}, 'mines': set(), 'active': set()},
            'c-2': {'names': {'Twin Sand LLC'}, 'states': {'TX'}, 'mines': set(), 'active': set()},          # two LEIs: none
            'c-3': {'names': {'Oldname Lime Corp'}, 'states': {'PA'}, 'mines': set(), 'active': set()},      # previous name
            'c-4': {'names': {'Far Stone Inc'}, 'states': {'OR'}, 'mines': set(), 'active': set()},          # no shared state
            'c-5': {'names': {'Big Coal Mining LLC'}, 'states': {'WV'}, 'mines': {'m1', 'm2'}, 'active': {'m1', 'm2'}},
            'c-6': {'names': {'Mountain Ore Inc'}, 'states': {'WV'}, 'mines': {'m3'}, 'active': {'m3'}},     # contractor: shown only
            'o-7': {'names': {'Elk Hollow Coal LLC'}, 'states': {'MO'}, 'mines': set(), 'active': set()},    # Exhibit 21
            'c-8': {'names': {'Big Coal Holdings Inc'}, 'states': {'WV'}, 'mines': {'m9', 'a', 'b', 'c'}, 'active': {'m9', 'a', 'b', 'c'}},
        }
        out, fam = K.link(dict(nodes, zz={'names': {'Nobody Has This Inc'}, 'states': {'KY'}, 'alone': True}), self.sec, self.gl)
        self.assertNotIn('zz', out)                          # no match leaves no empty entry
        self.assertEqual(out['c-1']['lei']['lei'], 'L1')
        self.assertEqual(out['c-1']['lei']['direct']['lei'], 'L2')
        self.assertEqual(out['c-1']['lei']['direct']['since'], '2020-01-01')
        self.assertNotIn('lei', out.get('c-2', {}))
        self.assertEqual(out['c-3']['lei']['lei'], 'L5')
        self.assertTrue(any('previous legal name' in w for w in out['c-3']['lei']['why']))
        self.assertEqual(out['c-3']['lei']['direct_not_reported'], 'natural persons')
        self.assertNotIn('lei', out.get('c-4', {}))
        self.assertTrue(out['c-5']['sec_reports'][0]['most'])
        self.assertFalse(out['c-6']['sec_reports'][0]['most'])                 # HELPER: names don't share a first word
        self.assertFalse(out['c-8']['sec_reports'][0]['most'])                 # 1 of 4 active mines
        self.assertEqual(out['o-7']['sec_parent_lists'][0]['cik'], 1)
        f = fam['s1']
        self.assertEqual(sorted(f['members']), ['c-5', 'o-7'])
        self.assertNotIn('c-6', f['members'])

    def test_country_codes_are_not_states(self):
        self.assertEqual([K.gleif_state(x) for x in ('US-IN', 'IN', 'CA', 'KY', 'DE', 'CA-ON', 'PR', 'US', '', None)],
                         ['IN', None, None, None, None, None, 'PR', None, None, None])
        p = os.path.join(self.d, 'x.zip')
        india = dict(ent('I1', 'Star Lite Corp', 'IN-PB'), **{'Entity.LegalJurisdiction': 'IN', 'Entity.LegalAddress.Country': 'IN', 'Entity.HeadquartersAddress.Country': 'IN'})
        person = dict(ent('I2', 'Some Person', 'US-IN', other='Colors Inc'), **{'Entity.EntityCategory': 'SOLE_PROPRIETOR'})
        zcsv(p, [dict(ent('L9', 'Real Sand Inc', 'US-IN'), **{'Entity.EntityCategory': 'GENERAL'}), india, person])
        us = K.gleif_us(p)
        self.assertEqual(us['star lite corp'][0]['states'], set())
        self.assertNotIn('colors inc', us)
        self.assertIsNone(K.unique_match({'star lite corp'}, us, {'IN'}))
        self.assertIsNotNone(K.unique_match({'real sand inc'}, us, {'IN'}))

    def test_old_name_another_company_uses_now(self):
        p = os.path.join(self.d, 'lei3.zip')
        zcsv(p, [ent('H1', 'Paving Partners Holdings Inc', 'US-AL', other='Paving Partners Inc'), ent('H2', 'Lime New Corp', 'US-AL', other='Lime Old Corp')])
        c = lambda k, n, former=(): {'cik': k, 'name': n, 'tickers': [], 'exchanges': [], 'inc': 'DE', 'hq': 'X, AL', 'edgar': None, 'states': {'AL'}, 'former': list(former), 'subs_src': None}
        co = {1: c(1, 'PAVING PARTNERS INC'), 2: c(2, 'BOILER TECH INC', ['BOILER CO']), 3: c(3, 'BOILER ENTERPRISES INC'),
              4: c(4, 'UTILITY SOUTH CO'), 5: c(5, 'PEACH POWER CO'), 6: c(6, 'LABS INC /DE')}
        subs = {'boiler co': [('Boiler Co', 3)], 'utility south co': [('Utility South Co', 4), ('Utility South Co', 5)],
                'peach power co': [('Peach Power Co', 4), ('Peach Power Co', 5)], 'labs inc': [('Labs Inc', 6)]}
        n = lambda x: {'names': {x}, 'states': {'AL'}, 'mines': set(), 'active': set()}
        out, _ = K.link({'a': n('Paving Partners Inc'), 'b': n('Lime Old Corp'), 'c': n('Boiler Co'), 'd': n('Utility South Co'),
                         'e': n('Peach Power Co'), 'f': n('Labs Inc')}, sec=(co, {}, subs), gleif=dict(self.gl, lei2=p))
        self.assertNotIn('lei', out['a'])                             # the holding company's old name, its parent's name today
        self.assertEqual(out['a']['sec']['cik'], 1)
        self.assertEqual(out['b']['lei']['lei'], 'H2')                # nobody else uses it: still a match
        self.assertNotIn('sec', out['c'])                             # a different filer has a company by this name now
        self.assertEqual([x['cik'] for x in out['c']['sec_parent_lists']], [3])
        for k in 'def':                                               # one report for two filers; a filer on its own list
            self.assertNotIn('sec_parent_lists', out.get(k, {}))

    def test_name_now_beats_an_old_name(self):
        e = {'lei': 'L', 'name': 'New Rock Inc', 'states': {'IA'}}
        ix = {x: [e] for x in ('a rock inc', 'new rock inc', 'z rock inc')}
        self.assertEqual(K.unique_match({'z rock inc', 'new rock inc', 'a rock inc'}, ix, {'IA'})[1], 'new rock inc')
        self.assertEqual(K.unique_match({'z rock inc', 'a rock inc'}, ix, {'IA'})[1], 'a rock inc')


if __name__ == '__main__':
    unittest.main()
