"""Companies House bulk/PSC import, PSC classification, downloads, API failures, cross-border crawl (synthetic data)."""
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from engine.discover import Crawler
from engine import normalize as N
from engine.download import fetch
from engine.resolve import ingest, resolve
from engine.report import when
from engine.sources.base import Ident, Record, Rel
from engine.sources.registries import CompaniesHouse
from engine.store import Store
from engine.ukindex import UKIndex, control_class, uk_number


def psc_line(company, kind, name=None, natures=('ownership-of-shares-75-to-100-percent',), notified='2016-04-06', ceased=None, reg=None, country=None, pid=None):
    d = {'kind': kind, 'natures_of_control': list(natures), 'notified_on': notified,
         'links': {'self': f'/company/{company}/persons-with-significant-control/x/{pid or (name or "ind")}'}}
    if name:
        d['name'] = name
    if ceased:
        d['ceased_on'] = ceased
    if reg or country:
        d['identification'] = {'registration_number': reg, 'country_registered': country, 'place_registered': country}
    if kind.startswith('individual'):
        d['name'] = 'Private Person'
        d['address'] = {'premises': '1', 'locality': 'Home Town'}
        d['date_of_birth'] = {'month': 1, 'year': 1960}
    return json.dumps({'company_number': company, 'data': d})


def make_zip(folder, name, lines):
    p = os.path.join(folder, name)
    with zipfile.ZipFile(p, 'w') as z:
        z.writestr(name.replace('.zip', '.txt'), '\n'.join(lines) + '\n')
    return p


CSV_HEAD = 'CompanyName, CompanyNumber,RegAddress.PostTown,RegAddress.PostCode,RegAddress.Country,CompanyCategory,CompanyStatus,CountryOfOrigin,DissolutionDate,IncorporationDate,SICCode.SicText_1,PreviousName_1.CONDATE, PreviousName_1.CompanyName'


def make_csv_zip(folder, name, rows):
    p = os.path.join(folder, name)
    with zipfile.ZipFile(p, 'w') as z:
        z.writestr(name.replace('.zip', '.csv'), CSV_HEAD + '\n' + '\n'.join(rows) + '\n')
    return p


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.uk = UKIndex(os.path.join(self.tmp.name, 'uk.sqlite'))
        self.st = Store(os.path.join(self.tmp.name, 't.sqlite'))

    def tearDown(self):
        self.uk.db.close(); self.st.db.close()
        self.tmp.cleanup()


