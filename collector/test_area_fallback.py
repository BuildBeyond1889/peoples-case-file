"""When EPA refuses a pilot area and nothing is published to keep, its sites come from the national county file."""
import os
import unittest

os.environ['TPC_TEST'] = '1'
import collect  # noqa: E402

COLS = ['frs', 'name', 'lon', 'lat', 'programs', 'qtrs_nc', 'formal_5y', 'penalties_5y', 'last_inspection',
        'last_formal', 'snc', 'naics', 'informal_5y', 'status', 'history', 'last_informal', 'last_penalty']


def nat(*rows):
    return {'as_of': '2026-12-19', '_cols': COLS, 'fac': [[r.get(c) for c in COLS] for r in rows]}


BASE = {'frs': '1', 'name': 'A', 'lon': -83.7, 'lat': 43.0, 'programs': 'A', 'qtrs_nc': 9, 'formal_5y': 0,
        'penalties_5y': 0, 'last_inspection': '2024-01-05', 'snc': 0, 'informal_5y': 0, 'status': 'Violation',
        'history': 'VVVVVVVVV___'}


class AreaFallback(unittest.TestCase):
    def run_one(self, **kw):
        rep = {}
        fe = collect.national_area_facilities(rep, 'flint-mi', collect.AREAS['flint-mi']['bbox'], nat({**BASE, **kw}))
        collect.rank_flags(fe)
        return fe, rep

    def test_flags_and_level_match_rules(self):
        fe, rep = self.run_one()
        p = fe[0]['properties']
        self.assertEqual([f['code'] for f in p['flags']], ['violations_no_penalty'])
        self.assertEqual(p['severity'], 'high')
        self.assertEqual(p['source'], 'EPA ECHO Exporter (national file)')
        self.assertEqual(p['as_of'], '2026-12-19')
        self.assertEqual(rep['echo_fallback']['flint-mi']['national_file_facilities'], 1)

    def test_fresh_national_first_closed_kept(self):
        bb = collect.AREAS['flint-mi']['bbox']
        old = lambda frs: {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [-83.7, 43.0]},
                           'properties': {'ids': {'frs': frs}, 'as_of': '2026-12-01'}}
        orig = collect.live_facilities_fallback
        try:
            collect.live_facilities_fallback = lambda rep, a, b: [old('1'), old('closed-clean')]
            rep = {}
            fresh, kept = collect.area_fallback(rep, 'flint-mi', bb, nat(BASE))
            self.assertEqual([f['properties']['ids']['frs'] for f in fresh], ['1'])          # fresh copy wins
            self.assertEqual([f['properties']['ids']['frs'] for f in kept], ['closed-clean'])
            self.assertEqual(rep['echo_fallback']['flint-mi']['kept_closed_from_published'], 1)
            fresh, kept = collect.area_fallback({}, 'flint-mi', bb, {'as_of': 'x', '_cols': COLS, 'fac': []})
            self.assertEqual((fresh, len(kept)), ([], 2))                                     # no national file: keep all
        finally:
            collect.live_facilities_fallback = orig

    def test_recent_warning_letter_is_warnings_only(self):
        fe, _ = self.run_one(informal_5y=2, last_informal=collect.TODAY)
        self.assertEqual([f['code'] for f in fe[0]['properties']['flags']], ['warnings_only'])

    def test_old_formal_action_does_not_count(self):
        fe, _ = self.run_one(formal_5y=1, last_formal='2021-01-01')
        self.assertIn('violations_no_penalty', [f['code'] for f in fe[0]['properties']['flags']])

    def test_outside_area_and_old_inspection(self):
        fe, _ = self.run_one(lon=-90.0)
        self.assertEqual(fe, [])
        fe, _ = self.run_one(last_inspection='2015-03-01')
        self.assertIn('not_inspected', [f['code'] for f in fe[0]['properties']['flags']])


class EmptyAnswer(unittest.TestCase):
    """EPA sometimes answers 200 with no facilities; that must count as a failure so the fallback runs."""
    def test_empty_answer_raises(self):
        import json
        answers = iter([json.dumps({'Results': {'QueryID': '7'}}), json.dumps({'Results': {'Facilities': []}})])
        old_fetch, old_archive, old_cols = collect.fetch, collect.archive, collect.echo_columns
        collect.fetch = lambda url, params=None, **k: (url, next(answers).encode())
        collect.archive = lambda *a, **k: None
        collect.echo_columns = lambda: ''
        try:
            with self.assertRaises(RuntimeError):
                collect.echo_facilities('flint-mi', collect.AREAS['flint-mi']['bbox'])
        finally:
            collect.fetch, collect.archive, collect.echo_columns = old_fetch, old_archive, old_cols


if __name__ == '__main__':
    unittest.main()
