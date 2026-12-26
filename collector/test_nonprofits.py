import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nonprofits as K  # noqa: E402


def org(ein, name, sub='03', fnd='15', zip_='40831-1234'):
    return {'EIN': ein, 'NAME': name, 'CITY': 'HARLAN', 'STATE': 'KY', 'ZIP': zip_, 'SUBSECTION': sub, 'FOUNDATION': fnd, 'NTEE_CD': 'E22', 'ICO': '% JANE DOE', 'STREET': '1 MAIN ST'}


def tax(ein, rev, pd='202412', **k):
    return dict({'EIN': ein.lstrip('0'), 'tax_pd': pd, 'totrevenue': str(rev), 'totfuncexpns': '5', 'totassetsend': '7', 'totcntrbgfts': '', 'compnsatncurrofcr': '9', 'noindiv100kcnt': '2', 'noemplyeesw3cnt': '3', 'feesforsrvclobby': '0',
                 'lbbyingactvtscd': 'Y', 'politicalactvtscd': 'N', 'engageexcessbnftcd': ''}, **k)


class Nonprofits(unittest.TestCase):
    def setUp(self):
        bmf = [org('010000001', 'HARLAN HOSPITAL INC'), org('010000002', 'ROE FAMILY CHARITIES'), org('010000003', 'BIG FOUNDATION INC', fnd='04'), org('010000004', 'COAL MUSEUM ASSOCIATION'), org('010000005', 'TINY CLUB INC')]
        f = [tax('010000001', 6e6), tax('010000001', 1e6, '202312'), tax('010000002', 9e6), tax('010000003', 9e6), tax('010000004', 2e6), tax('010000005', 5)]
        self.listed, out, self.counts, self.st = K.build(bmf, f, [('KY', '99998', '2025-01-02', 'Harlan'), ('KY', '40831', '2010-01-02', 'HARLAN')], {'40831': '21095'}, {'21095': {'state': 'KY'}}, '2023-12-26', {('KY', 'harlan'): '21095'})
        self.out = [dict(zip(K.ALL_COLS, r)) for r in out]

    def test_posted(self):                             # the IRS file's own layout: 12 columns, two blank or title lines first
        import os, tempfile, zipfile
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'x.zip')
            with zipfile.ZipFile(p, 'w') as z:
                z.writestr('x.txt', 'title\n\n1|ACME CLUB||1 MAIN ST|HARLAN|KY|40831-1234|US|03|15-NOV-2023|12-MAR-2024|\n2|BACK AGAIN||2 MAIN ST|HARLAN|KY|40831|US|03|15-NOV-2023|12-MAR-2024|01-JUN-2024\n')
            self.assertEqual(list(K.posted(p)), [('KY', '40831-1234', '2024-03-12', 'HARLAN')])

    def test_counts(self):
        self.assertEqual(self.counts['21095'], {'nonprofit_total': 5, 'nonprofit_big': 3, 'nonprofit_revenue': 17000000, 'nonprofit_revoked': 1, 'nonprofit_foundations': 1, 'nonprofit_private': 1})

    def test_rows(self):                                # newest return, biggest first; only $5 million and up go to company pages
        r = [dict(zip(K.COLS, x)) for x in self.listed['21095']]
        self.assertEqual([(x['name'], x['revenue'], x['date'], x['flags']) for x in r], [('HARLAN HOSPITAL INC', 6000000, '2024-12', 'L'), ('COAL MUSEUM ASSOCIATION', 2000000, '2024-12', 'L')])
        self.assertEqual([x['name'] for x in self.out], ['HARLAN HOSPITAL INC'])

    def test_private(self):
        self.assertFalse([x for x in ('ROE', 'DOE', 'MAIN ST', 'BIG FOUNDATION', '010000002') if x in repr(self.listed) + repr(self.out)])


if __name__ == '__main__':
    unittest.main()
