"""National bulk sources: MSHA (mines, history, enforcement), with the matching rules held."""
import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from engine.resolve import ingest
from engine.sources.base import Ident, Record
from engine.sources.msha_national import MSHANational
from engine.store import Store


def _zip(folder, name, header, rows):
    with zipfile.ZipFile(os.path.join(folder, name + '.zip'), 'w') as z:
        z.writestr(name + '.txt', '|'.join(header) + '\n' + '\n'.join('|'.join(f'"{c}"' for c in r) for r in rows) + '\n')


MINES = ['MINE_ID', 'CURRENT_MINE_NAME', 'COAL_METAL_IND', 'CURRENT_MINE_TYPE', 'CURRENT_MINE_STATUS', 'CURRENT_STATUS_DT', 'STATE',
         'FIPS_CNTY_NM', 'PRIMARY_SIC', 'NO_EMPLOYEES', 'LONGITUDE', 'LATITUDE']
HIST = ['CONTROLLER_ID', 'CONTROLLER_NAME', 'CONTROLLER_START_DT', 'CONTROLLER_END_DT', 'CONTROLLER_TYPE', 'COAL_METAL_IND', 'MINE_ID',
        'MINE_NAME', 'MINE_STATUS', 'OPERATOR_ID', 'OPERATOR_NAME', 'OPERATOR_START_DT', 'OPERATOR_END_DT']
VIOL = ['MINE_ID', 'CONTROLLER_ID', 'CAL_YR', 'SIG_SUB', 'CIT_ORD_SAFE']
ASSESS = ['MINE_ID', 'ISSUE_DT', 'CURRENT_ASSESSMENT_AMT', 'PROPOSED_PENALTY_AMT', 'PAID_PROPOSED_PENALTY_AMT']


