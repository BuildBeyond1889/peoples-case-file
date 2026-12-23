"""Coal permits (coal_permits.py) and how families.py puts them on company pages."""
import json, os, ssl, tempfile, unittest

import check_national
import coal_permits as K
import families
import national as N

SQ = lambda x, y: {'properties': {'PWSID': x}, 'geometry': {'type': 'Polygon', 'coordinates': [[[y, 36], [y + 1, 36], [y + 1, 37], [y, 37], [y, 36]]]}}  # noqa: E731
CTY = {'21095': {'state': 'KY'}, '54005': {'state': 'WV'}}
AREAS = N.Areas([SQ('21095', -84), SQ('54005', -82)])


def rec(i, pid, permittee, status=1, at=(-83.5, 36.5, 1), company=None, msha=None, prog=3, approved=0, mine=None):
    return [i, permittee, company, status, mine, pid, msha, 5, approved, None, prog, list(at) if at else None]


class Coal(unittest.TestCase):
    def test_rows(self):
        rows = [rec(1, 'A1', 'Acme Coal LLC', 7, msha='15-18345'), rec(2, 'A1', 'Acme Coal LLC', 1, company='ACME COAL, LLC', msha='1518345'),
                rec(3, 'A2', 'Jane Q Doe', company='Jane Q Doe'), rec(4, 'Unknown', 'Acme Coal LLC'), rec(5, ' ', 'Acme Coal LLC'),
                rec(6, 'A3', 'Acme Coal LLC', 5, at=(-81.5, 36.5, 1), company='Dig Mining Inc', approved=9e15, prog=2),
                rec(7, 'T1', 'Ten Coal Co', 7, at=(19.0, 3.3, 1), prog=4), rec(8, 'X1', 'Lost Coal Co', at=(19.0, 3.3, 1))]
        out, loose, st = K.build(rows, AREAS, CTY, today='2026-12-23')
        ky = [dict(zip(K.COLS, r)) for r in out['21095']]
        self.assertEqual([(r['permit'], r['status'], r['msha']) for r in ky], [('A1', 'active', '1518345'), ('A2', 'active', None)])   # one row per permit
        self.assertIsNone(ky[0]['operator'])                                  # the same company written another way
        self.assertEqual((ky[1]['name'], ky[1]['withheld'], ky[1]['operator']), (None, 1, None))
        self.assertNotIn('Doe', json.dumps([out, loose]))
        wv = dict(zip(K.COLS, out['54005'][0]))
        self.assertEqual((wv['status'], wv['operator'], wv['approved']), ('revoked', 'Dig Mining Inc', None))     # a future date is unknown
        self.assertEqual([(r[0], r[1], r[-2]) for r in loose], [('T1', 'TN', None)])     # wrong map point: state only, never a guessed county
        self.assertEqual((st['without_permit_number'], st['no_county'], st['names_withheld']), (2, 2, 1))
        self.assertEqual(K.counts(out['54005']), {'coal_permits': 1, 'coal_active': 0, 'coal_revoked': 1})

    def test_day(self):
        self.assertEqual(K.day(0, '2026-12-23'), '1970-01-01')
        self.assertIsNone(K.day(-9e15, '2026-12-23'))
        self.assertIsNone(K.day(None, '2026-12-23'))

    def test_company_pages(self):
        d = tempfile.mkdtemp()
        row = lambda pid, st, name, msha=None, status='active': dict(dict.fromkeys(K.COLS), permit=pid, state=st, name=name, msha=msha, status=status, fips='21095')  # noqa: E731
        nodes = {'c-1': {'names': {'Acme Coal LLC'}, 'states': {'KY'}, 'mines': {'1518345'}},
                 'o-2': {'names': {'Big Coal Inc'}, 'states': {'KY'}, 'mines': set()}, 'o-3': {'names': {'Big Coal Inc'}, 'states': {'KY', 'WV'}, 'mines': set()},
                 'o-4': {'names': {'Acme Coal Inc'}, 'states': {'KY'}, 'mines': set()}}
        rows = [row('P1', 'KY', 'Other Coal LLC', '1518345', 'released'), row('P2', 'KY', 'ACME COAL, LLC'), row('P3', 'WV', 'Acme Coal LLC'),
                row('P4', 'KY', 'Big Coal Inc'), row('P5', 'WV', 'Big Coal Inc'), row('P6', 'KY', None)]
        json.dump([['P7', 'KY', 'Acme Coal LLC', 0, None, None, None, 'revoked', None, None, None, None]], open(os.path.join(d, 'coal_no_county.json'), 'w'))
        got = families.coal_link(nodes, rows, d, {'coal': K.COLS}, {})
        self.assertEqual({k: [(r['permit'], r['via']) for r in v] for k, v in got.items()},
                         {'c-1': [('P2', 'name'), ('P7', 'name'), ('P1', 'mine')], 'o-3': [('P5', 'name')]})   # two Big Coals in KY: neither gets P4
        self.assertEqual(families.coal_by(got['c-1']), {'active': 1, 'revoked': 1, 'released': 1})
        self.assertEqual(families.coal_link(nodes, rows, d, {}, {}), {})
        self.assertNotIn('lon', got['c-1'][0])

    def test_tls_still_checks_certificates(self):
        c = K.tls()
        self.assertTrue(c.check_hostname)
        self.assertEqual(c.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(any('DigiCert Global G2 TLS RSA SHA256 2020 CA1' in str(x['subject']) for x in c.get_ca_certs()))

    def test_lost_source_is_reported(self):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, 'meta.json'), 'w') as f:
            json.dump({'sources': {'tri': {}}}, f)
        self.assertEqual(check_national.lost_sources(d, {'sources': {'tri': {}, 'osmre': {}}}), ['osmre'])
        self.assertEqual(check_national.lost_sources(d, None), [])

    def test_center(self):
        self.assertEqual(K.center([[[0, 0], [1, 0], [1, 1]], [[0, 0], [4, 0], [4, 2]]])[:2], (2, 1))
        self.assertIsNone(K.center([]))


if __name__ == '__main__':
    unittest.main()
