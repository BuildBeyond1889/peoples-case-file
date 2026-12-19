"""D9 source holds: MiEnviro (HOLD-MI-mienviro-2026-11-29) cannot be contacted or reach any public output."""
import os as _os
_os.environ['TPC_TEST'] = '1'   # blocked-file messages in tests are expected, not GitHub errors
import copy
import json
import os
import shutil
import sys
import tempfile
import unittest
import urllib.request
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_public_archive  # noqa: E402
import privacy  # noqa: E402
import source_holds  # noqa: E402

MI_URL = 'https://mienviro.michigan.gov/ncore/ss/publicnoticeslist?includeMetadataInResponse=false'

SAMPLE_COMMENTS = {
    'as_of': '2026-11-29',
    'areas': {
        'harlan-ky': {'label': 'Harlan County, KY', 'source': {'name': 'Kentucky DEP eSearch', 'url': 'https://dep.gateway.ky.gov/eSearch/'},
                      'items': [{'id': 'KY-1', 'name': 'Example Coal LLC', 'url': 'https://dep.gateway.ky.gov/eSearch/agencydetails?agencyid=1'}]},
        'flint-mi': {'label': 'Genesee County, MI (Flint)',
                     'source': {'name': 'Michigan EGLE, MiEnviro Portal public notices', 'url': 'https://mienviro.michigan.gov/ncore/external/publicnotice/search'},
                     'items': [{'id': 'MI-9', 'name': 'Example notice', 'url': 'https://mienviro.michigan.gov/ncore/external/publicnotice/info/9/details'}]},
    },
}
SAMPLE_ARCHIVE = {'files': [
    {'source': 'mi-mienviro', 'file': 'notices-flint-mi.json', 'url': MI_URL, 'path': 'archive/mi-mienviro/2026-11-29/notices-flint-mi.json'},
    {'source': 'echo', 'file': 'flint-mi-query.json', 'url': 'https://echodata.epa.gov/echo/x', 'path': 'archive/echo/2026-11-29/flint-mi-query.json'},
]}
OTHER_MI = {'type': 'FeatureCollection', 'features': [
    {'properties': {'name': 'Example Plant', 'state': 'MI', 'url': 'https://echo.epa.gov/detailed-facility-report?fid=1'}}]}


class RealHoldsFile(unittest.TestCase):
    def test_mienviro_hold_active(self):
        h = source_holds.hold_for_source('mi-mienviro')
        self.assertIsNotNone(h, 'site/records/source-holds.json must hold mi-mienviro')
        self.assertIn('mienviro.michigan.gov', h['hosts'])
        self.assertTrue(h['public_note'])
        self.assertFalse(source_holds._mentions(h['public_note'], [h]), 'public note must not contain the held host')

    def test_other_sources_not_held(self):
        for s in ('echo', 'msha', 'ky-esearch', 'envirofacts', 'epa-tri-basic', 'water-service-areas'):
            self.assertIsNone(source_holds.archive_reason(s), s)


class NetworkGuard(unittest.TestCase):
    def test_request_to_held_host_is_never_sent(self):
        holds = source_holds.load()
        opener = urllib.request.build_opener(source_holds._Guard(holds))
        sent = []

        class Spy(urllib.request.HTTPSHandler):
            def https_open(self, req):
                sent.append(req.full_url)
                raise AssertionError('request reached the network layer')
        opener.add_handler(Spy())
        with self.assertRaises(source_holds.HeldSourceError):
            opener.open(MI_URL, timeout=5)
        self.assertEqual(sent, [])

    def test_other_hosts_pass_the_guard(self):
        g = source_holds._Guard(source_holds.load())
        for u in ('https://echodata.epa.gov/echo/x', 'https://www.michigan.gov/egle', 'https://data.epa.gov/efservice/x'):
            req = urllib.request.Request(u)
            self.assertIs(g._check(req), req)


