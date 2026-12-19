"""Tests for D2 (registered agents) and D6 (privacy suppressions) across every public output path.

    python -m unittest discover -s collector -p 'test_*.py'

All names, numbers and addresses below are made up.
"""
import os as _os
_os.environ['TPC_TEST'] = '1'   # blocked-file messages in tests are expected, not GitHub errors
import json
import os
import shutil
import sys
import tarfile
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import privacy as P                    # noqa: E402
import collect                         # noqa: E402
import check_public_archive as chk     # noqa: E402
import redact_release_asset as red     # noqa: E402

PERSON = 'JANE Q EXAMPLE'
HOME = '12 FAKE HOLLOW RD'


def rec(org, agent, **kw):
    return {'org_number': org, 'legal_name': f'EXAMPLE COAL {org} LLC', 'type': 'KLC - Kentucky Limited Liability Company',
            'status': 'A - Active', 'standing': 'G - Good', 'home_state': 'KY', 'office_city': 'HARLAN, KY',
            'agent': agent, 'agent_is_state': 'SECRETARY OF STATE' in (agent or '').upper(),
            'url': f'https://sosbes.sos.ky.gov/BusSearchNProfile/Profile.aspx?ctr={org}', 'officers': [], 'hidden_admin': 0,
            'archived': [f'profile-{org}.html'], 'pulled': '2026-11-14', **kw}


def registry(*recs):
    return {'as_of': '2026-11-28', 'by_name': {f'n{i}': {'name': f'n{i}', 'checked': '2026-11-14', 'ky': [r]} for i, r in enumerate(recs)}}


class AgentClassification(unittest.TestCase):
    def test_companies_are_entities(self):
        for n in ['C T CORPORATION SYSTEM', 'C T CORP. SYSTEM', 'CT CORPORATION', 'Corporation Service Company',
                  'The Corporation Trust Company', 'REGISTERED AGENTS, INC.', 'National Registered Agents, Inc.',
                  'COGENCY GLOBAL INC.', 'CSC LLC', 'BTH INC', 'J. R. S. LLC']:
            self.assertEqual(P.agent_kind(n), 'entity', n)

    def test_companies_named_after_people_are_withheld(self):
        """Legal entities, but the name spells out people: not confidently 'just a company'."""
        for n in ['JANE EXAMPLE PLLC', 'JOHN EXAMPLE, INC.', 'EXAMPLE & EXAMPLE LLC', 'EVANS & COMPANY, PLLC', 'SMITH & CO',
                  'JONES PC', 'JOHN EXAMPLE SERVICES LLC', 'JOHN EXAMPLE REGISTERED AGENTS LLC', 'EXAMPLE COAL LLC',
                  'Acme Land, LLC', 'Example Holdings L.L.C.', 'First National Bank', 'JOHN L P EXAMPLE LLC', 'ANN LLC']:
            self.assertEqual(P.agent_kind(n), 'withheld', n)

    def test_people_and_unclear_are_withheld(self):
        for n in [PERSON, 'EXAMPLE, JANE', 'JOHN L P EXAMPLE', 'JOHN EXAMPLE JR', 'JANE EXAMPLE, ESQ.', 'Example Law Office',
                  'STITES AND EXAMPLE', 'JANE EXAMPLE C/O ACME LLC', 'ATTN JANE EXAMPLE, ACME INC',
                  f'{HOME} ACME LLC', 'ACME INC 40831', 'ACME LLC PO BOX 9']:
            self.assertEqual(P.agent_kind(n), 'withheld', n)

    def test_state_and_empty(self):
        self.assertEqual(P.agent_kind('SECRETARY OF STATE'), 'state')
        self.assertIsNone(P.agent_kind(''))
        self.assertIsNone(P.agent_kind(None))