class TestMSHANational(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        _zip(d, 'Mines', MINES, [
            ['1500001', 'Big Hollow No 1', 'C', 'Underground', 'Abandoned', '03/01/2015', 'KY', 'Harlan', 'Bituminous', '0', '-83.3', '36.8'],
            ['4600002', 'Ridge Mine', 'C', 'Surface', 'Active', '01/01/2020', 'WV', 'Boone', 'Bituminous', '40', '-81.7', '38.0'],
            ['0500003', 'Gravel Pit', 'M', 'Surface', 'Active', '01/01/2020', 'CO', 'Weld', 'Sand', '3', 'x', '']])
        _zip(d, 'ControllerOperatorHistory', HIST, [
            ['C1', 'Big Coal Holdings, Inc.', '01/01/2005', '06/30/2012', 'COMPANY', 'C', '1500001', 'Big Hollow No 1', 'Abandoned', 'L1', 'Hollow Mining LLC', '01/01/2008', '12/31/2014'],
            ['P9', 'John Q Owner', '07/01/2012', '', 'PERSON', 'C', '1500001', 'Big Hollow No 1', 'Abandoned', 'L1', 'Hollow Mining LLC', '01/01/2008', '12/31/2014'],
            ['C1', 'Big Coal Holdings, Inc.', '01/01/2005', '06/30/2012', 'COMPANY', 'C', '4600002', 'Ridge Mine', 'Active', 'L2', 'Ridge Energy, LLC', '01/01/2010', ''],
            ['P8', 'Jane Sand', '01/01/2019', '', 'PERSON', 'M', '0500003', 'Gravel Pit', 'Active', 'L3', 'Jane Sand', '01/01/2019', '']])
        _zip(d, 'Violations', VIOL, [
            ['1500001', 'C1', '2010', 'Y', 'Citation'], ['1500001', 'C1', '2011', 'N', '104(d)(1) Order'],
            ['1500001', 'P9', '2013', 'N', 'Citation'], ['4600002', 'C1', '1999', 'Y', 'Citation']])
        _zip(d, 'AssessedViolations', ASSESS, [['1500001', '05/01/2010', '1500.00', '1500.00', '1000.00'],
                                                ['1500001', '05/01/2013', '', '250.00', '0']])
        self.src = MSHANational(d, since_year=2000, log=lambda *a: None)
        self.store = Store(os.path.join(d, 't.sqlite'))

    def tearDown(self):
        self.store.db.close()
        self.tmp.cleanup()

    def recs(self):
        return {r.ids[0].value: r for r in self.src.records()}

    def test_mines_dates_and_overlap(self):
        r = self.recs()
        self.assertEqual(set(r), {'1500001', '4600002', '0500003'})
        big = r['1500001']
        ctl = sorted((x.other.name, x.start, x.end) for x in big.rels if x.type == 'controlled_by')
        # Big Coal controlled 2005-2012, operator ran it 2008-2014: credited only for the overlap
        self.assertEqual(ctl, [('Big Coal Holdings, Inc.', '2008-01-01', '2012-06-30'), ('John Q Owner', '2012-07-01', '2014-12-31')])
        self.assertEqual(big.facts['county'], 'Harlan')
        self.assertIsNone(r['0500003'].facts['lat'])                       # bad coordinates are dropped, not guessed

    def test_enforcement_rollup(self):
        f = self.recs()['1500001'].facts['msha_enforcement_since_2000']
        self.assertEqual((f['citations'], f['significant_and_substantial'], f['orders']), (3, 1, 1))
        self.assertEqual((f['penalties_assessed'], f['penalties_paid']), (1750.0, 1000.0))
        self.assertIsNone(self.recs()['4600002'].facts['msha_enforcement_since_2000'])   # 1999 is before the window

    def test_people_never_matched_by_name(self):
        r = self.recs()
        people = [x.other for x in r['1500001'].rels + r['0500003'].rels if x.other.kind == 'person']
        self.assertTrue(people and all(not p.match_by_name for p in people))
        sole = [x.other for x in r['0500003'].rels if x.type == 'operated_by'][0]
        self.assertEqual(sole.kind, 'org')
        self.assertFalse(sole.match_by_name)                                 # sole proprietor operator: ID only

    def test_ingest_shared_controller_is_one_entity_and_idempotent(self):
        for rec in self.src.records():
            ingest(self.store, rec)
        self.store.commit()
        e = self.store.find_id('MSHA_CONTROLLER', 'C1')
        self.assertIsNotNone(e)
        n_rel = self.store.db.execute('SELECT COUNT(*) FROM relationship').fetchone()[0]
        n_ent = self.store.db.execute('SELECT COUNT(*) FROM entity WHERE merged_into IS NULL').fetchone()[0]
        for rec in self.src.records():
            ingest(self.store, rec)
        self.store.commit()
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM relationship').fetchone()[0], n_rel)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM entity WHERE merged_into IS NULL').fetchone()[0], n_ent)
        jane_op = self.store.find_id('MSHA_OPERATOR', 'L3')
        jane_ctl = self.store.find_id('MSHA_CONTROLLER', 'P8')
        self.assertNotEqual(self.store.canonical(jane_op), self.store.canonical(jane_ctl))   # same name, never merged by name