class TestUKIndex(Base):
    def test_numbers(self):
        self.assertEqual(uk_number('9489516'), '09489516')
        self.assertEqual(uk_number('Oc400202'), 'OC400202')
        self.assertEqual(uk_number(' sc 12345 '), 'SC012345')
        self.assertIsNone(uk_number(''))

    def test_classification_is_not_flattened(self):
        self.assertEqual(control_class('corporate-entity-person-with-significant-control', ['ownership-of-shares-75-to-100-percent']), 'majority_corporate_psc')
        self.assertEqual(control_class('corporate-entity-person-with-significant-control', ['ownership-of-shares-25-to-50-percent']), 'corporate_shareholder_psc')
        self.assertEqual(control_class('corporate-entity-person-with-significant-control', ['significant-influence-or-control']), 'influence_or_control_psc')
        self.assertEqual(control_class('legal-person-person-with-significant-control', ['voting-rights-25-to-50-percent']), 'relevant_legal_entity')
        self.assertEqual(control_class('individual-person-with-significant-control', []), 'individual_psc')
        self.assertEqual(control_class('something-new', []), 'unknown_control')

    def test_psc_import_repeat_change_and_privacy(self):
        p1 = make_zip(self.tmp.name, 'psc-a_1of1.zip', [
            psc_line('00000001', 'corporate-entity-person-with-significant-control', 'Parent Holdings Limited', reg='1234', country='England & Wales'),
            psc_line('00000001', 'corporate-entity-person-with-significant-control', 'Us Owner, Inc.', natures=['ownership-of-shares-25-to-50-percent'], reg='999', country='Delaware', pid='us'),
            psc_line('00000001', 'individual-person-with-significant-control', natures=['significant-influence-or-control']),
            psc_line('00000002', 'corporate-entity-person-with-significant-control', 'No Number Ltd', pid='nn'),
            json.dumps({'data': {'kind': 'totals#persons-of-significant-control-snapshot', 'persons_of_significant_control_count': 4}})])
        self.assertEqual(self.uk.import_psc_part(p1, '2026-11-01'), 5)
        self.assertEqual(self.uk.import_psc_part(p1, '2026-11-01'), 0)                # same part: no-op
        self.uk.finalize_psc('2026-11-01', log=lambda *x: None)
        ents, ind = self.uk.controllers('1')
        self.assertEqual(len(ents), 2)
        self.assertEqual({e['reg_number'] for e in ents}, {'00001234', '999'})       # UK number normalised, US number kept as is
        self.assertEqual((ind['active'], ind['ceased']), (1, 0))
        dump = '\n'.join(str(tuple(r)) for t in ('psc', 'psc_individuals') for r in self.uk.db.execute(f'SELECT * FROM {t}'))
        self.assertNotIn('Private Person', dump)                                    # individuals: counts only
        self.assertNotIn('Home Town', dump)
        self.assertEqual(self.uk.controllers('2')[0][0]['reg_number'], None)          # missing registration number survives
        # next snapshot: the US owner ceased; a new corporate PSC appears
        p2 = make_zip(self.tmp.name, 'psc-b_1of1.zip', [
            psc_line('00000001', 'corporate-entity-person-with-significant-control', 'Parent Holdings Limited', reg='1234', country='England & Wales'),
            psc_line('00000001', 'corporate-entity-person-with-significant-control', 'Us Owner, Inc.', natures=['ownership-of-shares-25-to-50-percent'], reg='999', country='Delaware', pid='us', ceased='2020-09-16'),
            psc_line('00000001', 'corporate-entity-person-with-significant-control', 'New Owner Ltd', natures=['ownership-of-shares-25-to-50-percent'], pid='new', notified='2020-09-16')])
        self.uk.import_psc_part(p2, '2026-12-01')
        changes = {(r['psc_id'], r['change']) for r in self.uk.db.execute('SELECT * FROM psc_change')}
        self.assertIn(('us', 'changed'), changes)
        self.assertIn(('new', 'new'), changes)
        self.assertEqual(self.uk.controlled_by(name='US OWNER INC')[0]['ceased_on'], '2020-09-16')

    def test_company_split_across_parts_and_no_false_changes(self):
        ind = lambda c: psc_line(c, 'individual-person-with-significant-control', natures=['voting-rights-25-to-50-percent'])
        corp = psc_line('00000009', 'corporate-entity-person-with-significant-control', 'Holder Ltd', reg='1', country='England & Wales')
        a = make_zip(self.tmp.name, 'psc-s1_1of2.zip', [ind('00000009'), corp])
        b = make_zip(self.tmp.name, 'psc-s1_2of2.zip', [ind('00000009')])          # same company continues in part 2
        self.uk.import_psc_part(a, '2026-11-01'); self.uk.import_psc_part(b, '2026-11-01'); self.uk.finalize_psc('2026-11-01', log=lambda *x: None)
        self.assertEqual(self.uk.controllers('9')[1]['active'], 2)                   # summed across parts
        self.assertEqual(self.uk.db.execute('SELECT COUNT(*) FROM psc_change').fetchone()[0], 0)   # first snapshot: nothing is a "change"
        a2 = make_zip(self.tmp.name, 'psc-s2_1of2.zip', [ind('00000009'), corp])
        b2 = make_zip(self.tmp.name, 'psc-s2_2of2.zip', [ind('00000009')])
        self.uk.import_psc_part(a2, '2026-12-01'); self.uk.import_psc_part(b2, '2026-12-01'); self.uk.finalize_psc('2026-12-01', log=lambda *x: None)
        self.assertEqual(self.uk.db.execute('SELECT COUNT(*) FROM psc_change').fetchone()[0], 0)   # unchanged register: no changes
        a3 = make_zip(self.tmp.name, 'psc-s3_1of1.zip', [ind('00000009')])           # corporate holder vanished, one individual left
        self.uk.import_psc_part(a3, '2027-01-01'); self.uk.finalize_psc('2027-01-01', log=lambda *x: None)
        kinds = sorted(r['change'] for r in self.uk.db.execute('SELECT change FROM psc_change'))
        self.assertEqual(kinds, ['changed', 'missing_from_snapshot'])

    def test_sec_filters(self):
        from engine.sources.sec import has_form, junk_name
        self.assertTrue(junk_name('EX-21.1') and junk_name('Document') and junk_name('(as of December 31, 2025)'))
        self.assertFalse(junk_name('Union Oil Company of California'))
        self.assertTrue(has_form('BLACKROCK INC'))
        self.assertFalse(has_form('Icahn Carl C'))                                   # a person: never matched by name

    def test_13dg_filer_identity(self):
        from engine.sources.edgar import _submitter, _name_on
        self.assertEqual(_submitter('https://www.sec.gov/Archives/edgar/data/1000177/000035420424004734/0000354204-24-004734-index.htm'), '354204')
        self.assertIsNone(_submitter(None))
        old = {'name': 'BlackRock Finance, Inc.', 'formerNames': [{'name': 'BlackRock Inc.', 'from': '2006-09-29', 'to': '2024-10-01'}]}
        new = {'name': 'BlackRock, Inc.', 'formerNames': [{'name': 'BlackRock Funding, Inc. /DE', 'from': '2024-01-01', 'to': '2024-10-01'}]}
        legal = N.legal_key('BlackRock, Inc.')
        self.assertTrue(_name_on(old, legal, '2024-02-02') and not _name_on(new, legal, '2024-02-02'))   # before the restructuring: old entity
        self.assertTrue(_name_on(new, legal, '2025-05-01') and not _name_on(old, legal, '2025-05-01'))   # after: the new holding company

    def test_interrupted_import_leaves_nothing_half_done(self):
        bad = os.path.join(self.tmp.name, 'psc-bad_1of1.zip')
        with zipfile.ZipFile(bad, 'w') as z:
            z.writestr('a.txt', psc_line('00000005', 'corporate-entity-person-with-significant-control', 'A Ltd') + '\n')
        real = self.uk._psc_row
        calls = {'n': 0}

        def boom(*a):
            calls['n'] += 1
            real(*a)
            raise RuntimeError('power cut')
        self.uk._psc_row = boom
        with self.assertRaises(RuntimeError):
            self.uk.import_psc_part(bad, '2026-11-01')
        self.uk._psc_row = real
        self.assertEqual(self.uk.db.execute('SELECT COUNT(*) FROM psc').fetchone()[0], 0)   # rolled back
        self.assertEqual(self.uk.import_psc_part(bad, '2026-11-01'), 1)                     # and redone cleanly

    def test_company_import_names_status_and_repeat(self):
        z1 = make_csv_zip(self.tmp.name, 'BasicCompanyData-1.zip', [
            '"ACME HOLDINGS LIMITED",01234567,LONDON,EC1A 1AA,UNITED KINGDOM,Private Limited Company,Active,United Kingdom,,01/02/2010,"64209 - Activities",05/06/2015,"OLD ACME LIMITED"'])
        self.assertEqual(self.uk.import_company_csv(z1, '2026-11-01'), 1)
        self.assertEqual(self.uk.import_company_csv(z1, '2026-11-01'), 0)
        self.assertEqual(self.uk.by_name('Old Acme Ltd'), ['01234567'])
        c = self.uk.company('1234567')
        self.assertEqual((c['status'], c['incorporated']), ('Active', '2010-02-01'))
        # dissolved, then restored: each change is logged, old names kept
        z2 = make_csv_zip(self.tmp.name, 'BasicCompanyData-2.zip', [
            '"ACME HOLDINGS LIMITED",01234567,LONDON,EC1A 1AA,UNITED KINGDOM,Private Limited Company,Dissolved,United Kingdom,01/01/2026,01/02/2010,"64209 - Activities",,'])
        self.uk.import_company_csv(z2, '2026-12-01')
        z3 = make_csv_zip(self.tmp.name, 'BasicCompanyData-3.zip', [
            '"ACME HOLDINGS LIMITED",01234567,LONDON,EC1A 1AA,UNITED KINGDOM,Private Limited Company,Active,United Kingdom,,01/02/2010,"64209 - Activities",,'])
        self.uk.import_company_csv(z3, '2027-01-01')
        ch = [json.loads(r['fields'])['status'] for r in self.uk.db.execute("SELECT * FROM uk_company_change WHERE change='changed' ORDER BY snapshot")]
        self.assertEqual(ch, [['Active', 'Dissolved'], ['Dissolved', 'Active']])
        self.assertEqual(self.uk.by_name('OLD ACME LIMITED'), ['01234567'])


