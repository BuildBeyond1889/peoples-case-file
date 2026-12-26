import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import recalls as K  # noqa: E402


def rec(ev, num, name='Acme Foods, Inc.', cls='Class II', zip_='40831-1234', country='United States', why='May contain glass'):
    return {'event_id': ev, 'recall_number': num, 'recall_initiation_date': '20250102', 'classification': cls, 'status': 'Ongoing', 'country': country, 'state': 'KY', 'city': 'Harlan', 'postal_code': zip_, 'recalling_firm': name,
            'product_description': 'Beans. Questions? Call 1-606-555-0100 or a@b.com', 'reason_for_recall': why}


class Recalls(unittest.TestCase):
    def setUp(self):
        food = [rec('1', 'F-1'), rec('1', 'F-2', cls='Class I', why='Botulism'), rec('2', 'F-3', name='Jane Doe'), rec('3', 'F-4', country='Canada', zip_='')]
        self.listed, out, self.counts, self.st = K.build({'food': food, 'drug': [], 'device': []}, [{'date': '2024-01-02', 'name': 'Acme Foods, Inc.', 'why': 'Adulterated'}] * 2, {'40831': '21095'}, {'21095': {'state': 'KY'}})
        self.out = [dict(zip(K.ALL_COLS, r)) for r in out]

    def test_once(self):                                # two products, one recall: the serious one stands for it
        self.assertEqual((self.st['recalls'], self.st['abroad'], self.counts['21095']['recall_total'], self.counts['21095']['recall_serious']), (3, 1, 2, 1))
        r = next(x for x in self.out if x['id'] == 'F1')
        self.assertEqual((r['cls'], r['items'], r['why'], r['fips']), (1, 2, 'Botulism', '21095'))

    def test_letters(self):                             # no place, so it can't join anything; the same letter twice is one
        w = [x for x in self.out if x['kind'] == 'W']
        self.assertEqual([(x['state'], x['fips'], x['letters']) for x in w], [('', None, 1)])

    def test_private(self):
        self.assertFalse([x for x in ('Doe', '555', '@') if x in repr(self.listed) + repr(self.out)])

    def test_short(self):
        self.assertEqual(K.short('one two three', 8), 'one two …')
        self.assertEqual((K.day('20250102'), K.day('04/05/2022'), K.day('')), ('2025-01-02', '2022-04-05', ''))


if __name__ == '__main__':
    unittest.main()
