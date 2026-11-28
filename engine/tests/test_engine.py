"""Engine tests. Run from the repo folder:  python -m unittest discover -s engine/tests -v

Unit tests use synthetic records (no network). The benchmark class runs on real data when the site's data
files and publish/sec are available (it downloads the site's JSON once into the data drive cache).
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from engine import normalize as N
from engine.report import coverage, when
from engine.resolve import ingest, resolve, search
from engine.sources.base import Ident, Name, Record, Rel
from engine.store import Store


def org(src, key, name, ids=(), **kw):
    return Record(source=src, key=key, kind='org', name=name, ids=[Ident(*i) for i in ids], **kw)


class TestNormalize(unittest.TestCase):
    def test_legal_forms(self):
        self.assertEqual(N.legal_key('Chevron Corporation'), N.legal_key('CHEVRON CORP'))
        self.assertEqual(N.legal_key('Bluegrass Natural Resources, L.L.C.'), N.legal_key('BLUEGRASS NATURAL RESOURCES LLC'))
        self.assertEqual(N.legal_key('U S Coal Corporation'), 'us coal corp')

    def test_qualifiers_kept(self):
        self.assertNotEqual(N.legal_key('Javelin Global Commodities (UK) Ltd'), N.legal_key('Javelin Global Commodities (US) LP'))

    def test_jurisdiction(self):
        self.assertEqual(N.jurisdiction('CA', 'country'), 'CA')        # Canada
        self.assertEqual(N.jurisdiction('CA'), 'US-CA')                # California
        self.assertEqual(N.jurisdiction('England and Wales'), 'GB')
        self.assertIsNone(N.jurisdiction('Atlantis'))


class TestResolution(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.st = Store(os.path.join(self.tmp.name, 't.sqlite'))

    def tearDown(self):
        self.st.db.close()
        self.tmp.cleanup()

    def test_identifier_wins(self):
        a, _, _ = resolve(self.st, org('gleif', 'LEI:X1', 'Acme Coal LLC', [('LEI', 'X1')]))
        b, d, _ = resolve(self.st, org('other', 'k', 'ACME COAL COMPANY', [('LEI', 'X1')]))
        self.assertEqual(a, b)
        self.assertEqual(d, 'verified')

    def test_name_alone_never_merges(self):
        a, _, _ = resolve(self.st, org('msha', 'op:1', 'Acme Coal LLC', [('MSHA_OPERATOR', 'P1')]))
        b, d, _ = resolve(self.st, org('tri', 'p', 'ACME COAL LLC'))
        self.assertNotEqual(a, b)
        self.assertEqual(d, 'new')
        self.assertEqual(self.st.candidates_of(b)[0]['class'], 'probable')

    def test_name_plus_jurisdiction_is_strong(self):
        a, _, _ = resolve(self.st, org('ky', 'KY:1', 'Acme Coal LLC', [('KY_SOS', '1')], jurisdiction='US-DE', state='KY'))
        b, d, _ = resolve(self.st, org('gleif', 'LEI:Z', 'ACME COAL L.L.C.', [('LEI', 'Z')], jurisdiction='US-DE'))
        self.assertEqual((a, d), (b, 'strong'))

    def test_conflicting_identifier_blocks(self):
        a, _, _ = resolve(self.st, org('gleif', 'LEI:A', 'Acme Coal LLC', [('LEI', 'A')], jurisdiction='US-DE'))
        b, d, _ = resolve(self.st, org('gleif', 'LEI:B', 'Acme Coal LLC', [('LEI', 'B')], jurisdiction='US-DE'))
        self.assertNotEqual(a, b)

    def test_conflicting_jurisdiction_blocks(self):
        a, _, _ = resolve(self.st, org('x', '1', 'Acme Coal LLC', jurisdiction='US-DE'))
        b, _, _ = resolve(self.st, org('x', '2', 'Acme Coal LLC', jurisdiction='US-WV'))
        self.assertNotEqual(a, b)

    def test_javelin_uk_vs_us(self):
        a, _, _ = resolve(self.st, org('gleif', 'LEI:J', 'JAVELIN GLOBAL COMMODITIES (UK) LTD', [('LEI', 'J')], jurisdiction='GB'))
        b, d, _ = resolve(self.st, org('courts', 'c', 'Javelin Global Commodities (US) LP'))
        self.assertNotEqual(a, b)

    def test_shared_agent_is_not_evidence(self):
        a, _, _ = resolve(self.st, org('ky', 'KY:1', 'Alpha Mining LLC', [('KY_SOS', '1')], jurisdiction='US-DE', state='KY'))
        self.st.set_fact(a, 'ky', 'ky_registered_agent', 'C T CORPORATION SYSTEM')
        b, _, _ = resolve(self.st, org('ky', 'KY:2', 'Omega Mining LLC', [('KY_SOS', '2')], jurisdiction='US-DE', state='KY'))
        self.st.set_fact(b, 'ky', 'ky_registered_agent', 'C T CORPORATION SYSTEM')
        self.assertNotEqual(a, b)
        self.assertEqual(self.st.candidates_of(a), [])

    def test_two_strong_candidates_do_not_auto_merge(self):
        resolve(self.st, org('x', '1', 'Acme Coal LLC', [('LEI', 'A')], state='KY'))
        resolve(self.st, org('x', '2', 'Acme Coal LLC', [('LEI', 'B')], state='KY'))
        n, d, _ = resolve(self.st, org('y', '3', 'Acme Coal LLC', state='KY'))
        self.assertEqual(d, 'new')

    def test_merge_and_unmerge(self):
        a, _, _ = resolve(self.st, org('x', '1', 'Acme Coal LLC', [('LEI', 'A')]))
        b, _, _ = resolve(self.st, org('y', '2', 'Acme Coal LLC'))
        self.st.merge(a, b, 'test', {}, by='user')
        self.assertEqual(self.st.canonical(b), a)
        self.assertEqual(len(self.st.entity(a)['members']), 2)
        self.assertTrue(self.st.unmerge(b, 'test'))
        self.assertEqual(self.st.canonical(b), b)
        actions = [r['action'] for r in self.st.db.execute('SELECT action FROM audit')]
        self.assertEqual(actions, ['merge', 'unmerge'])

    def test_rebuild_is_idempotent(self):
        rec = lambda: org('sec_ex21', 'p:acme', 'Acme Holdings LLC', jurisdiction='US-DE',
                          rels=[Rel('subsidiary_of', org('sec', 'cik:1', 'Parent Corp', [('CIK', '1')]))])
        ingest(self.st, rec()); ingest(self.st, rec())
        self.assertEqual(self.st.db.execute('SELECT COUNT(*) FROM entity').fetchone()[0], 2)
        self.assertEqual(self.st.db.execute('SELECT COUNT(*) FROM relationship').fetchone()[0], 1)

    def test_history_not_current(self):
        mine = Record(source='msha', key='m', kind='mine', name='No 1 Mine', ids=[Ident('MSHA_MINE', '1')], match_by_name=False, rels=[
            Rel('controlled_by', org('msha', 'c1', 'Old Owner Inc', [('MSHA_CONTROLLER', 'C1')]), start='1990-01-01', end='2004-12-31'),
            Rel('controlled_by', org('msha', 'c2', 'New Owner LLC', [('MSHA_CONTROLLER', 'C2')]), start='2005-01-01', end=None)])
        m = ingest(self.st, mine)
        at = lambda d: sorted(self.st.entity(r['object'])['name'] for r, _ in when(self.st, m, d) if r['type'] == 'controlled_by')
        self.assertEqual(at('2003-06-01'), ['Old Owner Inc'])
        self.assertEqual(at('2020-06-01'), ['New Owner LLC'])

    def test_people_never_matched_by_name(self):
        a, _, _ = resolve(self.st, Record(source='msha', key='c', kind='person', name='John Smith', ids=[Ident('MSHA_CONTROLLER', 'C9')], match_by_name=False))
        b, d, _ = resolve(self.st, Record(source='msha', key='d', kind='person', name='John Smith', ids=[Ident('MSHA_CONTROLLER', 'C10')], match_by_name=False))
        self.assertNotEqual(a, b)

    def test_search_by_identifier(self):
        a, _, _ = resolve(self.st, org('sec', 'cik:93410', 'CHEVRON CORP', [('CIK', '93410')]))
        self.assertEqual(search(self.st, 'CIK 93410')[0]['entity'], a)


@unittest.skipUnless(os.environ.get('TPC_BENCH'), 'set TPC_BENCH=1 to run the real-data benchmark')
class TestBenchmark(unittest.TestCase):
    """Real companies from TPC investigations."""
    @classmethod
    def setUpClass(cls):
        import engine.__main__ as M
        cls.M = M
        cls.tmp = tempfile.TemporaryDirectory()
        cls.st = Store(os.path.join(cls.tmp.name, 'b.sqlite'))
        M.build(cls.st, sec_ciks=[93410, 1326801], log=lambda *a: None)
        cls.ctx = M.context()

    @classmethod
    def tearDownClass(cls):
        cls.st.db.close()
        cls.tmp.cleanup()

    def one(self, scheme, value):
        n = self.st.find_id(scheme, value)
        self.assertIsNotNone(n, f'{scheme} {value} not in store')
        return self.st.entity(n)

    def schemes(self, e):
        return {i['scheme'] for i in e['identifiers']}

    def test_bluegrass_chain(self):
        e = self.one('LEI', '2138007MMKC4E3PYHT51')
        self.assertTrue({'LEI', 'KY_SOS', 'MSHA_OPERATOR'} <= self.schemes(e), self.schemes(e))
        self.assertEqual(e['jurisdiction'], 'US-DE')

    def test_bluegrass_inc_is_a_different_company(self):
        llc = self.st.find_id('LEI', '2138007MMKC4E3PYHT51')
        others = [n for n in self.st.by_core('bluegrass natural resources', 'org') if n != llc]
        for n in others:
            self.assertNotIn('LEI', self.schemes(self.st.entity(n)))

    def test_javelin_uk_not_auto_merged_without_corroboration(self):
        lei = self.st.find_id('LEI', '21380062NHBSAE9T8Q58')
        cands = self.st.candidates_of(lei)
        self.assertTrue(any(c['class'] == 'probable' for c in cands), cands)
        cov = coverage(self.st, lei, self.ctx)
        self.assertEqual(cov['ownership'][0], 'withheld')

    def test_industrial_minerals_registry(self):
        e = self.st.entity(self.st.find_id('MSHA_CONTROLLER', '0145041'))
        self.assertIn('KY_SOS', self.schemes(e))
        facts = {f['key']: f['value'] for f in e['facts']}
        self.assertIn('Bad', facts.get('ky_standing', ''))

    def test_inmet_registry(self):
        e = self.st.entity(self.st.find_id('KY_SOS', '1068382'))
        self.assertIn('MSHA_OPERATOR', self.schemes(e))

    def test_chevron_unocal(self):
        chevron = self.st.find_id('CIK', '93410')
        subs = {self.st.entity(r['subject'])['name'] for r in self.st.rels(chevron, 'in') if r['type'] == 'subsidiary_of'}
        self.assertIn('Union Oil Company of California', subs)
        self.assertIn('Unocal Corporation', subs)
        self.assertIn('CHEVRONTEXACO CORP', {a['name'] for a in self.st.entity(chevron)['aliases']})

    def test_meta_not_its_own_subsidiary(self):
        meta = self.st.find_id('CIK', '1326801')
        self.assertEqual(len(self.st.by_legal('meta platforms inc', 'org')), 1)
        self.assertTrue(any(r['type'] == 'subsidiary_of' for r in self.st.rels(meta, 'in')))

    def test_subsidiary_investigated_alone_then_linked(self):
        # Union Oil Company of California exists as its own entity, with Chevron reached through a dated, sourced link.
        n = self.st.by_legal('union oil co of california', 'org')
        self.assertEqual(len(n), 1)
        r = [x for x in self.st.rels(n[0], 'out') if x['type'] == 'subsidiary_of'][0]
        self.assertTrue(r['evidence'].startswith('https://www.sec.gov/'))
        self.assertIsNone(r['start'])                         # start unknown: not invented


if __name__ == '__main__':
    unittest.main()
