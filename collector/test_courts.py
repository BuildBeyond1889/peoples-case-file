import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import courts as C  # noqa: E402

try:
    import pandas
except ImportError:                                    # only packing the big file needs it, and that is done by hand
    pandas = None

CTY = {'21095': {'state': 'KY'}}


def case(i, who='ACME MOTORS, INC.', **k):
    import pandas as pd
    r = dict(DISTRICT='43', OFFICE='6', DOCKET=f'{i:07d}', FILEDATE='2025-03-04', JURIS=3.0, NOS=365.0, CLASSACT=-8.0, COUNTY='21095', MDLDOCK='-8', DEF=who, DISP=-8.0, JUDGMENT=0.0, TAPEYEAR=2026.0, PLT='ROE, JANE')
    r.update(k)
    return dict(r, FILEDATE=pd.Timestamp(r['FILEDATE']))


class Courts(unittest.TestCase):
    def reduce(self, rows):
        import pandas as pd
        d = pd.DataFrame(rows)[C.READ]
        return C.reduce(d.sort_values('TAPEYEAR', kind='stable').drop_duplicates(['DISTRICT', 'OFFICE', 'DOCKET'], keep='last'), CTY)

    def test_named(self):
        self.assertEqual([C.named(v) for v in ('ACME MOTORS, INC. ET AL', 'ACME MOTORS, INC., et al.', 'ROE, JANE', 'JANE ROE', 'THE VERY LONG COMPANY NAME, INC', '')], ['ACME MOTORS, INC.', 'ACME MOTORS, INC.', None, None, None, None])

    @unittest.skipUnless(pandas, 'pandas is only needed to pack the file')
    def test_reduce(self):
        rows = [case(i) for i in range(10)] + [case(3, TAPEYEAR=2020.0, NOS=442.0), case(20, DISP=10.0), case(21, 'ROE, JANE'), case(22, FILEDATE='2001-01-01'), case(23, 'VERY LONG COMPANY NAME, INC. O'), case(24, 'ACME MOTORS INC', JURIS=1.0, NOS=893.0, DISP=6.0, JUDGMENT=1.0),
                                                case(25, 'TINY SHOP LLC'), case(26, 'TINY SHOP LLC')]
        com, places, counts, st = self.reduce(rows)
        self.assertEqual(com, [['ACME MOTORS, INC.', 'E', 'KY', 1, 0, 0, 0, 1, 1, '2025-03-04', '2025-03-04'], ['ACME MOTORS, INC.', 'P', 'KY', 10, 10, 0, 0, 0, 0, '2025-03-04', '2025-03-04']])
        self.assertEqual([p[:4] for p in places], [['21095', 'ACME MOTORS, INC.', 'P', 10]])       # two suits against a shop could point at who sued
        self.assertEqual(counts['21095'], {'court_total': 13, 'court_open': 13, 'court_product': 13, 'court_work': 0, 'court_consumer': 0, 'court_rights': 0, 'court_unnamed': 1})
        self.assertEqual((st['suits'], st['cut'], st['not_company'], st['companies'], st['paged']), (14, 1, 1, 2, 1))
        self.assertNotIn('ROE', repr((com, places, counts, st)))

    @unittest.skipUnless(pandas, 'pandas is only needed to pack the file')
    def test_build(self):
        com, places, counts, st = self.reduce([case(i) for i in range(12)])
        o = {'rows': com + [['ROE, JANE', 'P', 'KY', 9, 0, 0, 0, 0, 0, '2025-01-01', '2025-01-01']], 'places': places, 'counts': [[f, *c.values()] for f, c in counts.items()], 'stats': st, 'made': '2026-12-26'}
        listed, out, counts, st = C.build(o, CTY)
        r = dict(zip(C.ALL_COLS, out[0]))
        self.assertEqual((len(out), r['cases'], r['court'], r['state'], r['fips']), (1, 12, 'KY', '', None))       # the court's state is never the company's
        self.assertEqual([dict(zip(C.COLS, x))['cases'] for x in listed['21095']], [12])

    def test_not_companies(self):
        for v in ('UNITED STATES OF AMERICA', 'THE CITY OF NEW YORK', 'COUNTY OF MERCER', 'KNOX COUNTY', 'KNOX COUNTY, ET AL', 'KNOX COUNTY, OHIO', 'OHIO ADULT PAROLE AUTHORITY', 'HARRIS COUNTY TEXAS', 'MONTANA, STATE OF', 'LEON COUNTY SCHOOL BOARD', 'HELIX WATER DISTRICT', 'MARION COUNTY JAIL', 'MESA POLICE DEPARTMENT', 'KINGS COUNTY SUPERIOR COURT', 'ABC CORP.', 'D, INC.', 'STATE OF HAWAII DEPARTMENT OF', 'WAL-MART STORES EAST, LIMITED'):
            self.assertIsNone(C.named(v), v)
        for v in ('UNITED STATES STEEL CORP.', 'BOSTON SCIENTIFIC CORPORATION', 'COUNTY WIDE PLUMBING, INC.', 'ABC SUPPLY CO., INC.'):
            self.assertTrue(C.named(v), v)

    def test_codes(self):
        self.assertEqual(len(C.DISTRICT), 94)
        self.assertNotIn('PLT', C.READ)


if __name__ == '__main__':
    unittest.main()