class RegistryOutput(unittest.TestCase):
    """registry.json is what the site pages, evidence packs and the engine (via the live file) read."""

    def setUp(self):
        self.raw = registry(rec('0000001', 'C T CORPORATION SYSTEM'), rec('0000002', PERSON), rec('0000003', 'Example Law Office'),
                            rec('0000004', 'SECRETARY OF STATE'), rec('0000005', f'{PERSON} / {HOME} / HARLAN, KY 40831'),
                            rec('0000006', None), rec('0000007', 'REGISTERED AGENTS, INC.', agent_address=HOME, officer_address=HOME))
        self.pub = P.public_registry(self.raw)
        self.by = {e['ky'][0]['org_number']: e['ky'][0] for e in self.pub['by_name'].values()}
        self.text = json.dumps(self.pub)

    def test_company_agent_shown(self):
        r = self.by['0000001']
        self.assertEqual((r['agent'], r['agent_kind']), ('C T CORPORATION SYSTEM', 'entity'))

    def test_individual_agent_withheld(self):
        r = self.by['0000002']
        self.assertEqual((r['agent'], r['agent_kind']), (None, 'withheld'))
        self.assertNotIn(PERSON, self.text)

    def test_uncertain_agent_withheld(self):
        self.assertEqual(self.by['0000003']['agent_kind'], 'withheld')
        self.assertIsNone(self.by['0000003']['agent'])

    def test_no_agent_address_anywhere(self):
        self.assertNotIn(HOME, self.text)
        self.assertNotIn('40831', self.text)
        self.assertNotIn('agent_address', self.text)
        self.assertNotIn('officer_address', self.text)
        self.assertEqual(self.by['0000007']['agent'], 'REGISTERED AGENTS, INC.')

    def test_state_and_missing(self):
        self.assertEqual((self.by['0000004']['agent_kind'], self.by['0000004']['agent_is_state']), ('state', True))
        self.assertEqual(self.by['0000006']['agent_kind'], None)

    def test_rule_text_says_agent_is_not_owner(self):
        self.assertIn('does not own, control or run', self.pub['agent_rule'])

    def test_reused_entries_stay_withheld(self):
        """registry() reuses last build's public entries for 30 days; a withheld agent must stay withheld."""
        again = P.public_registry(self.pub)
        self.assertEqual(again, P.public_registry(again))
        self.assertEqual(again['by_name'], self.pub['by_name'])

    def test_problems_detected_in_unfiltered_file(self):
        self.assertTrue(P.registry_problems(self.raw))
        self.assertEqual(P.registry_problems(self.pub), [])


