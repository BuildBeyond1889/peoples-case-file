"""Tests: raw Kentucky SOS profile and officer pages never reach a public archive asset.

    python -m unittest collector/test_public_archive.py

Builds a real archive the same way .github/workflows/build.yml does (tar -czf of archive/) and inspects
the finished .tar.gz, not just the code path. Uses made-up page bytes only.
"""
import os as _os
_os.environ['TPC_TEST'] = '1'   # blocked-file messages in tests are expected, not GitHub errors
import hashlib
import json
import os
import sys
import tarfile
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collect                 # noqa: E402
import check_public_archive as chk   # noqa: E402

PROFILE = b'<html><form action="https://sosbes.sos.ky.gov/BusSearchNProfile/Profile.aspx?ctr=1"><div class="grid-label">Principal Office</div></form></html>'
OFFICER = b'<html><form action="https://sosbes.sos.ky.gov/BusSearchNProfile/Profile.aspx?ctr=1">Initial Officers<table><tr><td>Incorporator</td><td>X</td></tr></table></form></html>'
OTHER = b'MINE_ID|OPERATOR\n1|Example Co\n'


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self._archive = collect.ARCHIVE
        collect.ARCHIVE = os.path.join(self.root, 'archive')

    def tearDown(self):
        collect.ARCHIVE = self._archive
        self.tmp.cleanup()

    def tarball(self):
        """Same layout as build.yml: tar -czf FILE archive (paths start with archive/)."""
        path = os.path.join(self.root, 'raw-test.tar.gz')
        with tarfile.open(path, 'w:gz') as t:
            t.add(collect.ARCHIVE, arcname='archive')
        return path

    def names(self, tar):
        with tarfile.open(tar) as t:
            return [m.name for m in t if m.isfile()]


class CollectorWithholdsKySos(Base):
    def collect_like_a_run(self):
        collect.archive('ky-sos', 'profile-123.html', 'https://sosbes.sos.ky.gov/BusSearchNProfile/Profile.aspx?ctr=123', PROFILE)
        collect.archive('ky-sos', 'profile-123-BtnInitial.html', 'https://sosbes.sos.ky.gov/... (pressed Initial Officers)', OFFICER)
        collect.archive('ky-sos', 'profile-123-BtnCurrent.html', 'https://sosbes.sos.ky.gov/... (pressed Current Officers)', OFFICER + b' ')
        collect.archive('msha', 'Mines.zip', 'https://arlweb.msha.gov/Mines.zip', OTHER)

    def test_final_archive_has_no_profile_or_officer_pages(self):
        self.collect_like_a_run()
        tar = self.tarball()
        names = self.names(tar)
        self.assertFalse([n for n in names if n.endswith('.html') and 'ky-sos' in n], names)
        self.assertEqual(chk.check_tar(tar), [])
        self.assertIn(f'archive/msha/{collect.TODAY}/Mines.zip', names)   # unrelated sources unaffected

    def test_hashes_are_still_recorded(self):
        self.collect_like_a_run()
        man = json.load(open(os.path.join(collect.ARCHIVE, 'ky-sos', collect.TODAY, 'manifest.json')))
        self.assertEqual({m['file'] for m in man}, {'profile-123.html', 'profile-123-BtnInitial.html', 'profile-123-BtnCurrent.html'})
        self.assertTrue(all(m.get('withheld') for m in man))
        self.assertEqual(man[0]['sha256'], hashlib.sha256(PROFILE).hexdigest())
        idx = collect.archive_index()
        ky = [f for f in idx['files'] if f['source'] == 'ky-sos']
        self.assertEqual(len(ky), 3)
        self.assertTrue(all(f['withheld'] and not f['path'].startswith('archive/') for f in ky))
        self.assertTrue(any(f['path'].startswith('archive/msha/') for f in idx['files']))

    def test_return_value(self):
        self.assertIsNone(collect.archive('ky-sos', 'profile-9.html', 'u', PROFILE))
        self.assertTrue(os.path.exists(collect.archive('msha', 'x.zip', 'u', OTHER)))


