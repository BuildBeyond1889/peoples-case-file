import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_owners, families, osha_companies as OC, pipelines as P  # noqa: E402

FIND = lambda st, c, lon, lat: '21095' if c else None


def report(n, **x):
    return dict({'REPORT_NUMBER': str(n), 'OPERATOR_ID': '7', 'NAME': 'ACME PIPE LINE LLC', 'LOCAL_DATETIME': '2015-03-04 10:00:00', 'SIGNIFICANT': 'YES', 'FATAL': '1', 'INJURE': '2', 'TOTAL_COST': '1500.4', 'IGNITE_IND': 'YES',
                 'EXPLODE_IND': 'NO', 'NUM_PUB_EVACUATED': '', 'MAP_EIGHT_CAUSE': 'EXCAVATION DAMAGE', 'PREPARER_NAME': 'Jane Doe', 'PREPARER_EMAIL': 'jane@example.com'}, **x)


LIQUID = dict(ONSHORE_STATE_ABBREVIATION='KY', ONSHORE_COUNTY_NAME='HARLAN', ONSHORE_CITY_NAME='LYNCH, KY', COMMODITY_RELEASED_TYPE='CRUDE OIL', UNINTENTIONAL_RELEASE_BBLS='12.5', RECOVERED_BBLS='2', WATER_CONTAM_IND='YES')
HOME = dict(LOCATION_STATE_ABBREVIATION='KY', LOCATION_COUNTY_NAME='HARLAN', LOCATION_CITY_NAME='LYNCH', LOCATION_STREET_ADDRESS='1 MAIN ST', LOCATION_LATITUDE='36.1', LOCATION_LONGITUDE='-83.1', COMMODITY_RELEASED_TYPE='NATURAL GAS', UNINTENTIONAL_RELEASE='100')


def case(n, **x):
    return dict({'CPF_Number': n, 'Operator_ID': '7', 'Operator_Name': 'ACME PIPE LINE LLC', 'Case_Type': 'Notice of Probable Violation', 'Opened_Date': '3/4/12', 'Proposed_Penalties': '900', 'Assessed_Penalties': '500', 'Case_Status': 'CLOSED', 'Region_Withdrawn_Date': ''}, **x)


def inc():
    rows = [P.incident(report(1, **LIQUID), 'L', FIND), P.incident(report(2, **HOME), 'G', FIND), P.incident(report(3, NAME='John Smith', **HOME), 'G', FIND),
            P.incident(report(4, ONSHORE_STATE_ABBREVIATION='', OFFSHORE_STATE_ABBREVIATION='', COMMODITY_RELEASED_TYPE='CRUDE OIL', UNINTENTIONAL_RELEASE_BBLS='1'), 'L', FIND)]
    return {'rows': rows, 'states': {'7': 'KY TN'}, 'systems': [['7', 'ACME PIPE LINE LLC', 'TN', 40, 900]]}


class Pipelines(unittest.TestCase):
    def test_trimmed_row(self):
        a, b, c, d = (dict(zip(P.INC, r)) for r in inc()['rows'])
        self.assertEqual((a['date'], a['fips'], a['city'], a['fluid'], a['amt'], a['rec'], a['killed'], a['hurt'], a['cost'], a['fire'], a['cause'], a['water']), ('2015-03-04', '21095', 'Lynch', 'crude', 12.5, 2, 1, 2, 1500, 1, 'X', 1))
        self.assertIsNone(b['city'])                          # a gas line to homes: the place can be someone's house
        self.assertIsNone(c['name'])
        self.assertEqual((d['fips'], d['state']), (None, ''))
        self.assertFalse(any(isinstance(v, str) and ('MAIN' in v or 'Jane' in v or '36.1' in v or '@' in v) for r in inc()['rows'] for v in r))

    def test_build(self):
        listed, out, counts, st = P.build(inc(), [case('1'), case('2', Region_Withdrawn_Date='1/1/13'), case('3', Case_Type='Warning Letter', Assessed_Penalties='', Proposed_Penalties='', Operator_ID='9'), case('4', Operator_Name='John Smith')])
        c, rows = counts['21095'], [dict(zip(P.ALL_COLS, r)) for r in out]
        self.assertEqual((c['pipe_total'], c['pipe_bbl'], c['pipe_killed'], c['pipe_private'], c['pipe_liquid']), (3, 12.5, 3, 1, 1))
        self.assertEqual((st['cases'], st['cases_withdrawn'], st['case_names_withheld'], st['cases_no_state'], st['no_county']), (3, 1, 1, 1, 1))
        got = {r['id']: r for r in rows}
        self.assertEqual(set(got), {'1', '2', '3', '4', 'gas-7-TN'})
        self.assertNotIn('John Smith', str(out) + str(listed))

    def test_case_goes_to_the_page_in_a_state_it_reports_from(self):
        _, out, _, _ = P.build({'rows': [], 'states': {'7': 'KY TN', '8': 'OH'}, 'systems': []}, [case('A'), case('B', Operator_ID='8'), case('C', Operator_ID='9')])
        who = lambda nm, sts: {'o-1'} if 'KY' in sts else ()
        left = {'rows': [], 'at': {}}
        got = families.osha_link((dict(zip(P.ALL_COLS, r)) for r in out), who, {}, set(), left, 'pipe')
        self.assertEqual([r['id'] for r in got['o-1']], ['A'])
        self.assertEqual(sorted(r['id'] for _, _, r in left['rows']), ['B', 'C'])           # another state, or none known: never joined
        pages = OC.gather(pipe=left['rows'])
        self.assertEqual([p['states'] for p in pages.values()], [{'OH'}])

    def test_totals_and_order(self):
        _, out, _, _ = P.build(inc(), [case('9')])
        v = families.labor_sort([dict(zip(P.ALL_COLS, r)) for r in out], 'pipe')
        b = families.osha_block(v, 100, 'pipe')
        self.assertEqual((v[0]['what'], b['spills'], b['cases'], b['fine'], b['miles'], b['bbl'], b['killed']), ('S', 3, 1, 500, 40, 13.5, 3))

    def test_names(self):
        for x in ('CHARLOTTESVILLE, CITY OF', 'DIXIE PIPELINE', 'HAWAII GAS', 'Colonial Pipeline Co'):
            self.assertTrue(P.may_show(x), x)
        for x in ('John Smith', 'JAMES BROWN GAS', 'MARY JONES PROPANE'):
            self.assertIsNone(P.named(x), x)
        self.assertFalse(epa_owners.pipe_name('Robert Hill Oil'))

    def test_dates(self):
        self.assertEqual([P.day(x) for x in ('2010-01-03 05:00:00', '12/9/02', '7/4/2024 1:00', '40181.5', '')], ['2010-01-03', '2002-12-09', '2024-07-04', '2010-01-03', ''])


if __name__ == '__main__':
    unittest.main()
