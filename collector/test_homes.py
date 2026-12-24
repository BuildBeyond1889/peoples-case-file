import csv, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import families, homes as H, osha as O, osha_companies as OC

CTY = {'21095': {'state': 'KY', 'name': 'Harlan County'}, '51059': {'state': 'VA', 'name': 'Fairfax County'}, '51600': {'state': 'VA', 'name': 'Fairfax city'}}


class Areas:
    def containing(self, lon, lat):
        return ['51600']


def home(ccn, name, legal, st='KY', county='Harlan', **k):
    return dict({H.CCN: ccn, 'Provider Name': name, 'Legal Business Name': legal, 'State': st, 'County/Parish': county, 'City/Town': 'HARLAN', 'Longitude': '-77.3', 'Latitude': '38.8', 'Provider Address': '1 Secret Road',
                 'Ownership Type': 'For profit - Corporation', 'Number of Certified Beds': '100', 'Average Number of Residents per Day': '80.4', 'Overall Rating': '1', 'Health Inspection Rating': '2',
                 'Staffing Rating': '', 'Special Focus Status': '', 'Abuse Icon': 'N', 'Chain Name': '', 'Number of Facilities in Chain': '', 'Provider Changed Ownership in Last 12 Months': 'N'}, **k)


def owner(ccn, name, role, kind='Organization', pct='NOT APPLICABLE', since='since 01/02/2020'):
    return {H.CCN: ccn, 'Owner Name': name, 'Owner Type': kind, H.ROLE: role, 'Ownership Percentage': pct, 'Association Date': since}


class Homes(unittest.TestCase):
    def build(self, info, own, fine=(), cite=()):
        with tempfile.TemporaryDirectory() as t:
            paths = {}
            for k, v in (('nh_info', info), ('nh_own', own), ('nh_fine', fine), ('nh_cite', cite)):
                paths[k] = os.path.join(t, k + '.csv')
                with open(paths[k], 'w', encoding='utf-8', newline='') as f:
                    if v:
                        w = csv.DictWriter(f, list(v[0]))
                        w.writeheader()
                        w.writerows(v)
            return H.build(paths, H.county_finder(CTY, Areas()), '2026-12-24')

    def test_people_and_roles(self):
        five = '5% OR GREATER DIRECT OWNERSHIP INTEREST'
        listed, named, counts, st = self.build(
            [home('1', 'Pine Home', 'PINE CARE LLC', **{'Chain Name': 'JOHN Q SMITHSON', 'Special Focus Status': 'SFF', 'Abuse Icon': 'Y'}), home('2', 'Oak Home', 'Jane Doe', **{'Chain Name': 'OAK GROUP'})],
            [owner('1', 'SMITHSON, JOHN', five, 'Individual', '50%'), owner('1', 'HOLD CO INC', five, pct='60%'), owner('1', 'HOLD CO INC', 'OPERATIONAL/MANAGERIAL CONTROL', since='since 03/04/2018'),
             owner('1', 'BIG BANK CORP', '5% OR GREATER MORTGAGE INTEREST'), owner('1', 'ADVISORS LLP', 'ADP OF THE SNF'), owner('1', 'SMITHSON FAMILY TRUST', five), owner('2', '', 'Ownership Data Not Available', '')],
            [{H.CCN: '1', 'Penalty Date': '2024-05-01', 'Penalty Type': 'Fine', 'Fine Amount': '1000.4'}, {H.CCN: '1', 'Penalty Date': '2024-05-01', 'Penalty Type': 'Payment Denial', 'Fine Amount': ''}],
            [{H.CCN: '1', 'Survey Date': d, 'Scope Severity Code': s, 'Citation under IDR': i, 'Citation under IIDR': 'N'} for d, s, i in
             (('2025-01-01', 'J', 'N'), ('2025-01-01', 'G', 'N'), ('2025-01-01', 'D', 'N'), ('2025-01-01', 'K', 'Y'), ('2019-01-01', 'L', 'N'))])
        a, b = (dict(zip(H.COLS, r)) for r in listed['21095'])
        self.assertEqual((a['name'], a['people'], a['unnamed'], a['chain'], a['harm'], a['ij'], a['fined'], a['denials'], a['watch'], a['staffing']), ('PINE CARE LLC', 1, 1, None, 1, 1, 1000, 1, 'S', None))
        self.assertEqual(a['owners'], [['HOLD CO INC', 'DM', 60, '2018-03-04'], ['BIG BANK CORP', 'S', None, None], ['ADVISORS LLP', 'A', None, None]])
        self.assertEqual((b['name'], b['unnamed'], b['chain']), (None, 1, 'OAK GROUP'))
        one = lambda chain: dict(zip(H.COLS, self.build([home('1', 'Pine Home', 'PINE CARE LLC', **{'Chain Name': chain})], [owner('1', 'ZED OAKES HOLDINGS LLC', 'ADP OF THE SNF')])[0]['21095'][0]))['chain']
        self.assertEqual([one(x) for x in ('MARY JONES', 'ZED OAKES', 'JONES SENIOR LIVING')], [None, 'ZED OAKES', 'JONES SENIOR LIVING'])
        s = json.dumps([listed, named]).upper()
        for x in ('SMITHSON', 'JANE', 'SECRET'):
            self.assertNotIn(x, s)
        self.assertEqual({r[2]: r[6] for r in named}, {'PINE CARE LLC': 1, 'HOLD CO INC': 1, 'BIG BANK CORP': 0, 'ADVISORS LLP': 0})
        self.assertEqual((counts['21095']['care_homes'], counts['21095']['care_watch'], st['citations_in_dispute']), (2, 1, 1))

    def test_county(self):
        f = H.county_finder(CTY, Areas())
        self.assertEqual((f('KY', 'HARLAN', None, None), f('VA', 'Fairfax', '-77.3', '38.8'), f('KY', 'Nowhere', '', '')), ('21095', '51600', None))

    def test_lender_page(self):
        r = lambda ccn, stake, fined: dict(dict.fromkeys(H.ALL_COLS, 0), ccn=ccn, name='BIG BANK CORP', state='KY', stake=stake, fined=fined)
        b = families.osha_block(families.labor_sort([r('1', 0, 900), r('2', 1, 50)], 'care'), 1, 'care')
        self.assertEqual((b['total'], b['cited'], b['fined'], [x[0] for x in b['rows']]), (2, 1, 50, ['2', '1']))      # its own homes first; the other's fines aren't added
        self.assertEqual(sorted(OC.gather(care=[('big bank corp', 'BIG BANK CORP', r('1', 0, 0))])), ['w-big-bank-corp'])

    def test_last_good(self):
        import gzip
        row = [None] * len(H.COLS)
        row[H.COLS.index('name')], row[H.COLS.index('owners')] = 'Acme Inc', [['Hold Co Inc', 'D', 1, None], ['Jane Doe', 'D', 1, None]]
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, 'b.json.gz')
            with gzip.open(p, 'wt', encoding='utf-8') as f:
                json.dump({'cols': H.ALL_COLS, 'listed': {'21095': [row]}, 'named': [], 'counts': {}, 'stats': {}, 'sources': {}}, f)
            got = O.last_good(p, RuntimeError('down'), H.ALL_COLS, H.COLS)[0]['21095'][0]
            self.assertEqual((got[H.COLS.index('name')], got[H.COLS.index('owners')]), ('Acme Inc', [['Hold Co Inc', 'D', 1, None]]))


if __name__ == '__main__':
    unittest.main()