class GuardCatchesLeaks(Base):
    """If a page reaches archive/ by any route, the guard must block the upload."""
    def put(self, rel, body):
        p = os.path.join(collect.ARCHIVE, *rel.split('/'))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(body)

    def assertBlocked(self, rel, body):
        self.put('msha/2026-01-01/Mines.zip', OTHER)
        self.put(rel, body)
        tar = self.tarball()
        found = chk.check_tar(tar)
        self.assertEqual([p for p, _ in found], ['archive/' + rel])
        self.assertEqual(chk.main([tar]), 1)
        self.assertEqual(len(chk.check_dir(collect.ARCHIVE)), 1)

    def test_profile_page(self):
        self.assertBlocked('ky-sos/2026-01-01/profile-123.html', PROFILE)

    def test_officer_page(self):
        self.assertBlocked('ky-sos/2026-01-01/profile-123-BtnInitial.html', OFFICER)

    def test_page_under_other_source_and_name(self):
        self.assertBlocked('misc/2026-01-01/page.htm', OFFICER)

    def test_page_renamed_without_markers(self):
        self.assertBlocked('misc/2026-01-01/profile-77-BtnCurrent.html', b'<html>no markers</html>')

    def test_clean_archive_passes(self):
        self.put('msha/2026-01-01/Mines.zip', OTHER)
        self.put('ky-sos/2026-01-01/manifest.json', b'[]')
        self.assertEqual(chk.main([self.tarball()]), 0)


# Made-up EPA rows with the same field names as the real contact files (no real values).
SDWIS_WS = b'[{"pwsid":"XX0000001","pws_name":"EXAMPLE WATER","admin_name":"X","email_addr":"x@example.invalid","phone_number":"0"}]'
TRI_FAC = b'[{"tri_facility_id":"00000XMPLC1ROAD","facility_name":"EXAMPLE CO","asgn_public_contact":"X","asgn_public_contact_email":"x@example.invalid"}]'
SDWIS_GEO = b'[{"pwsid":"XX0000001","county_served":"EXAMPLE","zip_code_served":"00000"}]'


class CollectorWithholdsEpaContacts(Base):
    """EPA contact correction, 2026-11-29: raw files with named water-system / TRI contacts are SHA-256 only."""
    def collect_like_a_run(self):
        collect.archive('echo-sdwa', 'SDWA_latest_downloads.zip', 'https://echo.epa.gov/files/echodownloads/SDWA_latest_downloads.zip', b'PK zip')
        collect.archive('envirofacts', 'sdwis-ws-XX0000001.json', 'u', SDWIS_WS)
        collect.archive('envirofacts', 'sdwis-city-harlan-ky-HARLAN.json', 'u', SDWIS_WS)
        collect.archive('envirofacts', 'tri-harlan-ky.json', 'u', TRI_FAC)
        collect.archive('envirofacts', 'sdwis-geo-harlan-ky.json', 'u', SDWIS_GEO)
        collect.archive('envirofacts', 'sdwis-viol-XX0000001.json', 'u', b'[]')

    def test_contact_files_withheld_others_kept(self):
        self.collect_like_a_run()
        tar = self.tarball()
        names = self.names(tar)
        d = f'archive/envirofacts/{collect.TODAY}/'
        self.assertIn(d + 'sdwis-geo-harlan-ky.json', names)
        self.assertIn(d + 'sdwis-viol-XX0000001.json', names)
        for bad in ('sdwis-ws-', 'sdwis-city-', 'tri-', 'SDWA_latest'):
            self.assertFalse([n for n in names if bad in n], names)
        self.assertEqual(chk.check_tar(tar), [])
        man = json.load(open(os.path.join(collect.ARCHIVE, 'envirofacts', collect.TODAY, 'manifest.json')))
        held = {m['file'] for m in man if m.get('withheld')}
        self.assertEqual(held, {'sdwis-ws-XX0000001.json', 'sdwis-city-harlan-ky-HARLAN.json', 'tri-harlan-ky.json'})
        self.assertEqual(len(man), 5)

    def test_guard_blocks_contact_files_by_path_and_content(self):
        g = GuardCatchesLeaks('test_clean_archive_passes')
        g.setUp()
        try:
            g.assertBlocked('envirofacts/2026-01-01/sdwis-ws-XX0000001.json', b'[]')        # by path
            g.tearDown(); g.setUp()
            g.assertBlocked('echo-sdwa/2026-01-01/SDWA_latest_downloads.zip', b'PK')         # by path
            g.tearDown(); g.setUp()
            g.assertBlocked('misc/2026-01-01/renamed.json', TRI_FAC)                          # by content
            g.tearDown(); g.setUp()
            g.assertBlocked('misc/2026-01-01/renamed2.json', SDWIS_WS)
        finally:
            g.tearDown()


if __name__ == '__main__':
    unittest.main()
