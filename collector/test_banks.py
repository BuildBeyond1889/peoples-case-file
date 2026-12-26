import os, sys, unittest
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import banks as B  # noqa: E402

CTY = {'17121': {'state': 'IL', 'name': 'Marion'}, '36061': {'state': 'NY', 'name': 'New York'}}


def occ(**k):
    return dict({'Amount': 0, 'BankName': '', 'CompanyName': '', 'CharterNumber': 1, 'CityName': 'Salem', 'DocumentNumber': '2013-1', 'EnforcementInstIAPType': 'Institution', 'EnforcementTypeCode': 'CMP', 'FirstName': '', 'LastName': '',
                 'StateAbbreviation': 'IL', 'TerminationDate': None, 'SubjectMatterAssociations': 'B|A|A', 'CompleteDate': '2013-09-11T00:00:00-04:00'}, **k)


def fed(org, person='', action='Civil Money Penalty $5,000'):
    return {'Effective Date': '2020-01-02', 'Termination Date': '', 'Individual': person, 'Banking Organization': org, 'Action': action, 'URL': 'https://www.federalreserve.gov/x.htm'}


class Banks(unittest.TestCase):
    def setUp(self):
        fd = [{'NAME': 'Iuka State Bank', 'CERT': '7', 'CITY': 'SALEM', 'STALP': 'IL', 'STCNTY': '17121', 'ASSET': '100', 'NAMEHCR': 'IUKA BANCSHARES INC', 'CITYHCR': 'SALEM', 'STALPHCR': 'IL'},
              {'NAME': 'Other Bank', 'CERT': '8', 'CITY': 'SALEM', 'STALP': 'IL', 'STCNTY': '17121', 'ASSET': '5', 'NAMEHCR': 'DOE FAMILY TRUST CO', 'CITYHCR': '', 'STALPHCR': ''}]
        o = [occ(BankName='Iuka State Bank', Amount=1000.0), occ(BankName='Iuka State Bank', LastName='Doe')]
        f = [fed('Iuka Bancshares, Inc., Salem, Illinois and The Iuka State Bank, Salem, Illinois'), fed('', 'Jane Doe, X')]
        c = [{'date': '2024-01-02', 'name': 'Acme Lending LLC', 'about': '', 'url': 'https://www.consumerfinance.gov/enforcement/actions/acme/'}]
        t = {'ACME LENDING LLC': Counter({'total': 5, 'late': 1, 'p:Mortgage': 4}), 'Jane Doe': Counter(total=2)}
        self.listed, out, self.counts, self.st = B.build(fd, o, f, c, t, CTY, {('IL', B_town('Salem')): '17121'})
        self.out = [dict(zip(B.ALL_COLS, r)) for r in out]

    def test_county(self):
        c = self.counts['17121']
        self.assertEqual((c['bank_banks'], c['bank_assets'], c['bank_orders'], c['bank_fines']), (2, 105000, 3, 6000))        # the Fed's fine counts once

    def test_people(self):
        self.assertNotIn('Doe', repr(self.listed) + repr(self.out))
        self.assertNotIn('DOE', repr(self.listed) + repr(self.out))

    def test_cfpb_joins_nothing(self):                 # no place given: none is made up
        self.assertEqual({(x['state'], x['fips']) for x in self.out if x['agency'] == 'CFPB' or x['what'] == 'T'}, {('', None)})
        self.assertEqual([(x['complaints'], x['late'], x['top']) for x in self.out if x['what'] == 'T'], [(5, 1, [['Mortgage', 4]])])

    def test_places(self):
        self.assertEqual(B.places_in('A Company, New York, New York; B Company, Inc., New York, New York'), [('A Company', 'New York', 'NY'), ('B Company, Inc.', 'New York', 'NY')])
        self.assertEqual(B.places_in('M&T Bank, Buffalo, NY'), [('M&T Bank', 'Buffalo', 'NY')])
        self.assertEqual(B.places_in('X Corporation and X Trust Company, both of Boston, Massachusetts'), [('X Corporation', 'Boston', 'MA'), ('X Trust Company', 'Boston', 'MA')])
        self.assertEqual(B.places_in('EagleBank'), [('EagleBank', None, '')])


def B_town(v):
    import labor
    return labor.town(v)


if __name__ == '__main__':
    unittest.main()
