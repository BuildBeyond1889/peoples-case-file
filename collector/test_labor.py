import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import labor as L, labor_pull as P  # noqa: E402

HEAD = P.HEAD + ['Participants']


def raw(case='09-CA-1', name='Acme Foods, Inc.', city='Harlan', reason='', closed='', claims='8(a)(3) Discharge (Including Layoff)\n8(a)(5) Refusal to Furnish Information\n', status='Open'):
    return dict(zip(HEAD, [case, name, city, 'KY', '06/01/2026', closed, status, reason, '1,200', claims, 'Charging Party, Individual, Jane Doe, 1 Main St, (606)555-0100']))


class Labor(unittest.TestCase):
    def test_empty_new_month(self):
        get, P.get = P.get, lambda *a: '<p>No results</p>'
        try:
            self.assertEqual(P.month(P.N.TODAY[:7]), (None, 0))
            with self.assertRaises(RuntimeError):                 # an older month is never empty: the page has changed
                P.month('2024-05')
        finally:
            P.get = get

    def test_trim(self):
        x = P.trim(raw())
        self.assertEqual([x[k] for k in P.COLS], ['09-CA-1', 'Acme Foods, Inc.', 'Harlan', 'KY', '2026-06-01', '', 'Open', '', 1200, ['8(a)(3) Discharge (Including Layoff)', '8(a)(5) Refusal to Furnish Information']])
        self.assertNotIn('Doe', repr(x))
        self.assertIsNone(P.trim(raw(case='09-CB-1')))          # a charge against a union
        self.assertIsNone(P.trim(raw(name='Jane Doe'))['name'])
        self.assertEqual(P.trim(raw(claims='call 606-555-0100\n8(b)(1)(A) Coercion\n'))['claims'], [])

    def test_build(self):
        rows = [P.trim(r) for r in (raw(), raw('09-CA-2', reason='Informal Settlement', status='Closed', closed='07/01/2026', claims='8(a)(1) Coercive Rules\n'), raw('09-CA-3', name='Jane Doe', reason='Dismissal Non-adjusted', status='Closed'), raw('09-CA-4', city='Nowhere'))]
        listed, out, counts, st = L.build(rows, {('KY', 'harlan'): '21095'})
        self.assertEqual(counts['21095'], dict(labor_total=3, labor_open=1, labor_remedy=1, labor_fired=2, labor_refuse=2, labor_private=1))
        o = {r[0]: dict(zip(L.ALL_COLS, r)) for r in out}
        self.assertEqual(sorted(o), ['09-CA-1', '09-CA-2', '09-CA-4'])
        self.assertEqual((o['09-CA-2']['end'], o['09-CA-2']['viol'], o['09-CA-4']['fips']), ('R', 1, None))
        self.assertEqual((st['charges'], st['no_county'], len(listed['21095'])), (4, 1, 3))

    def test_town(self):
        self.assertEqual({L.town(x) for x in ('St. Louis', 'Saint Louis', 'ST LOUIS')}, {'stlouis'})
        self.assertEqual(L.town('Bayamón'), 'bayamon')

    def test_months(self):
        self.assertEqual(list(P.months('2025-11', '2026-02-03')), ['2025-11', '2025-12', '2026-01', '2026-02'])


if __name__ == '__main__':
    unittest.main()
