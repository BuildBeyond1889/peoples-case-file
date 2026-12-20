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
        out, fam = K.link(nodes, self.sec, self.gl)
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


if __name__ == '__main__':
    unittest.main()
