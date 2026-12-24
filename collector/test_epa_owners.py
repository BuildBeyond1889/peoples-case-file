"""EPA owners and enforcement cases (epa_owners.py) and how families.py puts them on company pages."""
import csv, io, json, os, tempfile, unittest, zipfile

import epa_owners as P
import families
import national as N


def table(rows):
    s = io.StringIO()
    w = csv.DictWriter(s, sorted({k for r in rows for k in r}))
    w.writeheader()
    w.writerows(rows)
    return s.getvalue()


class Names(unittest.TestCase):
    def test_kept(self):
        for raw, want in (('ACME OIL CO', 'ACME OIL CO'), ('Acme Oil, Inc.', 'Acme Oil, Inc.'), ('ACME INC/JANE DOE', 'ACME INC'), ('ACME INC C/O JANE DOE', 'ACME INC'),
                          ('ACME INC, JANE DOE', 'ACME INC'), ('JANE DOE DBA ACME OIL LLC', 'ACME OIL LLC'), ('ACME LLC AND JANE DOE', 'ACME LLC'),
                          ('SMITH & CO, INC', 'SMITH & CO, INC'), ('ACME LLC ATTN: JANE DOE', 'ACME LLC'), ('CITY OF FLINT', 'CITY OF FLINT'), ('Harlan County', 'Harlan County'),
                          ('VANS Inc. (', 'VANS Inc.'), ('(4026) ACME SCHOOL SERVICES, LP', '(4026) ACME SCHOOL SERVICES, LP'), ('DOE FAMILY FARMS LLC', 'DOE FAMILY FARMS LLC'), ('US DEPARTMENT OF ENERGY', 'US DEPARTMENT OF ENERGY')):
            self.assertEqual(P.company_name(raw), want, raw)
            self.assertEqual(P.company_name(want), want)

    def test_withheld(self):
        for raw in ('JANE DOE', 'DOE, JANE', 'JANE DOE DBA DOE FARM', 'DOE FAMILY TRUST', 'JANE DOE TRUST', 'ESTATE OF JANE DOE', 'JANE DOE CO-OWNER', 'DOE, JANE CO-TRUSTEE',
                    'JANE CHURCH', 'JOHN PORT', 'JANE STATE', 'jane@acme.com INC', '', None, 'INC', 'JANE DOE ET AL', 'ACME INC 606-555-0100', 'DOE, JANE GROUP'):
            self.assertIsNone(P.company_name(raw), raw)


    def test_people_inside_a_company_name(self):
        for raw, want in (('ACME INC (JANE DOE)', 'ACME INC'), ('ACME INC JANE DOE', 'ACME INC'), ('ACME OIL CO., INC JANE Q. DOE, PRESIDENT', 'ACME OIL CO., INC'), ('Acme Inc. (Jane Doe - Owner)', 'Acme Inc.'),
                          ('ACME LLC (PROPERTY OWNER)', 'ACME LLC'), ('ACME INC AND JANE Q DOE', 'ACME INC'), ('ACME ASSOCIATES JANE DOE', 'ACME ASSOCIATES'), ('CITY OF FLINT - JANE DOE', 'CITY OF FLINT'),
                          ('JANE DOE - ACME INC', None), ('JANE DOE, ACME HOLDINGS, LLC', None), ('JANE DOE PRESIDENT - ACME INC', None), ('JANE DOE - REG AGENT - ACME INC', None), ('Ms. Jane Doe Acme Partnership', None),
                          ('JANE DOE (ACME INC)', None), ('DOE, JANE (FLINT CO COMMISSIONER)', None), ('ACME (JANE DOE) INC', None), ('COUNTY OF SAN DIEGO -JAMES DOE', 'COUNTY OF SAN DIEGO'), ('CITY OF ALBEMARLE BRANDON DOE', 'CITY OF ALBEMARLE'),
                          ('DEPT OF AIR FORCE ATT: BRIAN DOE', 'DEPT OF AIR FORCE'), ('JOHN DOE, ACME, INC.', None), ('CORP. STEVEN R. DOE', None), ('MIKE BANK', None), ('US ARMY CORP OF ENGINEERS - JOE DOE', 'US ARMY CORP OF ENGINEERS'), ('JOHN R. DOE -ACME INDUSTRIES INC', None)):
            self.assertEqual(P.company_name(raw), want, raw)

    def test_real_names_not_changed(self):
        for x in ('LIBERTY UTILITIES (PARK WATER) CORP', 'PHILIP ENVIRONMENTAL (NEW YORK) INC', 'BANK OF AMERICA', 'PACKAGING CORP OF AMERICA', 'WELLS FARGO BANK NA', 'HURON CO COMM', 'ANNE ARUNDEL CO PUBLIC SCHOOLS',
                  'BRE ENCINO OWNER LLC', 'WEST VIRGINIA - AMERICAN WATER COMPANY', 'CARVER COUNTY SHERIFF DEPT', 'WAYNE COUNTY DRAIN COMMISSIONER', 'WINTER GARDEN, FL, CITY OF', 'HIGHLAND PARK (CITY OF)',
                  'FRIEDE GOLDMAN OFFSHORE, LIMITED PARTNERSHIP', 'CASC LTD PARTNERSHIP', 'S & W FERTILIZER, SEED & CHEMICAL COMPANY, INC.', 'GUARDIAN PIPELINE, L.L.C.', 'GROUP HEALTH COOPERATIVE',
                  'TOWN OF JOHN DAY', 'CITY OF CARL JUNCTION', 'VERMONT (STATE OF)', 'JOHN C. DOE, DDS, INC', 'HANCOCK CO FISCAL COURT', 'FIRST STUDENT, INC. #12551'):
            self.assertEqual(P.company_name(x), x)

    def test_rule_runs_again_on_cached_rows(self):
        got = P.owners([['1', 'O', 'ACME INC (JANE DOE)', 'X'], ['1', 'P', 'Acme, Inc.', 'X'], ['1', 'O', 'JANE DOE - ACME INC', 'X'], ['2', 'O', 'ACME INC', 'X']], {'1'})
        self.assertEqual(got, {'1': [['1', 'OP', 'ACME INC', 'X']]})


