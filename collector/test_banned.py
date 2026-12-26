import csv, gzip, json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import banned as B  # noqa: E402


def oig(bus='ACME CARE, INC', last='', rein='00000000', code='1128b7'):
    return {'LASTNAME': last, 'BUSNAME': bus, 'GENERAL': 'PHYSICIAN PRACTICE (', 'CITY': 'HARLAN', 'STATE': 'KY', 'ZIP': '40831', 'EXCLTYPE': code, 'EXCLDATE': '20200319', 'REINDATE': rein}


class Banned(unittest.TestCase):
    def test_build(self):
        sam = [dict(zip(B.PACK, ['Bad Builders LLC', 'HARLAN', 'KY', '40831', 'DEPT OF THE ARMY', 'Ineligible (Proceedings Completed)', '2024-01-02', '2999-01-02', 'S1'])),
               dict(zip(B.PACK, ['Over Builders LLC', 'HARLAN', 'KY', '40831', 'EPA', '', '2020-03-19', '2021-03-19', 'S2']))]
        listed, out, counts, st = B.build([oig(), oig(last='DOE', bus='DOE CARE INC'), oig(rein='20210101'), oig(bus='JANE ROE')], sam, {'40831': '21095'}, {'21095': {'state': 'KY'}})
        self.assertEqual((st['health'], st['federal'], st['ended'], st['withheld']), (2, 1, 1, 1))
        self.assertEqual(counts['21095'], {'ban_total': 3, 'ban_health': 2, 'ban_federal': 1, 'ban_private': 1})
        self.assertEqual(len(listed['21095']), 2)       # the unnamed one is only counted
        self.assertFalse([x for x in ('DOE', 'ROE') if x in repr(listed) + repr(out)])
        self.assertEqual({r[2] for r in out}, {'ACME CARE, INC', 'Bad Builders LLC'})

    def test_shown(self):
        self.assertEqual([B.shown(v) for v in ('JANE A ROE, MD, LLC', 'JANE ROE, INC', 'DR ROE PA', 'XIN YU ROE, INC', 'MILA ROE THERAPY, LLC', 'ACME CARE, INC')], [None, None, None, None, None, 'ACME CARE, INC'])

    def test_shown_like_a_person(self):
        for v in ('LEE ROE ASSOCIATES, INC', 'J. P. ROE, INC.', 'ROE AND ASSOCIATES', 'ROE & SONS HAULING INC', 'X ROE OWNER OF ACME HOLDINGS LLC'):
            self.assertIsNone(B.shown(v), v)
        self.assertTrue(B.shown('BLUEGRASS HOME CARE CENTER, INC') and B.shown('Acme Contracting, LLC'))

    def test_pack(self):
        head = ['Classification', 'Name', 'First', 'Last', 'City', 'State / Province', 'Country', 'Zip Code', 'Excluding Agency', 'Exclusion Type', 'Active Date', 'Termination Date', 'SAM Number']
        rows = [['Firm', 'Bad Builders LLC', '', '', 'Harlan', 'KY', 'USA', '408311234', 'ARMY', 'Ineligible', '01/02/2024', 'Indefinite', 'S1'], ['Individual', '', 'Jane', 'Doe', 'Harlan', 'KY', 'USA', '40831', 'ARMY', 'x', '01/02/2024', '', 'S2'],
                ['Firm', 'Richard Roe', '', '', 'Harlan', 'KY', 'USA', '40831', 'ARMY', 'x', '01/02/2024', '', 'S3'], ['Firm', 'Far Ltd', '', '', 'Paris', '', 'FRA', '', 'OFAC', 'x', '', '', 'S4'],
                ['Firm', 'Twice Care, Inc.', '', '', 'Harlan', 'KY', 'USA', '40831', 'HHS', 'x', '01/02/2024', '', 'S5']]        # on the HHS list already
        with tempfile.TemporaryDirectory() as t:
            with open(os.path.join(t, 'a.csv'), 'w', newline='', encoding='utf-8') as fh:
                csv.writer(fh).writerows([head, *rows])
            B.pack(os.path.join(t, 'a.csv'), os.path.join(t, 'o', 'x.json.gz'))
            with gzip.open(os.path.join(t, 'o', 'x.json.gz'), 'rt', encoding='utf-8') as fh:
                got = json.load(fh)['rows']
        self.assertEqual(got[0], ['Bad Builders LLC', 'Harlan', 'KY', '40831', 'ARMY', 'Ineligible', '2024-01-02', '', 'S1'])
        self.assertEqual((len(got), got[1][0], got[1][-1]), (2, None, None))


if __name__ == '__main__':
    unittest.main()