class PublicFiles(unittest.TestCase):
    """Full-collect and site-only builds both end with `privacy.py apply` + `check` on site/data and site/sec."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.data = os.path.join(self.d, 'data'); os.makedirs(self.data)
        json.dump(registry(rec('0000002', PERSON), rec('0000009', 'CSC LLC')), open(os.path.join(self.data, 'registry.json'), 'w'))
        json.dump({'type': 'FeatureCollection', 'features': [
            {'type': 'Feature', 'geometry': None, 'properties': {'frs': '110000000001', 'name': 'EXAMPLE FARM', 'address': HOME, 'city': 'FLINT'}},
            {'type': 'Feature', 'geometry': None, 'properties': {'frs': '110000000002', 'name': 'OTHER PLANT', 'address': '1 PLANT WAY', 'city': 'FLINT'}},
            {'type': 'Feature', 'geometry': None, 'properties': {'frs': '110000000003', 'name': PERSON + ' HOME BUSINESS', 'address': HOME}}]},
            open(os.path.join(self.data, 'facilities.geojson'), 'w'))
        self.items = [
            {'id': 'P-0001', 'received': '2026-11-28', 'scope': 'field', 'fields': ['address'], 'status': 'temporary', 'category': 'residential-address',
             'record': {'kind': 'facility', 'id': '110000000001'}, 'match': {'file': 'facilities.geojson', 'key': 'frs', 'value': '110000000001'}},
            {'id': 'P-0002', 'received': '2026-11-28', 'scope': 'record', 'status': 'confirmed', 'category': 'individual-name',
             'record': {'kind': 'facility', 'id': '110000000003'}, 'match': {'file': '*', 'key': 'frs', 'value': '110000000003'}},
            {'id': 'P-0003', 'received': '2026-11-28', 'scope': 'field', 'fields': ['city'], 'status': 'lifted',
             'record': {'kind': 'facility', 'id': '110000000002'}, 'match': {'file': 'facilities.geojson', 'key': 'frs', 'value': '110000000002'}},
        ]

    def tearDown(self):
        shutil.rmtree(self.d)

    def load(self, f):
        return json.load(open(os.path.join(self.data, f)))

    def test_unfiltered_files_fail_the_check(self):
        probs = P.check_dirs([self.data], self.items)
        self.assertTrue(any('registry.json' in p for p in probs))
        self.assertTrue(any('suppression' in p for p in probs))
        self.assertFalse(any(PERSON in p or HOME in p for p in probs), 'check output must not contain values')

    def test_apply_then_check_passes(self):
        counts = P.apply_dirs([self.data], self.items, log=lambda *a: None)
        self.assertEqual(counts, {'P-0001': 1, 'P-0002': 1, 'P-0003': 0})
        self.assertEqual(P.check_dirs([self.data], self.items), [])
        everything = json.dumps(self.load('registry.json')) + json.dumps(self.load('facilities.geojson'))
        self.assertNotIn(PERSON, everything)
        self.assertNotIn(HOME, everything)

    def test_field_scope_keeps_the_record(self):
        P.apply_dirs([self.data], self.items, log=lambda *a: None)
        props = {f['properties']['frs']: f['properties'] for f in self.load('facilities.geojson')['features']}
        self.assertEqual(props['110000000001']['name'], 'EXAMPLE FARM')
        self.assertIsNone(props['110000000001']['address'])
        self.assertEqual((props['110000000001']['_withheld'], props['110000000001']['_suppression']), (['address'], 'P-0001'))

    def test_record_scope_removes_only_that_record(self):
        P.apply_dirs([self.data], self.items, log=lambda *a: None)
        frs = [f['properties']['frs'] for f in self.load('facilities.geojson')['features']]
        self.assertEqual(frs, ['110000000001', '110000000002'])

    def test_lifted_is_not_applied(self):
        P.apply_dirs([self.data], self.items, log=lambda *a: None)
        props = {f['properties']['frs']: f['properties'] for f in self.load('facilities.geojson')['features']}
        self.assertEqual(props['110000000002']['city'], 'FLINT')

    def test_apply_is_idempotent(self):
        P.apply_dirs([self.data], self.items, log=lambda *a: None)
        first = self.load('facilities.geojson'), self.load('registry.json')
        P.apply_dirs([self.data], self.items, log=lambda *a: None)
        self.assertEqual(first, (self.load('facilities.geojson'), self.load('registry.json')))

    def test_field_suppression_on_registry_record(self):
        items = [{'id': 'P-0005', 'received': '2026-11-28', 'scope': 'field', 'fields': ['office_city'], 'status': 'temporary',
                  'record': {'kind': 'kysos', 'id': '0000009'}, 'match': {'file': 'registry.json', 'key': 'org_number', 'value': '0000009'}}]
        P.apply_dirs([self.data], items, log=lambda *a: None)
        r = [e['ky'][0] for e in self.load('registry.json')['by_name'].values() if e['ky'][0]['org_number'] == '0000009'][0]
        self.assertEqual((r['office_city'], r['_withheld'], r['agent']), (None, ['office_city'], 'CSC LLC'))
        self.assertEqual(P.check_dirs([self.data], items), [])
        P.apply_dirs([self.data], items, log=lambda *a: None)      # next build: still withheld, still passes
        self.assertEqual(P.check_dirs([self.data], items), [])

    def test_invalid_entries_refused(self):
        with self.assertRaises(SystemExit):
            P.apply_dirs([self.data], [{'id': 'P-9', 'scope': 'field', 'status': 'temporary', 'received': 'x', 'match': {'file': 'a'}}], log=lambda *a: None)

    def test_shipped_log_is_valid(self):
        d = json.load(open(P.SUPPRESSIONS, encoding='utf-8'))
        self.assertEqual(P.validate(d['items']), [])


class RawArchive(unittest.TestCase):
    """Future raw snapshots covered by `archive_withhold` never reach a release asset; old assets can be redacted."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self._a, self._s = collect.ARCHIVE, P.SUPPRESSIONS
        collect.ARCHIVE = os.path.join(self.d, 'archive')
        P.SUPPRESSIONS = os.path.join(self.d, 'suppressions.json')
        json.dump({'items': [{'id': 'P-0004', 'received': '2026-11-28', 'scope': 'field', 'fields': ['address'], 'status': 'temporary',
                              'record': {'kind': 'facility', 'id': '1'}, 'match': {'file': 'facilities.geojson', 'key': 'frs', 'value': '1'},
                              'archive_withhold': [{'source': 'echo', 'file': 'flint-mi-qid-p3.json'}]}]}, open(P.SUPPRESSIONS, 'w'))

    def tearDown(self):
        collect.ARCHIVE, P.SUPPRESSIONS = self._a, self._s
        shutil.rmtree(self.d)

    def tar(self, name='raw.tar.gz'):
        p = os.path.join(self.d, name)
        with tarfile.open(p, 'w:gz') as t:
            t.add(collect.ARCHIVE, arcname='archive')
        return p

    def test_withheld_snapshot_not_written_but_hashed(self):
        collect.archive('echo', 'flint-mi-qid-p3.json', 'https://echo.epa.gov/x', HOME.encode())
        collect.archive('echo', 'flint-mi-qid-p4.json', 'https://echo.epa.gov/y', b'{"ok":1}')
        names = [m.name for m in tarfile.open(self.tar()) if m.isfile()]
        self.assertNotIn(f'archive/echo/{collect.TODAY}/flint-mi-qid-p3.json', names)
        self.assertIn(f'archive/echo/{collect.TODAY}/flint-mi-qid-p4.json', names)
        man = json.load(open(os.path.join(collect.ARCHIVE, 'echo', collect.TODAY, 'manifest.json')))
        self.assertTrue([m for m in man if m['file'] == 'flint-mi-qid-p3.json' and 'P-0004' in m['withheld']])

    def test_guard_blocks_a_withheld_file_that_slips_in(self):
        p = os.path.join(collect.ARCHIVE, 'echo', '2026-11-20'); os.makedirs(p)
        open(os.path.join(p, 'flint-mi-qid-p3.json'), 'wb').write(HOME.encode())
        self.assertEqual(len(chk.check_tar(self.tar())), 1)

    def test_redact_existing_asset(self):
        p = os.path.join(collect.ARCHIVE, 'echo', '2026-11-20'); os.makedirs(p)
        open(os.path.join(p, 'flint-mi-qid-p3.json'), 'wb').write(HOME.encode())
        open(os.path.join(p, 'flint-mi-qid-p4.json'), 'wb').write(b'{"ok":1}')
        src = self.tar('raw-2026-11-20.tar.gz'); dst = os.path.join(self.d, 'raw-2026-11-20.corrected.tar.gz')
        r = red.redact(src, dst, guard=True)
        self.assertEqual((r['removed_files'], r['kept_files'], r['kept_identical'], r['guard_findings_after']), (1, 1, True, 0))
        self.assertEqual(red.main([src, os.path.join(self.d, 'c2.tar.gz'), '--drop', 'archive/echo/*/flint-mi-qid-p3.json']), 0)