class TestDownload(unittest.TestCase):
    def test_resume_and_corrupt(self):
        tmp = tempfile.TemporaryDirectory()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            z.writestr('x.txt', 'hello' * 1000)
        payload = buf.getvalue()
        state = {'calls': 0}

        class Resp(io.BytesIO):
            status = 200
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def opener(req, timeout=None):
            state['calls'] += 1
            if state['calls'] == 1:                                   # first attempt: connection drops mid-file
                r = Resp(payload[:100])
                orig = r.read
                def read(n=-1):
                    b = orig(n)
                    if not b:
                        raise ConnectionResetError('dropped')
                    return b
                r.read = read
                return r
            rng = req.headers.get('Range')
            if rng:
                start = int(rng.split('=')[1].rstrip('-'))
                r = Resp(payload[start:]); r.status = 206
                return r
            return Resp(payload)
        import engine.download as D
        orig_sleep = D.time.sleep
        D.time.sleep = lambda s: None
        try:
            p = fetch('https://example.test/file.zip', tmp.name, log=lambda *a: None, opener=opener)
        finally:
            D.time.sleep = orig_sleep
        with open(p, 'rb') as fh:
            self.assertEqual(fh.read(), payload)
        self.assertEqual(fetch('https://example.test/file.zip', tmp.name, log=lambda *a: None, opener=opener), p)   # not fetched twice
        self.assertEqual(state['calls'], 2)
        tmp.cleanup()


