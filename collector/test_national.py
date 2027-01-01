"""Tests for the national layer: flag rules, location checks, privacy (suppressions, contact columns), publish check."""
from unittest import mock
import os as _os
_os.environ['TPC_TEST'] = '1'   # blocked-file messages in tests are expected, not GitHub errors
import json, os, shutil, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import national as N  # noqa: E402
import check_national as C  # noqa: E402

CTY = {'21095': {'fips': '21095', 'name': 'Harlan County', 'state': 'KY', 'center': [-83.22, 36.86], 'radius_km': 21.3},
       '21013': {'fips': '21013', 'name': 'Bell County', 'state': 'KY', 'center': [-83.68, 36.73], 'radius_km': 18.0}}


class Flags(unittest.TestCase):
    def test_serious_no_enforcement_is_high(self):
        f, lvl = N.silence_flags({'FAC_SNC_FLG': 'Y', 'FAC_FORMAL_ACTION_COUNT': '0', 'FAC_QTRS_WITH_NC': '2'})
        self.assertEqual(f, ['serious_no_enforcement'])
        self.assertEqual(lvl, 2)

    def test_not_inspected_only_with_problems(self):
        self.assertEqual(N.silence_flags({'FAC_DAYS_LAST_INSPECTION': '4000', 'FAC_QTRS_WITH_NC': '0'})[0], [])
        f, lvl = N.silence_flags({'FAC_DATE_LAST_INSPECTION': '01/15/2015', 'FAC_QTRS_WITH_NC': '5', 'FAC_TOTAL_PENALTIES': '100',
                                  'FAC_DATE_LAST_PENALTY': '05/01/2025', 'NPDES_FLAG': 'Y'}, today='2026-12-19')
        self.assertEqual(f, ['not_inspected'])
        self.assertEqual(lvl, 2)

    def test_repeat_violations_no_penalty(self):
        f, lvl = N.silence_flags({'FAC_QTRS_WITH_NC': '6', 'FAC_TOTAL_PENALTIES': '0', 'FAC_DAYS_LAST_INSPECTION': '30'})
        self.assertEqual((f, lvl), (['violations_no_penalty'], 1))
        self.assertEqual(N.silence_flags({'FAC_QTRS_WITH_NC': '9', 'FAC_TOTAL_PENALTIES': '0', 'FAC_DAYS_LAST_INSPECTION': '30'})[1], 2)

    # Real record, EPA ECHO exporter 2026-12: Sherman Village (NY) chlorination, FRS 110013092697.
    SHERMAN = {'FAC_QTRS_WITH_NC': '9', 'FAC_FORMAL_ACTION_COUNT': '0', 'FAC_INFORMAL_COUNT': '7', 'FAC_TOTAL_PENALTIES': '0',
               'FAC_INSPECTION_COUNT': '0', 'FAC_COMPLIANCE_STATUS': 'No Violation Identified', 'FAC_SNC_FLG': 'N',
               'FAC_3YR_COMPLIANCE_HISTORY': 'VVVVVVVVV__U', 'SDWIS_FLAG': 'Y', 'SDWA_IDS': 'NY0600373',
               'FAC_DATE_LAST_INFORMAL_ACTION': '02/11/2026', 'FAC_DATE_LAST_FORMAL_ACTION': '01/27/2017'}

    def test_sherman_village_is_not_high_priority(self):
        f, lvl = N.silence_flags(self.SHERMAN, water_health=0, today='2026-12-19')
        self.assertEqual(f, ['warnings_only'])       # state sent 7 warning letters: a response, not silence
        self.assertEqual(lvl, 1)                       # resolved now, and no health-based violations

    def test_drinking_water_only_gets_no_inspection_flag(self):
        self.assertNotIn('no_inspection_record', N.silence_flags(self.SHERMAN)[0])

    def test_no_response_at_all_still_high_while_open(self):
        r = {'FAC_QTRS_WITH_NC': '10', 'FAC_TOTAL_PENALTIES': '0', 'FAC_DATE_LAST_INSPECTION': '11/01/2026', 'NPDES_FLAG': 'Y',
             'FAC_COMPLIANCE_STATUS': 'Violation Identified'}
        self.assertEqual(N.silence_flags(r, today='2026-12-19'), (['violations_no_penalty'], 2))
        self.assertEqual(N.silence_flags({**r, 'FAC_COMPLIANCE_STATUS': 'No Violation Identified'})[1], 1)
        acted = {**r, 'FAC_FORMAL_ACTION_COUNT': '1', 'FAC_DATE_LAST_FORMAL_ACTION': '03/01/2025'}
        self.assertEqual(N.silence_flags(acted, today='2026-12-19')[0], [])   # formal action in the window is a response

    def test_response_must_fall_in_the_same_three_years(self):
        old = {'FAC_QTRS_WITH_NC': '10', 'NPDES_FLAG': 'Y', 'FAC_DAYS_LAST_INSPECTION': '30', 'FAC_DATE_LAST_INSPECTION': '11/01/2026',
               'FAC_INFORMAL_COUNT': '2', 'FAC_DATE_LAST_INFORMAL_ACTION': '06/01/2022'}
        self.assertEqual(N.silence_flags(old, today='2026-12-19')[0], ['violations_no_penalty'])
        self.assertEqual(N.silence_flags({**old, 'FAC_DATE_LAST_INFORMAL_ACTION': '06/01/2025'}, today='2026-12-19')[0], ['warnings_only'])

    def test_impossible_dates_are_unknown(self):
        self.assertIsNone(N.iso('03/04/1016'))
        self.assertIsNone(N.iso('01/01/2999'))
        r = {'FAC_QTRS_WITH_NC': '6', 'NPDES_FLAG': 'Y', 'FAC_DATE_LAST_INSPECTION': '03/04/1016', 'FAC_DAYS_LAST_INSPECTION': '369104'}
        f = N.silence_flags(r, today='2026-12-19')[0]
        self.assertNotIn('not_inspected', f); self.assertNotIn('no_inspection_record', f)

    def test_drinking_water_paperwork_only_is_lower_priority(self):
        r = {'FAC_QTRS_WITH_NC': '10', 'FAC_COMPLIANCE_STATUS': 'Violation Identified', 'SDWIS_FLAG': 'Y'}
        self.assertEqual(N.silence_flags(r, water_health=0)[1], 1)
        self.assertEqual(N.silence_flags(r, water_health=2)[1], 2)

    def test_flag_codes_have_labels(self):
        for codes in (['serious_no_enforcement'], ['violations_no_penalty'], ['warnings_only'], ['not_inspected'], ['no_inspection_record']):
            for c in codes:
                self.assertIn(c, N.FLAG_LABELS)


