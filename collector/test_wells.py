import gzip, io, json, os, struct, sys, tempfile, time, unittest, zipfile
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import families, osha_companies as OC, wells as W


def find(st, name, lon, lat):
    return {('OK', 'CREEK'): '40037', ('KY', 'LEE'): '21129', ('CA', 'Los Angeles'): '06037', ('NM', 'Doña Ana'): '35013'}.get((st, name))


def dbf(cols, rows):
    head = b''.join(k.encode().ljust(11, b'\0') + b'C' + b'\0' * 4 + bytes([w]) + b'\0' * 15 for k, w in cols) + b'\r'
    body = b''.join(b' ' + b''.join(str(r[k]).encode().ljust(w) for k, w in cols) for r in rows)
    return b'\x03\0\0\0' + struct.pack('<IHH', len(rows), 32 + len(head), 1 + sum(w for _, w in cols)) + b'\0' * 20 + head + body


class Wells(unittest.TestCase):
    def test_status_words(self):
        self.assertEqual([W.OK.get(x, 'other') for x in ('AC', 'OR', 'STFD', 'PASF', 'NE', 'EX', 'TM', '')], ['active', 'orphan', 'orphan', 'plugged', 'X', 'X', 'other', 'other'])
        self.assertEqual([W.ND.get(x, 'other') for x in ('A', 'AB', 'DRY', 'PNC', 'LOC', 'Confidential')], ['active', 'idle', 'plugged', 'X', 'new', 'other'])
        self.assertEqual([W.CA[x] for x in ('Active', 'Idle', 'PluggedOnly', 'New', 'Canceled')], ['active', 'idle', 'plugged', 'new', 'X'])
        self.assertEqual([W.NM[x] for x in ('Temporary Abandonment (expired)', 'Reclamation Fund Approved', 'Never Drilled')], ['idle', 'orphan', 'X'])
        self.assertEqual([W.UT[x] for x in ('Plugged & Abandoned', 'Shut-in', 'Location Abandoned - APD rescinded')], ['plugged', 'idle', 'X'])

    def test_kansas_plug_wins(self):
        self.assertEqual(W.ks('Approved Intent to Drill', 'OIL', '01/02/1985'), 'plugged')
        self.assertEqual(W.ks('', 'GAS-P&A', ''), 'plugged')
        self.assertEqual([W.ks(x, 'OIL', '') for x in ('Producing', 'Approved Intent to Drill', 'Cancelled API Number', 'ON LIST')], ['active', 'new', 'X', 'other'])

    def test_kentucky_never_says_active(self):
        self.assertEqual([W.ky('OIL', ''), W.ky('OIL', 'PA'), W.ky('D&A', ''), W.ky('TRM', '')], ['other', 'plugged', 'plugged', 'X'])

    def test_wyoming_orphans(self):
        self.assertEqual([W.wy('GO', 'SI'), W.wy('GO', 'PA'), W.wy('GO', 'EP'), W.wy('G', 'SI'), W.wy('GS', 'PG'), W.wy(None, None)], ['orphan', 'plugged', 'X', 'idle', 'active', 'other'])

    def test_people_are_counted_never_named(self):
        rows = [('ACME OIL CO', 'CREEK', 'active'), ('ACME OIL CO', 'CREEK', 'plugged'), ('DOE, JANE', 'CREEK', 'active'), ('OTC/OCC NOT ASSIGNED', 'CREEK', 'plugged'), ('ACME OIL CO', 'CREEK', 'X'), ('ACME OIL CO', 'NOWHERE', 'active')]
        a = W.add_up('OK', rows, find)
        self.assertNotIn('DOE', json.dumps(a))
        self.assertEqual((a['private'], a['none'], a['stats']['never_wells'], a['stats']['no_county']), ({'40037': 1}, {'40037': 1}, 1, 1))
        k = W.add_up('KY', [('ACME OIL CO', 'LEE', 'other'), ('ACME OIL CO', 'LEE', 'plugged')], find)
        listed, named, counts, st = W.build({'OK': a, 'KY': k})
        self.assertEqual(listed['40037'], [['ACME OIL CO', 2, 1, 0, 0, 1, 0, 0]])
        self.assertEqual((counts['40037']['well_total'], counts['40037']['well_active'], counts['40037']['well_none'], counts['40037']['well_private']), (4, 2, 1, 1))
        r = {x['state']: x for x in (dict(zip(W.ALL_COLS, v)) for v in named)}
        self.assertEqual((r['OK']['wells'], r['OK']['first'], r['KY']['wells'], r['KY']['plugged'], r['KY']['first']), (2, 0, 0, 0, 2))      # Kentucky's name is the driller's, never "the operator"
        self.assertEqual((st['wells'], st['states'], st['names_withheld']), (6, ['KY', 'OK'], 1))

    def test_one_well_once(self):                      # several permits for one well: its most active state wins
        self.assertEqual(sorted(W.once([('1', 'A', 'x', 'plugged'), ('1', 'B', 'x', 'active'), ('2', 'C', 'x', 'X'), ('', 'D', 'x', 'other'), ('', 'E', 'x', 'other')])), [['B', 'x', 'active'], ['C', 'x', 'X'], ['D', 'x', 'other'], ['E', 'x', 'other']])

    def test_new_states(self):
        self.assertEqual((W.CO['PR'], W.CO['AL'], W.OH['Final Restoration'], W.OH['Orphan Well - Ready'], W.MI['Orphan'], W.WV['Abandoned Well'], W.WV['Plugged']), ('active', 'X', 'plugged', 'orphan', 'orphan', 'idle', 'plugged'))
        self.assertTrue(all(W.NOBODY.search(v) for v in ('HISTORIC OWNER', 'OPERATOR UNKNOWN', 'UNKNOWN - DEP PAID PLUGGING CONTRACT')))
        self.assertEqual(W.add_up('WV', [('ACME GAS LLC', '#005', 'active')], None)['rows'], [['54005', 'ACME GAS LLC', {'active': 1}]])

    def test_places(self):
        self.assertEqual([r[0] for r in W.add_up('CA', [('ACME OIL CO', 'Los Angeles Offshore', 'active')], find)['rows']], ['06037'])
        self.assertEqual([r[0] for r in W.add_up('NM', [('ACME OIL CO', 'Dona Ana', 'active')], find)['rows']], ['35013'])

    def test_files(self):
        with tempfile.TemporaryDirectory() as d:
            z = os.path.join(d, 'a.zip')
            with zipfile.ZipFile(z, 'w') as f:
                f.writestr('x.dbf', dbf([('operator', 20), ('County', 10), ('status', 5)], [{'operator': 'ACME OIL CO', 'County': 'DUNN', 'status': 'A'}]))
            self.assertEqual(list(W.read('ND', z)), [('ACME OIL CO', 'DUNN', 'active')])
            c = os.path.join(d, 'a.csv')
            with open(c, 'w', encoding='utf-8') as f:
                f.write('\ufeffAPI,OPERATOR,COUNTY,WELLSTATUS\n1,"ACME, INC",CREEK,OR\n')
            self.assertEqual(list(W.read('OK', c)), [('ACME, INC', 'CREEK', 'orphan')])
            g = os.path.join(d, 'a.json.gz')
            with gzip.open(g, 'wt') as f:
                json.dump([{'ogrid_name': None, 'county': 'Lea', 'status': 'Active'}], f)
            self.assertEqual(list(W.read('NM', g)), [('', 'Lea', 'active')])

    def test_one_state_down(self):
        """A state that can't be read keeps its last count for a while, under today's name rule; then it is left out."""
        with tempfile.TemporaryDirectory() as d, mock.patch.object(W, 'fetch', side_effect=OSError('down')), mock.patch.object(W.N, 'log'):
            self.assertEqual(W.one('OK', d, 6, find), (None, []))
            for days, left in ((3, True), (400, False)):
                when = time.strftime('%Y-%m-%dT%H:%M:%S+00:00', time.gmtime(time.time() - days * 86400))
                with gzip.open(os.path.join(d, 'OK_sums.json.gz'), 'wt') as f:
                    json.dump({'rows': [['40037', 'ACME OIL CO', {'active': 1}], ['40037', 'JANE DOE', {'active': 2}]], 'private': {}, 'none': {}, 'stats': {}, 'source': {'pulled': when}}, f)
                x, raw = W.one('OK', d, 6, find)
                self.assertEqual(bool(x), left)
                if left:
                    self.assertEqual((x['rows'][1][1], x['private'], raw), (None, {'40037': 2}, []))

    def test_short_file_is_refused(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(W.N, 'log'):
            c = os.path.join(d, 'OK.csv')
            with open(c, 'w') as f:
                f.write('OPERATOR,COUNTY,WELLSTATUS\nACME OIL CO,CREEK,AC\n')
            with mock.patch.object(W, 'fetch', return_value=(c, None)):
                self.assertEqual(W.one('OK', d, 6, find), (None, []))

    def test_company_pages(self):
        row = lambda i, n, w, first=0: dict(dict.fromkeys(W.ALL_COLS, 0), id=i, name=n, state='OK', fips='40037', wells=w, active=w, first=first, date='')
        v = families.labor_sort([row('a', 'ACME OIL CO', 1), row('b', 'ACME OIL CO', 9), row('c', 'ACME OIL CO', 0, 5)], 'well')
        self.assertEqual([r['id'] for r in v], ['b', 'c', 'a'])
        b = families.osha_block(v, 2, 'well')
        self.assertEqual((b['total'], b['wells'], b['first'], len(b['rows'])), (3, 10, 5, 2))
        self.assertEqual([len(p['well']) for p in OC.gather(well=[('acme oil co', 'ACME OIL CO', r) for r in v]).values()], [3])


if __name__ == '__main__':
    unittest.main()