class TestAPIFailures(Base):
    def test_rate_limit_then_success_and_bad_key(self):
        calls = {'n': 0}

        class Resp(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def opener(req, timeout=None):
            calls['n'] += 1
            if calls['n'] == 1:
                raise urllib.error.HTTPError(req.full_url, 429, 'Too Many', {'Retry-After': '0'}, None)
            return Resp(json.dumps({'company_name': 'X LTD', 'company_status': 'active'}).encode())
        import engine.sources.registries as R
        import time as _t
        orig = _t.sleep
        _t.sleep = lambda s: None
        try:
            ch = CompaniesHouse(self.st, 'k', opener=opener, pause=0)
            self.assertEqual(ch._get('/company/00000001')['company_name'], 'X LTD')
            self.assertEqual(calls['n'], 2)
            self.assertEqual(ch._get('/company/00000001')['company_name'], 'X LTD')      # cached: no new call
            self.assertEqual(calls['n'], 2)

            def denied(req, timeout=None):
                raise urllib.error.HTTPError(req.full_url, 401, 'Unauthorized', {}, None)
            with self.assertRaises(PermissionError):
                CompaniesHouse(self.st, 'bad', opener=denied, pause=0)._get('/company/00000002')
        finally:
            _t.sleep = orig


class TestCrossBorder(Base):
    """US mine operator -> its MSHA controller (a UK company) -> UK holding -> US and German owners, with dates."""
    def setUp(self):
        super().setUp()
        lines = [
            psc_line('09000001', 'corporate-entity-person-with-significant-control', 'Uk Services Ltd', reg='9000002', country='England & Wales'),
            psc_line('09000002', 'corporate-entity-person-with-significant-control', 'Uk Holdings Llp', reg='OC000003', country='England & Wales'),
            psc_line('OC000003', 'corporate-entity-person-with-significant-control', 'Murray Like Commodities, Inc.',
                     natures=['right-to-share-surplus-assets-25-to-50-percent-limited-liability-partnership'], reg='12345', country='Delaware', ceased='2020-09-16', pid='m'),
            psc_line('OC000003', 'corporate-entity-person-with-significant-control', 'German Utility Uk Limited',
                     natures=['right-to-share-surplus-assets-25-to-50-percent-limited-liability-partnership'], reg='5555555', country='England & Wales', ceased='2021-08-31', pid='g'),
            psc_line('OC000003', 'corporate-entity-person-with-significant-control', 'Management Ii Llp',
                     natures=['right-to-share-surplus-assets-25-to-50-percent-limited-liability-partnership'], reg='OC000009', country='England & Wales', notified='2020-09-25', pid='mm'),
            psc_line('07777777', 'corporate-entity-person-with-significant-control', 'Murray Like Commodities, Inc.', reg='12345', country='Delaware', pid='m2'),
        ]
        self.uk.import_psc_part(make_zip(self.tmp.name, 'psc_1of1.zip', lines), '2026-11-27')
        # US side: a mine whose MSHA controller is the UK company (name only), plus the UK company with its number (as GLEIF gives it)
        mine = Record(source='msha', key='m', kind='mine', name='No 1 Mine', ids=[Ident('MSHA_MINE', '1')], state='KY', match_by_name=False, rels=[
            Rel('operated_by', Record(source='msha', key='op', kind='org', name='Us Operator LLC', ids=[Ident('MSHA_OPERATOR', 'P1')], state='KY'), start='2023-08-01'),
            Rel('controlled_by', Record(source='msha', key='ctl', kind='org', name='Uk Trading Ltd', ids=[Ident('MSHA_CONTROLLER', 'C1')]), start='2023-08-01')])
        self.mine = ingest(self.st, mine)
        self.ukco = ingest(self.st, Record(source='gleif', key='LEI:L', kind='org', name='UK TRADING LIMITED', ids=[Ident('LEI', 'L'), Ident('UK_CH', '09000001', 'cross_reference')],
                                           jurisdiction='GB', country='GB'))

    def test_chain_dates_and_no_flattening(self):
        cr = Crawler(self.st, uk=self.uk, max_depth=6, log=lambda *a: None)
        cr.enqueue(self.mine, 'seed', 'test', 0, 0)
        cr.run(50)
        hold = self.st.find_id('UK_CH', 'OC000003')
        self.assertIsNotNone(hold, 'crawler did not reach the UK holding LLP')
        rels = [r for r in self.st.rels(hold, 'out') if r['type'] == 'significant_control_by']
        names = {self.st.entity(r['object'])['name']: r for r in rels}
        m = names['Murray Like Commodities, Inc.']
        self.assertEqual((m['start'], m['end'], m['status']), ('2016-04-06', '2020-09-16', 'historical'))
        self.assertEqual(m['control'], 'corporate_shareholder_psc')                 # an LLP 25-50% right is not "parent"
        self.assertNotIn('subsidiary_of', {r['type'] for r in rels})
        us = self.st.entity(m['object'])
        self.assertIn(('REG:US-DE', '12345'), {(i['scheme'], i['value']) for i in us['identifiers']})   # Delaware number, labelled Delaware
        # who had significant control in 2018 vs now
        at = lambda d: sorted(self.st.entity(r['object'])['name'] for r, _ in when(self.st, hold, d) if r['type'] == 'significant_control_by')
        self.assertIn('Murray Like Commodities, Inc.', at('2018-06-01'))
        self.assertNotIn('Murray Like Commodities, Inc.', at('2026-01-01'))
        self.assertIn('Management Ii Llp', at('2026-01-01'))
        # the US owner's other UK company is found by reverse lookup (Delaware number + exact name)
        other = self.st.find_id('UK_CH', '07777777')
        self.assertIsNotNone(other)
        # re-running the crawl changes nothing
        counts = lambda: tuple(self.st.db.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in ('entity', 'relationship'))
        before = counts()
        cr2 = Crawler(self.st, uk=self.uk, max_depth=6, log=lambda *a: None)
        cr2.enqueue(self.mine, 'seed', 'test', 0, 0, refresh=True)
        for row in self.st.db.execute('SELECT entity FROM discovery').fetchall():
            cr2.enqueue(row[0], 'again', 'test', 0, 50, refresh=True)
        cr2.run(80)
        self.assertEqual(counts(), before)

    def test_same_name_us_company_in_other_state_not_merged(self):
        cr = Crawler(self.st, uk=self.uk, max_depth=6, log=lambda *a: None)
        cr.enqueue(self.mine, 'seed', 'test', 0, 0)
        cr.run(50)
        de = self.st.find_id('REG:US-DE', '12345')
        oh, d, _ = resolve(self.st, Record(source='x', key='oh', kind='org', name='Murray Like Commodities, Inc.', jurisdiction='US-OH', ids=[Ident('REG:US-OH', '777')]))
        self.assertNotEqual(self.st.canonical(de), oh)


if __name__ == '__main__':
    unittest.main()