class Location(unittest.TestCase):
    def test_real_outlines(self):
        """An L-shaped county beside a small one, with open water to the east."""
        def f(i, *pts):
            return {'properties': {'PWSID': i}, 'geometry': {'type': 'Polygon', 'coordinates': [[list(p) for p in pts + pts[:1]]]}}
        big, small = '99001', '99003'
        cty = {big: {'fips': big, 'center': [-90.9, 40.5], 'radius_km': 30}, small: {'fips': small, 'center': [-90.3, 40.6], 'radius_km': 20}}
        shp = N.Shapes(N.Areas([f(big, (-91, 40), (-91, 41), (-90.8, 41), (-90.8, 40.2), (-89, 40.2), (-89, 40)), f(small, (-90.8, 40.2), (-90.8, 41), (-90, 41), (-90, 40.2))]))
        with mock.patch.object(N, 'SHAPES', shp), mock.patch.dict(N._BY_STATE, {}, clear=True):
            ok = lambda i, x, y: N.loc_ok(cty[i], (x, y))  # noqa: E731
            self.assertEqual(ok(big, -89.1, 40.1), 1)             # the far end of the L: 150 km from the centre, but inside
            self.assertEqual(ok(big, -90.3, 40.6), 0)             # deep in the other county, though only 50 km from the centre
            self.assertEqual(ok(big, -90.75, 40.6), 1)            # 4 km over the line
            self.assertEqual(ok(big, -88.7, 40.1), 1)             # 25 km out over water
            self.assertEqual(ok(big, -88.5, 40.1), 0)             # 42 km out
            self.assertEqual(N.nearest(cty, '99', (-90.2, 40.1)), big)       # nearer the small county's centre, inside the big one
            self.assertAlmostEqual(shp.km_outside(big, (-91.1, 40.5)), 8.46, 1)
            self.assertEqual(shp.km_outside(big, (-90.9, 40.9)), 0)
        self.assertEqual(N.loc_ok(cty[big], (-89.1, 40.1)), 0)                # without outlines: the old circle

    def test_loc_ok(self):
        self.assertEqual(N.loc_ok(CTY['21095'], (-83.3, 36.9)), 1)
        self.assertEqual(N.loc_ok(CTY['21095'], (-90.0, 40.0)), 0)
        self.assertEqual(N.loc_ok(CTY['21095'], None), 0)

    def test_nearest_only_within_state_and_distance(self):
        N._BY_STATE.clear()
        self.assertEqual(N.nearest(CTY, '21', (-83.66, 36.75)), '21013')
        self.assertIsNone(N.nearest(CTY, '21', (-100.0, 45.0)))
        self.assertIsNone(N.nearest(CTY, '47', (-83.66, 36.75)))
        N._BY_STATE.clear()

    def test_msha_positive_longitude_flipped(self):
        self.assertEqual(N.lonlat('36.8', '83.2', flip=True), (-83.2, 36.8))
        self.assertIsNone(N.lonlat('36.8', '83.2'))

    def test_county_key_ignores_words(self):
        self.assertEqual(N.county_key('LA', 'St. Bernard Parish'), N.county_key('LA', 'SAINT BERNARD'))