class Owners(unittest.TestCase):
    def test_extract(self):
        base = {'PGM_SYS_ACRNM': 'RCRAINFO', 'AFFILIATION_TYPE': 'OWNER', 'END_DATE': '', 'PHONE_NUMBER': '606-555-0100', 'EMAIL_ADDRESS': 'jane@x.com', 'EIN': '12-3456789'}
        rows = [dict(base, REGISTRY_ID='1', ORG_NAME='ACME OIL INC'), dict(base, REGISTRY_ID='1', ORG_NAME='Acme Oil, Inc.', AFFILIATION_TYPE='OPERATOR'),
                dict(base, REGISTRY_ID='1', ORG_NAME='JANE DOE'), dict(base, REGISTRY_ID='1', ORG_NAME='OLD CO LLC', END_DATE='01-JAN-99'),
                dict(base, REGISTRY_ID='1', ORG_NAME='LATER CO LLC', END_DATE='01-JAN-40'), dict(base, REGISTRY_ID='2', ORG_NAME='BIG CORP', AFFILIATION_TYPE='PARENT COMPANY'),
                dict(base, REGISTRY_ID='2', ORG_NAME='MAIL CO', AFFILIATION_TYPE='MAILING ADDRESS')]
        b = io.BytesIO()
        with zipfile.ZipFile(b, 'w') as z:
            z.writestr(P.MEMBER, table(rows))
        got, st, sha = P.extract(zipfile.ZipFile(b), today='2026-12-23')
        self.assertEqual(sorted(got), [['1', 'O', 'LATER CO LLC', 'RCRAINFO'], ['1', 'OP', 'ACME OIL INC', 'RCRAINFO'], ['2', 'C', 'BIG CORP', 'RCRAINFO']])
        self.assertEqual((st['ended'], st['name_withheld'], len(sha)), (1, 1, 64))
        for bad in ('Jane', 'DOE', '555', '3456789', 'x.com'):
            self.assertNotIn(bad, json.dumps(got))
        self.assertEqual(list(P.owners(got, {'1'})), ['1'])


def case_zip(d):
    p = os.path.join(d, 'case_downloads.zip')
    e = {'ACTIVITY_TYPE_DESC': 'Administrative - Formal', 'ACTIVITY_STATUS_DESC': 'Closed', 'ACTIVITY_STATUS_DATE': '02/03/2020', 'FISCAL_YEAR': '2020', 'STATE_CODE': 'KY',
         'ENF_OUTCOME_DESC': 'Final Order With Penalty', 'CASE_NAME': 'IN THE MATTER OF JANE DOE'}
    with zipfile.ZipFile(p, 'w') as z:
        z.writestr('CASE_ENFORCEMENTS.csv', table([dict(e, CASE_NUMBER='04-1'), dict(e, CASE_NUMBER='04-2', ACTIVITY_TYPE_DESC='Judicial', FISCAL_YEAR='2024'), dict(e, CASE_NUMBER='04-3')]))
        z.writestr('CASE_PENALTIES.csv', table([{'CASE_NUMBER': '04-1', 'FED_PENALTY': '1000.4', 'ST_LCL_PENALTY': '0', 'TOTAL_SEP': '', 'COMPLIANCE_ACTION_COST': '5'}]))
        z.writestr('CASE_FACILITIES.csv', table([{'CASE_NUMBER': c, 'REGISTRY_ID': f} for c, f in (('04-1', '1'), ('04-1', '2'), ('04-1', '9'), ('04-2', '1'))]))
        z.writestr('CASE_DEFENDANTS.csv', table([{'CASE_NUMBER': '04-1', 'DEFENDANT_NAME': x} for x in ('ACME OIL INC', 'Acme Oil, Inc.', 'JANE DOE')] + [{'CASE_NUMBER': '04-3', 'DEFENDANT_NAME': 'ACME OIL INC'}]))
        z.writestr('CASE_ENFORCEMENT_CONCLUSIONS.csv', table([{'CASE_NUMBER': '04-1', 'SETTLEMENT_ENTERED_DATE': '01/02/2020', 'SETTLEMENT_LODGED_DATE': ''}]))
        z.writestr('CASE_LAW_SECTIONS.csv', table([{'CASE_NUMBER': '04-1', 'STATUTE_CODE': x} for x in ('CWA', 'CAA', 'CWA')]))
    return p


