import csv, io, json, os, sys, tempfile, unittest, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_companies as EC, families, osha as O, osha_companies as OC, wage as W

HEAD = ['CASE_ID', 'TRADE_NM', 'LEGAL_NAME', 'STREET_ADDR_1_TXT', 'CTY_NM', 'ST_CD', 'ZIP_CD', 'NAIC_CD', 'CASE_VIOLTN_CNT', 'CMP_ASSD', 'EE_ATP_CNT', 'BW_ATP_AMT', 'FINDINGS_START_DATE', 'FINDINGS_END_DATE',
        'FLSA_REPEAT_VIOLATOR', 'FLSA_CL_MINOR_CNT'] + [k + '_VIOLTN_CNT' for k in W.LAWS]


def case(nr, legal, end='2024-05-01 00:00:00+00:00', st='KY', zp='40831', viol=2, back='1200.50', laws=('FLSA',), **k):
    r = dict(dict.fromkeys(HEAD, '0'), CASE_ID=str(nr), LEGAL_NAME=legal, TRADE_NM=k.get('trade', ''), STREET_ADDR_1_TXT='1 Secret Road', CTY_NM='HARLAN', ST_CD=st, ZIP_CD=zp, NAIC_CD='722511', CASE_VIOLTN_CNT=str(viol),
             CMP_ASSD='300', EE_ATP_CNT='4', BW_ATP_AMT=back, FINDINGS_START_DATE=k.get('start', '2022-05-01 00:00:00+00:00'), FINDINGS_END_DATE=end, FLSA_REPEAT_VIOLATOR=k.get('flag', 'N/A'))
    r.update({x + '_VIOLTN_CNT': '1' for x in laws})
    return [r[h] for h in HEAD]


class Wage(unittest.TestCase):
    def build(self, rows):
        with tempfile.TemporaryDirectory() as t:
            p, b = os.path.join(t, 'w.zip'), io.StringIO()
            csv.writer(b).writerows([HEAD] + rows)
            with zipfile.ZipFile(p, 'w') as z:
                z.writestr('a.csv', b.getvalue())
            return W.build(p, {'40831': '21095', '02101': '25025'}, {'21095': {'state': 'KY'}, '25025': {'state': 'MA'}}, '2026-12-24')

    def test_rows(self):
        listed, named, counts, st = self.build([
            case(1, 'Acme Diner LLC', trade='ACME DINER, LLC', flag='RW', laws=('FLSA', 'FMLA')), case(2, 'Jane Doe', trade='Doe Foods Inc'), case(3, 'Clean Inc', viol=0, back='0', laws=()),
            case(4, 'Old Inc', end='2016-12-23 00:00:00+00:00'), case(5, 'Typo Inc', end='3021-05-01 00:00:00+00:00'), case(6, 'Boston Inc', st='MA', zp='2101'), case(7, 'Far Inc', st='OH'),
            case(8, 'Odd Inc', start='0200-10-30 00:00:00+00:00')])
        rows = {r[0]: dict(zip(W.COLS, r)) for r in listed['21095']}
        self.assertEqual(sorted(rows), [1, 2, 8])                         # a clean case is counted, not listed
        a = rows[1]
        self.assertEqual((a['trade'], a['back'], a['workers'], a['penalty'], a['repeat'], a['laws'], a['start'], a['end']), (None, 1200, 4, 300, 'RW', 'FLSA FMLA', '2022-05-01', '2024-05-01'))
        self.assertEqual((rows[2]['name'], rows[2]['trade'], rows[8]['start']), (None, 'Doe Foods Inc', None))
        self.assertEqual(len(listed['25025']), 1)                         # '2101' is ZIP 02101
        self.assertEqual((counts['21095']['wage_cases'], counts['21095']['wage_found'], st['no_date'], st['no_county'], st['name_withheld'], st['cases']), (4, 3, 1, 1, 1, 6))
        self.assertNotIn('Jane Doe', json.dumps([listed, named]))
        self.assertNotIn('Secret', json.dumps([listed, named]))

    def test_pages(self):
        _, named, _, _ = self.build([case(1, 'Acme Diner LLC'), case(2, 'Acme Diner LLC', viol=0, back='0'), case(3, 'Coal Co Inc'), case(4, 'Acme Diner Inc')])
        rest, left = {'sites': [], 'cases': []}, {'rows': [], 'at': {}}
        families.epa_link({'c-1': {'names': {'Coal Co Inc'}, 'states': {'KY'}}}, [], [], {}, rest)
        got = families.osha_link((dict(zip(W.ALL_COLS, r)) for r in named), rest['who'], {}, set(), left, 'wage')
        self.assertEqual([r['case'] for r in got['c-1']], [3])
        only = OC.gather([('acme diner llc', 'ACME DINER LLC', dict(insp=9, state='OH'))], left['rows'])      # one page for both kinds of record
        p = only['w-acme-diner-llc']
        self.assertEqual((len(p['osha']), len(p['wage']), p['states'], sorted(only)), (1, 2, {'KY', 'OH'}, ['w-acme-diner-inc', 'w-acme-diner-llc']))
        b = families.osha_block(families.labor_sort(p['wage'], 'wage'), 1, 'wage')
        self.assertEqual((b['total'], b['cited'], b['back'], b['workers'], b['rows'][0][0]), (2, 1, 1200, 8, 1))


if __name__ == '__main__':
    unittest.main()