class Privacy(unittest.TestCase):
    def test_no_contact_columns(self):
        for cols in (N.FAC_COLS, N.MINE_COLS, N.TRI_COLS, N.WATER_COLS):
            self.assertFalse([c for c in cols if C.FORBIDDEN_COLS.search(c)], cols)
        self.assertFalse([c for c in N.SDWA_SYSTEM_FIELDS if C.FORBIDDEN_COLS.search(c)])
        self.assertNotIn('sdwa', N.PUBLISHED_RAW)

    def test_suppression_record_and_field(self):
        mine = ['4401234', 'Test Mine', -83.2, 36.8] + [None] * (len(N.MINE_COLS) - 4)
        fac = ['110000000001', 'Plant', -83.2, 36.8] + [None] * (len(N.FAC_COLS) - 4)
        d = {'fac': [fac], 'mines': [mine], 'tri': [], 'water': []}
        items = [{'id': 'P-9001', 'status': 'temporary', 'scope': 'record', 'match': {'file': 'county.json', 'key': 'id', 'value': '4401234'}},
                 {'id': 'P-9002', 'status': 'confirmed', 'scope': 'field', 'fields': ['name'], 'match': {'file': '*', 'key': 'frs', 'value': '110000000001'}}]
        counts = {}
        N.suppress(d, items, counts)
        self.assertEqual(d['mines'], [])
        self.assertIsNone(d['fac'][0][1])
        self.assertEqual(counts, {'P-9001': 1, 'P-9002': 1})


class Penalties(unittest.TestCase):
    def test_shared_action_counted_once(self):
        def site(frs, pen, date):
            r = [None] * len(N.FAC_COLS)
            r[0], r[10], r[12] = frs, pen, date
            return r
        listed = [site('1', 4150000, '2023-05-01'), site('2', 4150000, '2023-05-01'), site('3', 4150000, '2023-05-01'),
                  site('4', 105000, '2022-01-01'), site('5', 500, None), site('6', 500, None), site('7', 0, None)]
        self.assertEqual(N.shared_once(listed), 4150000 + 105000 + 500 + 500)


class People(unittest.TestCase):
    def test_individual_names(self):
        self.assertTrue(N.is_person('Boone Harold-Dennis & Harold Jr', 'COMPANY'))
        self.assertTrue(N.is_person('Acme Mining LLC', 'PERSON'))
        self.assertFalse(N.is_person('Kanawha Eagle Mining, LLC', 'COMPANY'))
        self.assertFalse(N.is_person('Sev.en Global Investments a.s.'))


class Clean(unittest.TestCase):
    def test_contact_in_names_withheld(self):
        self.assertEqual(N.clean('someone@example.com', 'BLANK'), 'BLANK')
        self.assertEqual(N.clean('Acme Sand LLC 606-555-1234'), 'Acme Sand LLC [number withheld]')
        self.assertEqual(N.clean('Acme Plant'), 'Acme Plant')
        self.assertIsNone(N.clean(''))
        for s in ('a@b.co', 'X 606-555-1234', 'Parcel 123-456-7890-0001'):
            v = N.clean(s, 'BLANK')
            self.assertFalse(C.EMAIL.search(v) or C.PHONE.search(v), v)


