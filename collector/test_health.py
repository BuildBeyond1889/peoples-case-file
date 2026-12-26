import os, sys, unittest
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import health as K, homes as H  # noqa: E402


def owner(e, org='', kind='O', role='5% OR GREATER DIRECT OWNERSHIP INTEREST', pct='60', pe='N', aid='1'):
    return defaultdict(str, {'ENROLLMENT ID': e, 'TYPE - OWNER': kind, 'ORGANIZATION NAME - OWNER': org, 'ROLE TEXT - OWNER': role, 'PERCENTAGE OWNERSHIP': pct, 'ASSOCIATION DATE - OWNER': '03/04/2015',
                             'PRIVATE EQUITY COMPANY - OWNER': pe, 'ASSOCIATE ID - OWNER': aid, 'LAST NAME - OWNER': 'DOE'})


def provider(e, ccn, name, place='', loc='', kind='LLC', prof='P'):
    return {'ENROLLMENT ID': e, 'CCN': ccn, 'ORGANIZATION NAME': name, 'DOING BUSINESS AS NAME': place, 'CITY': 'HARLAN', 'STATE': 'KY', 'ZIP CODE': '408311234', 'PRACTICE LOCATION TYPE': loc, 'ORGANIZATION TYPE STRUCTURE': kind, 'PROPRIETARY_NONPROFIT': prof}


class Health(unittest.TestCase):
    def setUp(self):
        f = {k: [] for k in [*K.MAIN, *K.RATE, 'hc_price']}
        f['hc_enr_h'] = [provider('E1', '180001', 'ACME HOSPITAL LLC', 'HARLAN HOSPITAL', 'MAIN/PRIMARY HOSPITAL LOCATION'), provider('E2', '18S001', 'ACME HOSPITAL LLC', '', 'HOSPITAL PSYCHIATRIC UNIT')]
        f['hc_enr_a'] = [provider('E3', '187001', 'JANE DOE', 'DOE CARE', kind='SOLE PROPRIETOR')]
        f['hc_own_h'] = [owner('E1', 'BIG FUND LP', pe='Y'), owner('E1', kind='I', aid='7'), owner('E1', 'JOHN ROE', aid='8'), owner('E1', 'FIRST BANK NA', role='5% OR GREATER MORTGAGE INTEREST', pct='')]
        f['hc_rate_h'] = [{'Facility ID': '180001', 'Hospital overall rating': '1'}]
        f['hc_hac'] = [{'Facility ID': '180001', 'Payment Reduction': 'Yes'}]
        f['hc_price'] = [{'Hosp_Name': 'Harlan Hospital', 'City': 'Harlan', 'State': 'KY', 'Action': 'Warning Notice'}]
        self.listed, out, self.counts, self.st = K.build(f, {'40831': '21095'}, {'21095': {'state': 'KY'}})
        self.out = {r['name']: r for r in (dict(zip(K.ALL_COLS, x)) for x in out)}

    def test_county(self):
        self.assertEqual(self.counts['21095'], dict(health_total=2, health_hosp=1, health_home=1, health_hospice=0, health_low=1, health_cut=1, health_warn=1, health_pe=1, health_profit=2))
        h = dict(zip(K.COLS, self.listed['21095'][0]))
        self.assertEqual((h['place'], h['name'], h['rating'], h['cut'], h['warn'], h['people'], h['unnamed']), ('HARLAN HOSPITAL', 'ACME HOSPITAL LLC', 1, 1, 1, 1, 1))
        self.assertIn(['BIG FUND LP', 'D', 60, '2015-03-04', 'E'], h['owners'])

    def test_stake(self):                               # a lender's page never counts the hospital as its own
        self.assertEqual([self.out['ACME HOSPITAL LLC'][k] for k in ('stake', 'hospitals', 'low', 'cuts', 'viol')], [1, 1, 1, 1, 1])
        if b := self.out.get('FIRST BANK NA'):
            self.assertEqual([b[k] for k in ('stake', 'hospitals', 'low', 'cuts', 'viol')], [0, 0, 0, 0, 0])

    def test_people(self):
        self.assertFalse([x for x in ('DOE', 'ROE') if x in repr(self.listed) + repr(self.out)])


if __name__ == '__main__':
    unittest.main()