class Cases(unittest.TestCase):
    def setUp(self):
        self.out, self.loose, self.st = P.cases(case_zip(tempfile.mkdtemp()), {'1': '21095', '2': '54005'}, today='2026-12-23')

    def test_rows(self):
        ky = [dict(zip(P.CASE_COLS, r)) for r in self.out['21095']]
        self.assertEqual([r['case'] for r in ky], ['04-2', '04-1'])                    # newest first
        r = ky[1]
        self.assertEqual((r['court'], r['federal'], r['state_local'], r['cost'], r['laws'], r['settled'], r['status_date']), (0, 1000, None, 5, ['CAA', 'CWA'], '2020-01-02', '2020-02-03'))
        self.assertEqual((r['frs'], r['sites'], r['parties'], r['others']), (['1'], 3, ['ACME OIL INC'], 1))      # this county's site; the case covers 3
        self.assertEqual([x[1][0] for x in self.loose], ['04-3'])
        self.assertEqual(self.st['federal_penalties'], 1000)                             # once, though it covers two counties
        self.assertNotIn('Doe', json.dumps([self.out, self.loose]).title())

    def test_suppression(self):
        s = [{'id': 'P-1', 'status': 'confirmed', 'scope': 'record', 'fields': [], 'match': {'file': 'county.json', 'key': 'frs', 'value': '1'}}]
        d = {'fac': [], 'mines': [], 'tri': [], 'water': [], 'own': [['1', 'O', 'ACME OIL INC', 'X'], ['2', 'O', 'ACME OIL INC', 'X']], 'cases': self.out['21095']}
        d = N.suppress(d, s, {})
        self.assertEqual([r[0] for r in d['own']], ['2'])
        self.assertEqual([r[12] for r in d['cases']], [[], []])

    def test_company_pages(self):
        nodes = {'c-1': {'names': {'Acme Oil Inc'}, 'states': {'KY'}}, 'o-2': {'names': {'Big Oil LLC'}, 'states': {'KY'}}, 'o-3': {'names': {'Big Oil LLC'}, 'states': {'KY', 'WV'}}}
        site = lambda frs, name, st: {'frs': frs, 'owner': name, 'state': st}  # noqa: E731
        got = families.epa_link(nodes, [site('1', 'ACME OIL, INC.', 'KY'), site('2', 'Acme Oil Inc', 'WV'), site('3', 'Big Oil LLC', 'KY'), site('4', 'Big Oil LLC', 'WV')],
                                [{'case': 'A', 'year': 2020, 'parties': ['Acme Oil Inc', 'Big Oil LLC'], 'states': {'KY'}}, {'case': 'B', 'year': 2021, 'parties': ['Acme Oil Inc'], 'states': {'TX'}}], {})
        self.assertEqual({k: ([x['frs'] for x in v['sites']], [x['case'] for x in v['cases']]) for k, v in got.items()}, {'c-1': (['1'], ['A']), 'o-3': (['4'], [])})
        self.assertNotIn('states', got['c-1']['cases'][0])
        got = families.epa_link(nodes, [], [{'case': 'A', 'year': 2020, 'parties': ['Aaa Inc', 'Acme Oil Inc'], 'states': {'KY'}}], {})
        self.assertEqual(got['c-1']['cases'][0]['parties'], ['Acme Oil Inc', 'Aaa Inc'])       # its own name first


class LastGood(unittest.TestCase):
    def test_owners_fall_back(self):
        import gzip, json, os, tempfile, time
        from unittest import mock
        import epa_owners as E
        with tempfile.TemporaryDirectory() as t, mock.patch.object(E, 'Remote', side_effect=RuntimeError('down')):
            with self.assertRaises(RuntimeError):
                E.owners_download(t)
            p = os.path.join(t, 'frs_owners.json.gz')
            with gzip.open(p, 'wt', encoding='utf-8') as f:
                json.dump({'rows': [['1', 'O', 'Acme Inc', 'X']], 'stats': {}, 'sha256': 'a', 'modified': 'b'}, f)
            old = time.time() - 20 * 86400
            os.utime(p, (old, old))
            rows, _, src = E.owners_download(t)
            self.assertEqual((len(rows), src['pulled'][:10]), (1, time.strftime('%Y-%m-%d', time.gmtime(old))))      # it says how old it is
            os.utime(p, (1, 1))
            with self.assertRaises(RuntimeError):
                E.owners_download(t)


if __name__ == '__main__':
    unittest.main()