class PublishCheck(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.d, 'c'))
        self.meta = {'cols': {'fac': N.FAC_COLS, 'mines': N.MINE_COLS, 'tri': N.TRI_COLS, 'water': N.WATER_COLS},
                     'stats': {'epa': {'listed': 1000}, 'mines': {'mines': 10}, 'tri': {'facilities': 5}, 'water': {'placed': 5}}}
        json.dump(self.meta, open(os.path.join(self.d, 'meta.json'), 'w'))
        rows = [[f'{i:05d}', 'X', 'KY', -83, 37, 10, 0, 0, 0, 0, 0] for i in range(3001)]
        json.dump({'cols': [], 'rows': rows}, open(os.path.join(self.d, 'counties.json'), 'w'))
        json.dump({'cols': [], 'rows': []}, open(os.path.join(self.d, 'search.json'), 'w'))
        for r in rows:
            self.county(r[0], [])

    def county(self, f, fac):
        json.dump({'fac': fac, 'mines': [], 'tri': [], 'water': []}, open(os.path.join(self.d, 'c', f + '.json'), 'w'))

    def tearDown(self):
        shutil.rmtree(self.d)

    def row(self, name='Plant', date='2020-01-01'):
        r = [None] * len(N.FAC_COLS)
        r[0], r[1], r[2], r[3], r[11] = '1', name, -83.0, 37.0, date
        return r

    def test_clean_passes(self):
        self.county('00001', [self.row()])
        self.assertEqual(C.check(self.d, today='2026-12-19'), [])

    def test_email_phone_future_blocked(self):
        self.county('00001', [self.row('call jane@example.com')])
        self.county('00002', [self.row('Plant 606-555-1234')])
        self.county('00003', [self.row(date='2099-01-01')])
        probs = ' '.join(C.check(self.d, today='2026-12-19'))
        for word in ('email', 'phone', 'future'):
            self.assertIn(word, probs)

    def test_permit_end_dates_may_lie_ahead_but_not_absurdly(self):
        i, r, bad = N.FAC_COLS.index('permits'), self.row(), self.row()
        r[i], bad[i] = [['KY1', 'EFF', '2026-01-01', '2030-12-31']], [['KY1', 'EFF', None, '2999-01-01']]
        self.county('00001', [r])
        self.assertEqual(C.check(self.d, today='2026-12-19'), [])
        self.county('00001', [bad])
        self.assertTrue(any('permits' in p for p in C.check(self.d, today='2026-12-19')))

    def test_big_drop_blocked(self):
        prev = {'stats': {'epa': {'listed': 2000}}}
        self.assertTrue(any('dropped' in p for p in C.check(self.d, prev, today='2026-12-19')))

    def test_new_year(self):
        """Labor charges and recalls on Jan 1, 2027: the oldest year left the window."""
        labor, recall = {'first': '2021', 'as_of': '2026-12-23'}, {'first': '2016', 'as_of': '2026-12-03'}
        self.assertLess(1 - 77686 / 89867, C.drop_limit(labor, dict(labor, first='2022')))
        self.assertLess(1 - 17703 / 20022, C.drop_limit(recall, dict(recall, first='2017')))
        self.assertLess(C.drop_limit(labor, dict(labor, first='2022')), .28)          # a real loss still stops it
        self.assertEqual(C.drop_limit(labor, dict(labor, first='2025')), C.drop_limit(labor, dict(labor, first='2022')))
        for a, b in ((labor, labor), ({}, labor), (labor, {}), ({'first': '2023q3', 'as_of': '2026-09-30'},) * 2):
            self.assertEqual(C.drop_limit(a, b), C.DROP_LIMIT)

    def test_contact_column_blocked(self):
        self.meta['cols']['water'] = N.WATER_COLS + ['admin_name']
        json.dump(self.meta, open(os.path.join(self.d, 'meta.json'), 'w'))
        self.assertTrue(any('person-contact' in p for p in C.check(self.d, today='2026-12-19')))


if __name__ == '__main__':
    unittest.main()