class SiteCode(unittest.TestCase):
    """The page code shows agent names only for entities and offers the privacy route on every record."""

    def setUp(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.js = open(os.path.join(root, 'site', 'app.js'), encoding='utf-8').read()
        self.html = open(os.path.join(root, 'site', 'index.html'), encoding='utf-8').read()

    def test_agent_name_needs_entity_kind(self):
        self.assertIn("r.agent_kind === 'entity' && r.agent ?", self.js)
        self.assertNotIn("r.agent ? `<p class=\"muted-s\">Registered agent: ${esc(r.agent)}</p>`", self.js)

    def test_no_public_privacy_request_channel(self):
        """Until a private, monitored contact exists, the site must not offer a public form for privacy requests."""
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for text in (self.js, self.html):
            self.assertNotIn('privacy.yml', text)
            self.assertNotIn("issueUrl('privacy'", text)
        self.assertFalse(os.path.exists(os.path.join(root, '.github', 'ISSUE_TEMPLATE', 'privacy.yml')))
        self.assertIn("records/suppressions.json", self.js)     # the log and backend stay
        self.assertIn('id="how-privacy"', self.html)

    def test_state_record_link_is_warned(self):
        self.assertIn("may show details we withhold here", self.js)
        self.assertNotIn('<a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.legal_name || asName)}</a>', self.js)


if __name__ == '__main__':
    unittest.main()
