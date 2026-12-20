"""National discharge readings over limits (collector/national.py effluent)."""
import csv, io, os, tempfile, unittest, zipfile

os.environ['TPC_TEST'] = '1'
import national as N  # noqa: E402

HEAD = ['NPDES_ID', 'PERM_FEATURE_NMBR', 'DMR_VALUE_ID', 'DMR_VALUE_STANDARD_UNITS', 'LIMIT_VALUE_STANDARD_UNITS', 'VIOLATION_CODE',
        'PARAMETER_CODE', 'PARAMETER_DESC', 'STANDARD_UNIT_DESC', 'MONITORING_PERIOD_END_DATE', 'EXCEEDENCE_PCT',
        'STATISTICAL_BASE_CODE', 'STATISTICAL_BASE_SHORT_DESC']


def zipped(rows):
    s = io.StringIO()
    w = csv.writer(s, quoting=csv.QUOTE_ALL)
    w.writerow(HEAD)
    for r in rows:
        w.writerow([r.get(h, '') for h in HEAD])
    p = os.path.join(tempfile.mkdtemp(), 'eff.zip')
    with zipfile.ZipFile(p, 'w') as z:
        z.writestr('NPDES_EFF_VIOLATIONS.csv', s.getvalue())
    return p


def r(**kw):
    base = {'NPDES_ID': 'KY0001', 'PERM_FEATURE_NMBR': '001', 'DMR_VALUE_ID': '1', 'DMR_VALUE_STANDARD_UNITS': '30',
            'LIMIT_VALUE_STANDARD_UNITS': '10', 'VIOLATION_CODE': 'E90', 'PARAMETER_CODE': '01045', 'PARAMETER_DESC': 'Iron, total',
            'STANDARD_UNIT_DESC': 'mg/L', 'MONITORING_PERIOD_END_DATE': '06/30/2026', 'EXCEEDENCE_PCT': '200',
            'STATISTICAL_BASE_SHORT_DESC': 'DAILY MX'}
    base.update(kw)
    return base


class Effluent(unittest.TestCase):
    def test_counts_only_recent_readings_over_limits(self):
        out, st = N.effluent(zipped([
            r(),
            r(DMR_VALUE_ID='1'),                                                  # same reported value: once
            r(DMR_VALUE_ID='2', EXCEEDENCE_PCT='50', MONITORING_PERIOD_END_DATE='07/31/2026'),
            r(DMR_VALUE_ID='3', VIOLATION_CODE='D90'),                            # late report, not a reading
            r(DMR_VALUE_ID='4', MONITORING_PERIOD_END_DATE='01/31/2020'),         # older than 3 years
            r(DMR_VALUE_ID='5', EXCEEDENCE_PCT=''),                               # no exceedance %
            r(DMR_VALUE_ID='6', NPDES_ID='KY0002', PARAMETER_DESC='pH', EXCEEDENCE_PCT='5'),
        ]), today='2026-12-20')
        a = out['KY0001']
        self.assertEqual((a['exceedances'], a['months']), (2, 2))
        p = a['parameters'][0]
        self.assertEqual((p['name'], p['count'], p['max_pct'], p['last']), ('Iron, total', 2, 200, '2026-07-31'))
        self.assertEqual((p['worst']['value'], p['worst']['limit'], p['worst']['date']), ('30', '10', '2026-06-30'))
        self.assertEqual(out['KY0002']['exceedances'], 1)
        self.assertEqual(st['readings_over_limits'], 3)


if __name__ == '__main__':
    unittest.main()