class TestStateIndex(unittest.TestCase):
    def setUp(self):
        from engine.stateindex import StateIndex
        self.tmp = tempfile.TemporaryDirectory()
        self.si = StateIndex(os.path.join(self.tmp.name, 's.sqlite'))

    def tearDown(self):
        self.si.db.close()
        self.tmp.cleanup()

    def _csv(self, name, lines):
        p = os.path.join(self.tmp.name, name)
        open(p, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
        return p

    def dump(self):
        return str([tuple(x) for x in self.si.db.execute('SELECT * FROM state_entity')])

    def test_oregon_one_entity_no_people(self):
        p = self._csv('or.csv', [
            'Registry Number,Business Name,Entity Type,Registry Date,Associated Name Type,First Name,Last Name,Address,City,Jurisdiction',
            '123,Ridge Timber LLC,DOMESTIC LIMITED LIABILITY COMPANY,05/01/2001,MEMBER,Pat,Doe,1 Home St,Salem,OREGON',
            '123,Ridge Timber LLC,DOMESTIC LIMITED LIABILITY COMPANY,05/01/2001,REGISTERED AGENT,Sam,Roe,2 Home St,Bend,OREGON'])
        self.assertEqual(self.si.import_csv('OR', p, '2026-11-27', log=lambda *a: None), 1)
        r = self.si.by_number('OR', '123')
        self.assertEqual((r['formed'], r['formed_in']), ('2001-05-01', 'US-OR'))
        for private in ('Pat', 'Doe', 'Home St', 'Sam'):
            self.assertNotIn(private, self.dump())
        self.assertEqual(self.si.import_csv('OR', p, '2026-11-27', log=lambda *a: None), 0)      # same file: no-op

    def test_api_headers_map_and_people_dropped(self):
        p = self._csv('ny.csv', [
            '"dos_id","current_entity_name","initial_dos_filing_date","jurisdiction","entity_type","chairman_name"',
            '"55","Hudson Holdings, Inc.","1999-03-02T00:00:00.000","Delaware","FOREIGN BUSINESS CORPORATION","Chris Chair"'])
        self.si.import_csv('NY', p, '2026-11-27', log=lambda *a: None)
        r = self.si.by_name('Hudson Holdings, Inc.')[0]
        self.assertEqual((r['state'], r['formed'], r['formed_in']), ('NY', '1999-03-02', 'US-DE'))   # foreign corp formed in Delaware
        self.assertNotIn('Chris', self.dump())

    def test_changed_headers_fail_loudly(self):
        p = self._csv('co.csv', ['id_renamed,name_renamed', '1,X Corp'])
        with self.assertRaises(RuntimeError):
            self.si.import_csv('CO', p, '2026-11-27', log=lambda *a: None)

    def test_paged_download_resumes(self):
        import io
        import engine.stateindex as si_mod
        calls = []

        class R(io.BytesIO):
            def __enter__(s):
                return s

            def __exit__(s, *a):
                pass

        def opener(req, timeout=None):
            off = int(req.full_url.split('$offset=')[1].split('&')[0])
            calls.append(off)
            if off == 2 and calls.count(2) == 1:
                raise ConnectionResetError('dropped')
            return R({0: 'a,b\n1,x\n2,y\n', 2: 'a,b\n3,z\n'}[off].encode())

        sleep, si_mod.time.sleep = si_mod.time.sleep, lambda s: None
        try:
            out = si_mod.download('CO', os.path.join(self.tmp.name, 'co'), log=lambda *a: None, page=2, opener=opener)
        finally:
            si_mod.time.sleep = sleep
        self.assertEqual(open(out).read(), 'a,b\n1,x\n2,y\n3,z\n')
        self.assertEqual(calls, [0, 2, 2])                                  # page 0 kept, page 1 retried once


class TestECHO(unittest.TestCase):
    def test_facilities_by_frs_only(self):
        from engine.sources.echo import ECHO
        tmp = tempfile.TemporaryDirectory()
        cols = ['REGISTRY_ID', 'FAC_NAME', 'FAC_STREET', 'FAC_CITY', 'FAC_STATE', 'FAC_ZIP', 'FAC_LAT', 'FAC_LONG', 'FAC_ACTIVE_FLAG',
                'TRI_IDS', 'NPDES_IDS', 'FAC_TOTAL_PENALTIES', 'FAC_SNC_FLG', 'FAC_DATE_LAST_INSPECTION']
        NL = chr(10)
        rows = [['110000000001', 'ACME PLANT', '1 Main', 'FLINT', 'MI', '48501', '43.0', '-83.7', 'Y', '48501ACMEP1', 'MI0001', '25000', 'Y', '03/04/2025'],
                ['110000000002', 'ACME PLANT', '9 Elm', 'TOLEDO', 'OH', '43601', '', '', 'N', 'A1 B2', '', '', '', ''],
                ['', 'NO ID', '', '', 'KY', '', '', '', '', '', '', '', '', '']]
        with zipfile.ZipFile(os.path.join(tmp.name, 'echo_exporter.zip'), 'w') as z:
            z.writestr('ECHO_EXPORTER.csv', ','.join(cols) + NL + NL.join(','.join(r) for r in rows) + NL)
        recs = list(ECHO(tmp.name, log=lambda *a: None).records())
        self.assertEqual(len(recs), 2)                                               # no FRS ID: skipped
        a, b = recs
        self.assertFalse(a.match_by_name or b.match_by_name)                         # same name, different plants: never merged
        self.assertEqual([i.scheme for i in a.ids], ['FRS', 'TRI'])
        self.assertEqual([i.scheme for i in b.ids], ['FRS'])                         # two TRI IDs: kept in facts, not as identifiers
        f = a.facts['epa_echo']
        self.assertEqual((f['penalties_5y'], f['significant_violator'], f['last_inspection'], f['lat']), (25000.0, True, '2025-03-04', 43.0))
        self.assertNotIn('lat', b.facts['epa_echo'])
        store = Store(os.path.join(tmp.name, 't.sqlite'))
        for r in recs:
            ingest(store, r)
        store.commit()
        self.assertNotEqual(store.find_id('FRS', '110000000001'), store.find_id('FRS', '110000000002'))
        store.db.close()
        tmp.cleanup()


class TestIdentifierBridge(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(os.path.join(self.tmp.name, 'b.sqlite'))

    def tearDown(self):
        self.store.db.close()
        self.tmp.cleanup()

    def two(self, uk='09489516'):
        a = ingest(self.store, Record(source='gleif', key='LEI:X1', kind='org', name='JAVELIN GLOBAL COMMODITIES (UK) LTD',
                                      ids=[Ident('LEI', 'X1', 'official', 'GLEIF')], jurisdiction='GB'))
        b = ingest(self.store, Record(source='uk_bulk', key=f'UK_CH:{uk}', kind='org', name='UK company ' + uk,
                                      ids=[Ident('UK_CH', uk, 'official', 'Companies House', 'GB')], jurisdiction='GB'))
        self.store.commit()
        return a, b

    def test_gleif_registry_mapping_bridges(self):
        a, b = self.two()
        self.assertNotEqual(self.store.canonical(a), self.store.canonical(b))
        ingest(self.store, Record(source='gleif', key='LEI:X1', kind='org', name='JAVELIN GLOBAL COMMODITIES (UK) LTD', jurisdiction='GB',
                                  ids=[Ident('LEI', 'X1', 'official', 'GLEIF'), Ident('UK_CH', '09489516', 'cross_reference', 'GLEIF (RA000585)', 'GB')]))
        self.assertEqual(self.store.canonical(a), self.store.canonical(b))
        self.assertTrue(self.store.unmerge(max(a, b), 'test'))                       # reversible

    def test_name_cross_reference_does_not_bridge(self):
        a = ingest(self.store, Record(source='sec', key='cik:1', kind='org', name='Acme Holdings, Inc.', ids=[Ident('CIK', '1', 'official', 'SEC')]))
        b = ingest(self.store, Record(source='msha', key='op:L1', kind='org', name='Acme Holdings, Inc.', ids=[Ident('MSHA_OPERATOR', 'L1', 'official', 'MSHA')]))
        ingest(self.store, Record(source='sec_13dg', key='x', kind='org', name='Acme Holdings, Inc.',
                                  ids=[Ident('CIK', '1', 'cross_reference', 'SEC EDGAR filer list (unique exact name)'), Ident('MSHA_OPERATOR', 'L1', 'cross_reference', 'name')]))
        self.assertNotEqual(self.store.canonical(a), self.store.canonical(b))
        self.assertTrue(self.store.candidates_of(min(a, b)) or self.store.candidates_of(max(a, b)))

    def test_conflicting_numbers_block_bridge(self):
        a, b = self.two()
        self.store.add_id(a, 'UK_CH', '11111111', 'test', 'official', 'Companies House', 'GB')
        ingest(self.store, Record(source='gleif', key='LEI:X1', kind='org', name='JAVELIN GLOBAL COMMODITIES (UK) LTD', jurisdiction='GB',
                                  ids=[Ident('LEI', 'X1', 'official', 'GLEIF'), Ident('UK_CH', '09489516', 'cross_reference', 'GLEIF (RA000585)', 'GB')]))
        self.assertNotEqual(self.store.canonical(a), self.store.canonical(b))   # a already has a different UK number


class TestEPACases(unittest.TestCase):
    def test_penalty_once_per_case_and_privacy(self):
        from engine.sources.epa_cases import EPACases
        tmp = tempfile.TemporaryDirectory()
        NL = chr(10)

        def csvs(header, rows):
            return ','.join(header) + NL + NL.join(','.join(r) for r in rows) + NL
        with zipfile.ZipFile(os.path.join(tmp.name, 'case_downloads.zip'), 'w') as z:
            z.writestr('CASE_ENFORCEMENTS.csv', csvs(['CASE_NUMBER', 'CASE_NAME', 'ACTIVITY_TYPE_DESC', 'ACTIVITY_STATUS_DESC', 'ACTIVITY_STATUS_DATE',
                                                      'ENF_OUTCOME_DESC', 'TOTAL_PENALTY_ASSESSED_AMT', 'STATE_CODE'],
                                                     [['C-1', 'PARCEL CO', 'Judicial', 'Closed', '10/17/2022', 'Consent Decree', '5300000', ''],
                                                      ['C-2', 'SMALL SHOP', 'Administrative - Formal', 'Closed', '01/05/2021', '', '', 'KY']]))
            z.writestr('CASE_PENALTIES.csv', csvs(['CASE_NUMBER', 'FED_PENALTY', 'PENALTY_COLLECTED_AMT'], [['C-1', '5300000', '5300000']]))
            z.writestr('CASE_FACILITIES.csv', csvs(['CASE_NUMBER', 'REGISTRY_ID'], [['C-1', '110000000001'], ['C-1', '110000000002'], ['C-1', '110000000002']]))
            z.writestr('CASE_DEFENDANTS.csv', csvs(['CASE_NUMBER', 'DEFENDANT_NAME'], [['C-1', '"Parcel Service, Inc."'], ['C-2', 'Jo Smith']]))
            z.writestr('CASE_ENFORCEMENT_CONCLUSIONS.csv', csvs(['CASE_NUMBER', 'SETTLEMENT_ENTERED_DATE'], [['C-1', '10/17/2022']]))
            z.writestr('CASE_LAW_SECTIONS.csv', csvs(['CASE_NUMBER', 'STATUTE_CODE'], [['C-1', 'RCRA']]))
        recs = {r.ids[0].value: r for r in EPACases(tmp.name, log=lambda *a: None).records()}
        c1, c2 = recs['C-1'], recs['C-2']
        f = c1.facts['epa_case']
        self.assertEqual((f['penalty_assessed_total'], f['facilities_covered']), (5300000.0, 2))
        self.assertEqual(sorted(x.other.ids[0].value for x in c1.rels), ['110000000001', '110000000002'])   # deduplicated
        self.assertEqual({x.start for x in c1.rels}, {'2022-10-17'})
        self.assertEqual(f['defendants_as_named'], ['Parcel Service, Inc.'])
        self.assertNotIn('Jo Smith', str(c2.facts))                                         # a person-looking name: counted only
        self.assertEqual(c2.facts['epa_case']['other_defendants_count'], 1)
        store = Store(os.path.join(tmp.name, 'c.sqlite'))
        for r in recs.values():
            ingest(store, r)
        store.commit()
        # the penalty lives on ONE case entity, linked to two facilities
        case = store.find_id('EPA_CASE', 'C-1')
        self.assertEqual(store.db.execute("SELECT COUNT(*) FROM relationship WHERE object=? AND type='subject_of_enforcement'", (case,)).fetchone()[0], 2)
        store.db.close()
        tmp.cleanup()


class TestFRSAffiliations(unittest.TestCase):
    def test_owner_operator_parent_priority_and_privacy(self):
        import csv as _csv
        import io as _io
        from engine.sources.frs_affiliations import FRSAffiliations
        tmp = tempfile.TemporaryDirectory()
        buf = _io.StringIO()
        w = _csv.writer(buf)
        w.writerow(['REGISTRY_ID', 'PGM_SYS_ACRNM', 'PGM_SYS_ID', 'AFFILIATION_TYPE', 'START_DATE', 'END_DATE', 'ORG_NAME', 'DUNS_NUMBER',
                    'PHONE_NUMBER', 'EMAIL_ADDRESS', 'STATE_CODE'])
        w.writerow(['F1', 'TRIS', 'T1', 'PARENT COMPANY', '', '', 'MARATHON PETROLEUM CORP', '968393996', '', '', ''])
        w.writerow(['F1', 'RCRAINFO', 'R1', 'OWNER', '01-JAN-59', '', 'ALASKA RAILROAD CORPORATION', '', '555-0100', 'a@b.example', 'AK'])
        w.writerow(['F1', 'RCRAINFO', 'R1', 'OWNER', '01-JAN-59', '', 'ALASKA RAILROAD CORPORATION', '', '', '', 'AK'])    # duplicate
        w.writerow(['F1', 'RCRAINFO', 'R2', 'OPERATOR', '', '', 'Pat Q Person', '', '555-0199', '', 'AK'])
        w.writerow(['F1', 'RCRAINFO', 'R3', 'MAILING ADDRESS', '', '', 'SOME MAILER LLC', '', '', '', 'AK'])
        w.writerow(['F2', 'RCRAINFO', 'R4', 'OWNER', '', '', 'NOT PRIORITY LLC', '', '', '', 'KY'])
        with zipfile.ZipFile(os.path.join(tmp.name, 'national_combined.zip'), 'w') as z:
            z.writestr('NATIONAL_ORGANIZATION_FILE.CSV', buf.getvalue())
        recs = list(FRSAffiliations(tmp.name, tmp.name, log=lambda *a: None, priority={'F1'}).records())
        self.assertEqual([r.ids[0].value for r in recs], ['F1'])                              # F2 not a priority facility
        f1 = recs[0]
        got = sorted((x.type, x.other.name, x.start) for x in f1.rels)
        self.assertEqual(got, [('owned_by', 'ALASKA RAILROAD CORPORATION', '1959-01-01'), ('reported_parent', 'MARATHON PETROLEUM CORP', None)])
        self.assertTrue(all(x.verification == 'self_reported' for x in f1.rels))
        self.assertEqual(f1.facts, {'frs_unnamed_owner_operator_count': 1})
        dump = str([vars(x.other) for x in f1.rels]) + str(f1.facts)
        for private in ('Pat Q Person', '555-0', 'a@b.example', 'SOME MAILER'):
            self.assertNotIn(private, dump)
        tmp.cleanup()


if __name__ == '__main__':
    unittest.main()


class TestAudit(unittest.TestCase):
    def test_clean_store_and_write_guards(self):
        from engine.audit import run
        with tempfile.TemporaryDirectory() as d:
            st = Store(os.path.join(d, 'a.sqlite'))
            a = ingest(st, Record(source='t', key='a', kind='org', name='Alpha Coal Company', ids=[Ident('LEI', 'A1', 'official', 'GLEIF')]))
            b = ingest(st, Record(source='t', key='b', kind='org', name='Beta Mining LLC', ids=[Ident('LEI', 'B1', 'official', 'GLEIF')]))
            st.add_rel(a, 'controlled_by', a, 't', 'high', 'official_record', start='2001-01-01')       # self-edge: skipped
            st.add_rel(a, 'controlled_by', b, 't', 'high', 'official_record', start='2001-01-01', end='')  # '' -> NULL
            st.commit()
            self.assertEqual(st.db.execute('SELECT COUNT(*) FROM relationship').fetchone()[0], 1)
            self.assertIsNone(st.db.execute('SELECT end FROM relationship').fetchone()[0])
            rep = run(st, log=lambda *x: None)
            self.assertEqual(rep['errors'], 0, [c for c in rep['checks'] if c['count']])
            st.db.close()
