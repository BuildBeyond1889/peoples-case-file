"""Water-discharge permits (national.py permits): the current version only, individual permits only."""
import csv, io, os, tempfile, unittest, zipfile

os.environ['TPC_TEST'] = '1'
import national as N  # noqa: E402

HEAD = ['ACTIVITY_ID', 'EXTERNAL_PERMIT_NMBR', 'VERSION_NMBR', 'PERMIT_TYPE_CODE', 'PERMIT_STATUS_CODE', 'PERMIT_NAME', 'EFFECTIVE_DATE', 'EXPIRATION_DATE']


def ymd(years):
    return f'01/15/{int(N.TODAY[:4]) + years}'


def zipped(rows):
    s = io.StringIO()
    w = csv.writer(s, quoting=csv.QUOTE_ALL)
    w.writerow(HEAD)
    for pid, v, typ, st, a, b in rows:
        w.writerow(['9', pid, v, typ, st, 'A PERSON', a, b])
    p = os.path.join(tempfile.mkdtemp(), 'npdes.zip')
    with zipfile.ZipFile(p, 'w') as z:
        z.writestr('ICIS_PERMITS.csv', s.getvalue())
    return p


class Permits(unittest.TestCase):
    def test_version_zero_is_current_whatever_the_order(self):
        old, new = ('KY1', '5', 'NPD', 'EXP', '10/01/2015', '09/30/2020'), ('KY1', '0', 'NPD', 'EFF', ymd(-1), ymd(4))
        for rows in ([old, new], [new, old]):
            out, _ = N.permits(zipped(rows))
            self.assertEqual(out['KY1'][1], 'EFF')
        out, _ = N.permits(zipped([('KY2', '1', 'NPD', 'EXP', '', ''), ('KY2', '3', 'NPD', 'ADC', '', ''), ('KY2', '2', 'NPD', 'EXP', '', '')]))
        self.assertEqual(out['KY2'][1], 'ADC')                      # no version 0: the latest past one

    def test_a_terminated_current_version_hides_older_ones(self):
        self.assertEqual(N.permits(zipped([('KY1', '2', 'NPD', 'EFF', ymd(-1), ymd(4)), ('KY1', '0', 'NPD', 'TRM', ymd(-1), ymd(4))]))[0], {})

    def test_only_individual_permits_and_no_names(self):
        out, st = N.permits(zipped([('A', '0', 'GPC', 'EFF', ymd(-1), ymd(4)), ('B', '0', 'NPD', 'PND', '', ''), ('C', '0', 'NPD', 'ADC', ymd(-7), ymd(-2))]))
        self.assertEqual(list(out), ['C'])
        self.assertNotIn('A PERSON', str(out))
        self.assertEqual((st['permits'], st['continued'], st['in_force']), (1, 1, 0))

    def test_dates(self):
        self.assertEqual(N.permit_date(ymd(4), 11), ymd(4)[6:] + '-01-15')
        self.assertEqual([N.permit_date(x, 11) for x in ('', 'x', '01/01/1016', '01/01/2999')], [None] * 4)

    def test_county_counts_a_shared_permit_once(self):
        soon = (N.dt.date.fromisoformat(N.TODAY) + N.dt.timedelta(days=30)).isoformat()
        site = lambda *ps: [None] * (len(N.FAC_COLS) - 2) + [list(ps), None]
        a, b, c = ['A', 'EFF', None, soon], ['B', 'ADC', None, '2020-01-01'], ['C', 'EXP', None, '2020-01-01']
        self.assertEqual(N.permit_counts([site(a, b), site(a), site(c)]),
                         {'permits': 3, 'permits_continued': 1, 'permits_expired': 1, 'permits_ending_1y': 1})
        self.assertEqual(N.FAC_COLS[-2:], ['permits', 'dmr'])

    def test_pilot_uses_the_same_rule(self):
        import inspect
        import collect
        self.assertIn('national.newer_version', inspect.getsource(collect.npdes_enrich))


if __name__ == '__main__':
    unittest.main()
