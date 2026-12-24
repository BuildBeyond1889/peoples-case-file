"""OSHA inspections (osha.py) and how families.py puts them on company pages."""
import csv, io, json, os, tempfile, unittest, zipfile

import families
import osha as O

CTY = {'21095': {'state': 'KY'}, '47025': {'state': 'TN'}}
I = ['activity_nr', 'reporting_id', 'estab_name', 'site_address', 'site_city', 'site_state', 'site_zip', 'naics_code', 'insp_type', 'insp_scope', 'open_date', 'close_case_date']
V = ['activity_nr', 'delete_flag', 'viol_type', 'current_penalty', 'initial_penalty', 'contest_date', 'final_order_date']
J = ['summary_nr', 'rel_insp_nr', 'injury_line_nr', 'degree_of_inj', 'age']


def insp(nr, name, zp='40831', state='KY', date='2024-05-01 00:00:00+00:00', scope='A', typ='H', rep='0452110', city='HARLAN'):
    return [nr, rep, name, '12 Home St', city, state, zp, '236220', typ, scope, date, 'NaT']


def viol(nr, typ='S', cur='100.00', final='2024-07-01 00:00:00+00:00', contest='NaT', deleted=''):
    return [nr, deleted, typ, cur, '200.0', contest, final]


def run(i, v=(), j=()):
    with tempfile.TemporaryDirectory() as t:
        p = {}
        for k, head, body in (('osha_insp', I, i), ('osha_viol', V, v), ('osha_inj', J, j)):
            p[k] = os.path.join(t, k + '.zip')
            with zipfile.ZipFile(p[k], 'w') as z:
                for n in (0, 1):                                  # DOL splits its files into parts
                    s = io.StringIO()
                    csv.writer(s).writerows([head, *body[n::2]])
                    z.writestr(f'x_chunk_{n}.csv', '\ufeff' + s.getvalue())
        return O.build(p, {'40831': '21095', '37752': '47025'}, CTY, today='2026-12-24')


