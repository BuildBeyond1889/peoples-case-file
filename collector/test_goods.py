import io, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import goods as G  # noqa: E402
import trade as T  # noqa: E402

YEAR = int(G.N.TODAY[:4]) - 1


def recall(num, title='Acme Recalls Beds', harm='None reported', **who):
    return {'RecallNumber': num, 'RecallDate': f'{YEAR}-02-03T00:00:00', 'Title': title, 'URL': 'https://www.cpsc.gov/Recalls/x', 'ConsumerContact': 'Call 606-555-0100', 'Products': [{'Name': 'Beds', 'NumberOfUnits': 'About 1.2 million (In addition, 300 in Canada)'}],
            'Injuries': [{'Name': harm}], 'Hazards': [{'Name': 'A child can fall.'}], **{k: [{'Name': v} for v in x] for k, x in who.items()}}


def car(camp, filer='Acme Motor Company', text='Acme Motor Company (Acme) is recalling cars.', dnd='No', year='2020', units='50'):
    x = [''] * 29
    x[1], x[2], x[3], x[4], x[6], x[7], x[10], x[11], x[13], x[15], x[19], x[20], x[27], x[28] = camp, 'ACME', 'ONE', year, 'AIR BAGS:FRONTAL', filer, 'V', units, 'ODI', f'{YEAR}0102', text, 'It can hurt.', dnd, 'No'
    return '\t'.join(x) + '\n'


def notice(title, abstract, **k):
    return dict({'title': title, 'abstract': abstract, 'document_number': '1', 'publication_date': f'{YEAR}-05-06', 'html_url': 'https://www.federalregister.gov/d/1', 'docket_ids': ['File No. 242 3029']}, **k)


class Goods(unittest.TestCase):
    def build(self, cpsc=(), camp='', fines=()):
        r = G.build(cpsc, G.cars(io.StringIO(camp, newline='\n')), fines, {('KY', 'harlan'): '21095'}, {'21095': {'state': 'KY'}})
        return r[0], [dict(zip(G.ALL_COLS, x)) for x in r[1]], r[2], r[3]

    def test_place(self):
        for s, want in (('Pearhead, Inc., of Brooklyn, New York', ('Pearhead, Inc.', 'Brooklyn', 'NY', True)), ('Acme LLC, of Harlan, Ky.', ('Acme LLC', 'Harlan', 'KY', True)), ('Yiwu Trading Co. Ltd., of China', ('Yiwu Trading Co. Ltd.', None, '', False)),
                        ('Petzl America, Inc., Salt Lake City, Utah', ('Petzl America, Inc.', 'Salt Lake City', 'UT', True)), ('Intex Recreation Corp. (Long Beach, California)', ('Intex Recreation Corp.', 'Long Beach', 'CA', True)), ('Two Peaks LLC', ('Two Peaks LLC', None, '', None))):
            self.assertEqual(G.parse(s), want)
        self.assertEqual([G.units(v) for v in ('About 5,633', 'About 31.5 million (In addition, 2)', '752', None, 'Unknown')], [5633, 31500000, 752, None, None])

    def test_product(self):                             # one recall, two firms here, one abroad, one shop
        r = recall('1', 'Acme Recalls Beds; Risk of Death', Importers=['Acme Beds LLC, of Harlan, Kentucky'], Distributors=['Acme Beds LLC, of Harlan, Kentucky', 'Jane Doe, of Harlan, Kentucky'], Manufacturers=['Yiwu Co. Ltd., of China'], Retailers=['Target stores nationwide'])
        listed, out, counts, st = self.build([r])
        self.assertEqual([(x['name'], x['role'], x['fips'], x['deadly'], x['units'], x['harm']) for x in out], [('Acme Beds LLC', 'ID', '21095', 1, 1200000, None)])
        self.assertEqual((counts['21095'], len(listed['21095']), st['abroad']), ({'goods_total': 1, 'goods_deadly': 1, 'goods_private': 0}, 2, 1))
        self.assertFalse([x for x in ('Doe', '555', 'Target', 'Yiwu') if x in repr(listed) + repr(out)])

    def test_cars(self):                                # a row per car model, one recall; no address, so it can join nothing
        _, out, counts, st = self.build(camp=car('21V1') + car('21V1', year='2022', dnd='Yes') + car('21V2', filer='John Smith', text='x'))
        self.assertEqual([(x['id'], x['what'], x['units'], x['state'], x['fips'], x['stop'], x['warn'], x['asked']) for x in out], [('N21V1', 'ACME ONE, 2020 to 2022', 50, '', None, 1, 'D', 1)])
        self.assertEqual((st['cars'], st['cars_unnamed'], counts), (2, 1, {}))

    def test_maker(self):
        self.assertEqual(G.maker('Chrysler (FCA US, LLC)', ''), 'FCA US, LLC')
        self.assertEqual(G.maker('Toyota Motor Engineering & Manufacturing', 'Toyota Motor Engineering & Manufacturing North America, Inc. (Toyota) is recalling certain cars'), 'Toyota Motor Engineering & Manufacturing North America, Inc.')
        self.assertEqual(G.maker('Kia Motors America', 'Other Motors America, Inc. (Other) is recalling cars'), 'Kia Motors America')

    def test_penalty(self):
        t = 'Proposed Settlement Agreement, Stipulation, Order and Judgment, etc.; Shimano, Inc. and Shimano North America Holding, Inc.'
        f = G.penalties([notice(t, 'with Shimano, containing a civil penalty in the amount of $11,500,000, subject to'), notice('Meeting', 'no money')])
        self.assertEqual([(x['who'], x['fine']) for x in f], [(['Shimano, Inc.', 'Shimano North America Holding, Inc.'], 11500000)])
        self.assertEqual([(x['penalties'], x['state']) for x in self.build(fines=f)[1]], [(1, ''), (1, '')])


class Trade(unittest.TestCase):
    A = 'The consent agreement in this matter settles alleged violations of Federal law prohibiting unfair '

    def test_orders(self):
        rows = T.orders([notice('Acme, Inc. and Jane Doe; Analysis of Proposed Consent Order To Aid Public Comment', self.A + 'or deceptive acts or practices.'), notice('Beretta and Ruger; Analysis of Agreement', self.A + 'methods of competition.'), notice('Collection', 'paperwork')])
        out, st = T.build(rows)
        out = [dict(zip(T.ALL_COLS, r)) for r in out]
        self.assertEqual([(x['name'], x['kind'], x['docket'], x['state']) for x in out], [('Acme, Inc.', 'U', '242 3029', '')])
        self.assertEqual((st['orders'], st['compete'], st['named']), (2, 1, 1))
        self.assertNotIn('Doe', repr(out))


if __name__ == '__main__':
    unittest.main()