class Collector(unittest.TestCase):
    def setUp(self):
        import collect
        self.collect = collect
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_archive_keeps_no_bytes(self):
        with mock.patch.object(self.collect, 'ARCHIVE', self.tmp):
            out = self.collect.archive('mi-mienviro', 'notices-flint-mi.json', MI_URL, b'{"x": 1}')
        self.assertIsNone(out)
        d = os.path.join(self.tmp, 'mi-mienviro', self.collect.TODAY)
        self.assertEqual(sorted(os.listdir(d)), ['manifest.json'])
        self.assertIn('withheld', json.load(open(os.path.join(d, 'manifest.json')))[0])

    def test_comments_does_not_contact_mienviro(self):
        calls = []

        def fake_fetch(url, *a, **k):
            calls.append(url)
            raise AssertionError('fetch called')
        with mock.patch.object(self.collect, 'fetch', fake_fetch), \
                mock.patch.object(self.collect.urllib.request, 'urlopen', side_effect=OSError('offline test')), \
                mock.patch.object(self.collect, 'ARCHIVE', self.tmp):
            out = self.collect.comments([], [])
        self.assertEqual([u for u in calls if 'mienviro' in u], [])
        mi = out['areas']['flint-mi']
        self.assertEqual(mi['items'], [])
        self.assertIsNone(mi['source'])
        self.assertEqual(mi['hold']['id'], 'HOLD-MI-mienviro-2026-11-29')
        self.assertEqual(source_holds.problems(out), [])


class PublicData(unittest.TestCase):
    def test_scrub_comments_and_archive_index(self):
        c = copy.deepcopy(SAMPLE_COMMENTS)
        self.assertTrue(source_holds.problems(c))
        source_holds.scrub_file(c)
        self.assertEqual(source_holds.problems(c), [])
        self.assertEqual(c['areas']['flint-mi']['items'], [])
        self.assertIn('hold', c['areas']['flint-mi'])
        self.assertEqual(c['areas']['harlan-ky'], SAMPLE_COMMENTS['areas']['harlan-ky'])   # Kentucky untouched
        a = copy.deepcopy(SAMPLE_ARCHIVE)
        source_holds.scrub_file(a)
        self.assertEqual([f['source'] for f in a['files']], ['echo'])

    def test_other_michigan_data_untouched(self):
        d = copy.deepcopy(OTHER_MI)
        self.assertEqual(source_holds.scrub_file(d), 0)
        self.assertEqual(d, OTHER_MI)

    def test_build_apply_then_check(self):
        tmp = tempfile.mkdtemp()
        try:
            for name, data in (('comments.json', SAMPLE_COMMENTS), ('archive.json', SAMPLE_ARCHIVE), ('epa.geojson', OTHER_MI)):
                json.dump(data, open(os.path.join(tmp, name), 'w'))
            self.assertTrue(privacy.check_dirs([tmp], items=[]), 'check must fail before apply')
            privacy.apply_dirs([tmp], items=[], log=lambda *a: None)
            self.assertEqual(privacy.check_dirs([tmp], items=[]), [])
            self.assertEqual(json.load(open(os.path.join(tmp, 'epa.geojson'))), OTHER_MI)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class ReleaseArchive(unittest.TestCase):
    def test_raw_mienviro_files_blocked(self):
        self.assertTrue(check_public_archive.problem('archive/mi-mienviro/2026-12-01/notices-flint-mi.json', lambda: b'{}'))
        self.assertTrue(check_public_archive.problem('archive/other/2026-12-01/x.json', lambda: b'{"u": "https://mienviro.michigan.gov/a"}'))

    def test_other_files_allowed(self):
        self.assertIsNone(check_public_archive.problem('archive/echo/2026-12-01/flint-mi-query.json', lambda: b'{"state": "MI"}'))
        self.assertIsNone(check_public_archive.problem('archive/mi-mienviro/2026-12-01/manifest.json', lambda: b'[]'))


if __name__ == '__main__':
    unittest.main()