class Osha(unittest.TestCase):
    def test_row(self):
        listed, named, counts, st = run([insp('300000001', 'Acme Builders Inc', typ='M', rep='0418800'), insp('300000002', 'Acme Builders Inc')],
                                        [viol('300000001'), viol('300000001', 'W', '5000', final='NaT', contest='2024-06-01 00:00:00+00:00'), viol('300000001', 'R', '', final='nan'),
                                         viol('300000001', cur='999', deleted='X'), viol('999')],
                                        [['7', '300000001', '1', '1.0', '33'], ['7', '300000001', '1', '1.0', '33'], ['7', '300000001', '2', '2.0', '40'], ['8', 'nan', '1', '1.0', '']])
        r = dict(zip(O.COLS, listed['21095'][0]))
        self.assertEqual((r['viol'], r['serious'], r['willful'], r['repeat'], r['open'], r['contested'], r['penalty'], r['initial'], r['deaths'], r['by'], r['closed']),
                         (3, 1, 1, 1, 2, 1, 5100, 600, 1, 'F', None))
        self.assertEqual(len(listed['21095']), 1)                 # the clean one is counted, not listed
        self.assertEqual((counts['21095']['osha_inspections'], counts['21095']['osha_cited'], counts['21095']['osha_fatal'], st['violations_deleted']), (2, 1, 1, 1))
        self.assertEqual({x[O.ALL_COLS.index('by')] for x in named}, {'F', 'S'})

    def test_people_and_addresses_never_kept(self):
        listed, named, counts, st = run([insp('300000003', 'Jane Q Doe'), insp('300000004', 'Doe Roofing'), insp('300000005', 'Acme Roofing LLC DBA Jane Doe'), insp('300000006', 'Acme Inc', city='12 Doe Lane')],
                                        [viol(f'30000000{n}') for n in (3, 4, 5, 6)])
        s = json.dumps([listed, named])
        for w in ('Doe', 'Home St', '40831'):
            self.assertNotIn(w, s)
        self.assertEqual((len(listed['21095']), len(named), st['name_withheld']), (4, 2, 2))

    def test_state_file_numbers(self):
        names = ['68912 - ACME INC', 'WA317994170 - ACME INC', 'URX2027XMB431X0075 - ACME INC', 'A09CS00001IWOEJAAD - ACME INC', '84 LUMBER CO', 'A1 - ACME INC', '1884 LINE CO.', '68912 - JANE Q DOE']
        _, named, _, st = run([insp(str(i + 1), x) for i, x in enumerate(names)])
        self.assertEqual(sorted(r[1] for r in named), ['1884 LINE CO.', '84 LUMBER CO', 'A1 - ACME INC'] + ['ACME INC'] * 4)
        self.assertEqual(st['name_withheld'], 1)

    def test_left_out(self):
        listed, named, counts, st = run([insp('1', 'Acme Inc', date='2015-01-01 00:00:00+00:00'), insp('2', 'Acme Inc', scope='D'), insp('3', 'Acme Inc', date='2027-01-01'),
                                         insp('4', 'Acme Inc', state='TN'), insp('5', 'Acme Inc', zp='')])
        self.assertEqual((st['inspections'], st['no_inspection_made'], st['no_county'], counts, listed), (2, 1, 2, {}, {}))      # a ZIP in another state than OSHA's gives no county
        self.assertEqual({r[-2] for r in named}, {None})

    def test_last_good_build(self):
        import gzip
        r = lambda n: [n if c == 'name' else 1 for c in O.ALL_COLS]
        with tempfile.TemporaryDirectory() as t:
            p, why = os.path.join(t, 'b.json.gz'), RuntimeError('down')
            with self.assertRaises(RuntimeError):
                O.last_good(p, why)
            with gzip.open(p, 'wt', encoding='utf-8') as f:
                json.dump({'cols': O.ALL_COLS, 'listed': {'21095': [r('Acme Inc')[:-2], r('Jane Doe')[:-2], r(None)[:-2]]}, 'named': [r('Acme Inc'), r('Jane Doe')], 'counts': {}, 'stats': {'a': 1}, 'sources': {}}, f)
            listed, named, *_ = O.last_good(p, why)
            self.assertEqual(([x[1] for x in listed['21095']], [x[1] for x in named]), (['Acme Inc', None, None], ['Acme Inc']))     # today's name rule applies
            os.utime(p, (1, 1))
            with self.assertRaises(RuntimeError):                  # too old: left out
                O.last_good(p, why)

    def test_company_pages(self):
        row = lambda nr, name, st='KY', **k: dict(dict.fromkeys(O.ALL_COLS, 0), insp=nr, name=name, state=st, date='2024-01-01', type='H', **k)
        nodes = {'c-1': {'names': {'Acme Coal Co'}, 'states': {'KY'}}, 'o-1': {'names': {'Acme Coal Co'}, 'states': {'KY'}},
                 'o-2': {'names': {'Twin Inc'}, 'states': {'KY'}}, 'o-3': {'names': {'Twin Inc'}, 'states': {'KY'}}}
        eco = {'e-beta-inc': {'name': 'Beta Inc', 'states': {'OH'}, 'legal': 'beta inc'}}
        groups = {'c-1': {'lead': 'c-1'}, 'o-1': {'lead': 'c-1'}}
        rest = {'sites': [], 'cases': []}
        families.epa_link(nodes, [], [], groups, rest)
        got = families.osha_link([row(1, 'ACME COAL COMPANY', viol=2, serious=2, penalty=50), row(2, 'Acme Coal Co'), row(3, 'Acme Coal Co', 'WV'), row(8, 'Acme Coal Co #12'), row(4, 'Acme Coal LLC'), row(5, 'Twin Inc'),
                                  row(6, 'Beta Inc', 'OH'), row(7, 'Beta Inc', 'KY')], rest['who'], eco, set())
        self.assertEqual({k: [r['insp'] for r in v] for k, v in got.items()}, {'c-1': [1, 8, 2], 'o-1': [1, 8, 2], 'e-beta-inc': [6]})
        b = families.osha_block(got['c-1'], 1)
        self.assertEqual((b['total'], b['cited'], b['serious'], b['penalty'], len(b['rows'])), (3, 1, 2, 50, 1))


if __name__ == '__main__':
    unittest.main()
