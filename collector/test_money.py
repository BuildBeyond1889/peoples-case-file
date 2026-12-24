import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import money as M  # noqa: E402
import lda as L  # noqa: E402


def usas_row(name, state, amt, parent=None, parent_uei=None):
    return [name, parent, parent_uei, state, amt, 2, 0, [['Department of Energy', amt]], [[amt, 'https://x/award', 'DOE', 'work', 'A1']]]


class MoneyLink(unittest.TestCase):
    def setUp(self):
        self.nodes = {
            'c-1': {'names': {'Acme Coal LLC'}, 'states': {'KY'}},
            'p-acme': {'names': {'ACME COAL LLC'}, 'states': {'KY'}},          # joined with c-1
            'c-2': {'names': {'Twin Mining Inc'}, 'states': {'WV'}},
            'c-3': {'names': {'Twin Mining Inc'}, 'states': {'WV'}},          # a different company, same name and state
            'c-4': {'names': {'Delta Corp'}, 'states': {'PA'}},
        }
        self.groups = {'c-1': {'lead': 'c-1'}, 'p-acme': {'lead': 'c-1'}}
        self.usas = {(2025, 'contracts'): {'meta': {}, 'rec': {
            'U1': usas_row('ACME COAL, LLC', 'KY', 1000.0),
            'U2': usas_row('ACME COAL LLC', 'OH', 50.0),                       # wrong state: not tied
            'U3': usas_row('TWIN MINING INC', 'WV', 10.0),                     # fits two companies: dropped
            'U4': usas_row('ACME SUB INC', 'TN', 70.0, 'ACME COAL LLC', 'U1'),  # SAM child
            'U5': usas_row('ACME COAL LLC', 'KY', 5.0),                        # a second registration, same name+state
            'U6': usas_row('DELTA CORPORATION', 'DE', 9.0),                    # state only from SEC (incorporated DE)
        }}}
        self.corp = {'c-4': {'sec': {'inc': 'DE', 'hq': 'PITTSBURGH, PA'}}}

    def test_usas(self):
        out, st = M.link(self.nodes, self.corp, self.groups, usas=self.usas)
        got = {k: sorted(r['uei'] for r in v['usas']['recipients']) for k, v in out.items()}
        self.assertEqual(got['c-1'], ['U1', 'U5'])
        self.assertEqual(got['p-acme'], ['U1', 'U5'])          # same company: allowed on both pages
        self.assertNotIn('c-2', got)
        self.assertNotIn('c-3', got)
        self.assertEqual(got['c-4'], ['U6'])
        kids = [r['uei'] for r in out['c-1']['usas']['sam_children']]
        self.assertEqual(kids, ['U4'])
        self.assertIn("same legal name ('acme coal llc')", out['c-1']['usas']['recipients'][0]['why'])

    def test_pages_that_are_only_a_name(self):
        bare = lambda nm, *st: {'names': {nm}, 'states': set(st)}
        names = {'w-acme': bare('Acme Coal LLC', 'KY', 'OH'), 'w-twin': bare('Twin Mining Inc', 'WV'), 'w-sub': bare('Acme Sub Inc', 'TN'), 'e-sub': bare('Acme Sub LLC', 'TN'), 'e-far': bare('Delta Corp', 'TX')}
        out, st = M.link(self.nodes, self.corp, self.groups, usas=self.usas, names=names)
        got = {k: sorted(r['uei'] for r in v['usas']['recipients']) for k, v in out.items()}
        # U1 and U5 stay with the mine company; U2 is in a state only the name page has; U3 fits two companies and is offered to nobody
        self.assertEqual(got, {'c-1': ['U1', 'U5'], 'p-acme': ['U1', 'U5'], 'c-4': ['U6'], 'w-acme': ['U2'], 'w-sub': ['U4']})
        before, _ = M.link(self.nodes, self.corp, self.groups, usas=self.usas)
        self.assertEqual({k: out[k] for k in before}, before)                    # company pages don't change
        cl = {'9': {'id': '9', 'name': 'Acme Sub', 'state': 'TN', 'ppb': None, 'years': {}}}
        self.assertEqual(M.link({}, {}, {}, lda=cl, names=names)[0], {})         # the looser lobbying step is not for these

    def test_contact_details_dropped(self):
        self.usas[(2025, 'contracts')]['rec']['U1'][8] = [[1000.0, 'https://x', 'DOE', 'PARTS. POC: J DOE EMAIL: j@x.gov', 'A1']]
        out, _ = M.link(self.nodes, self.corp, self.groups, usas=self.usas)
        top = [t for r in out['c-1']['usas']['recipients'] for t in r['top']]
        self.assertTrue(top and all(t['what'] is None or '@' not in t['what'] for t in top))

    def test_fec_and_lda(self):
        fec = {'pacs': {'C1': {'id': 'C1', 'name': 'ACME COAL PAC', 'connected': 'ACME COAL LLC', 'state': 'KY',
                               'cycles': {'2026': {'receipts': 10.0, 'disbursed': 5.0, 'through': None, 'to_candidates': 4.0,
                                                   'by_party': {'REP': 4.0}, 'top': [['H1', 4.0]]}}},
                        'C2': {'id': 'C2', 'name': 'DELTA PAC', 'connected': 'DELTA CORP', 'state': 'NY', 'cycles': {}}},
               'cands': {'H1': ['DOE, JANE', 'REP', 'H', 'KY', '05']}}
        rows = [dict(zip(L.COLS, r)) for r in [
            ['a', 'Q1', 2025, 'first_quarter', '2025-04-01', 9, 'FIRM LLP', 77, 'ACME COAL LLC', 'KY', 'KY', False, 20000.0, None, ['ENG'], 'u1'],
            ['b', '1A', 2025, 'first_quarter', '2025-05-01', 9, 'FIRM LLP', 77, 'ACME COAL LLC', 'KY', 'KY', False, 30000.0, None, ['ENV'], 'u2'],
            ['c', 'Q2', 2025, 'second_quarter', '2025-07-01', 9, 'FIRM LLP', 77, 'ACME COAL LLC', 'KY', 'KY', False, None, None, [], 'u3'],
        ]]
        # load() keeps the amendment over the report it amends
        best = {}
        for r in rows:
            k = (r['reg_id'], r['client_id'], r['year'], r['period'])
            if k not in best or r['posted'] > best[k]['posted']:
                best[k] = r
        cl = M.lda_clients(list(best.values()))
        out, st = M.link(self.nodes, self.corp, self.groups, fec=fec, lda=cl)
        self.assertEqual([p['id'] for p in out['c-1']['fec']], ['C1'])
        self.assertNotIn('fec', out.get('c-4', {}))           # PAC in NY, company tied to PA/DE: not tied
        y = out['c-1']['lda'][0]['years']['2025']
        self.assertEqual((y['amt'], y['reports'], y['under_5k']), (30000.0, 2, 1))
        self.assertEqual(out['c-1']['fec'][0]['cycles']['2026']['top'][0]['name'], 'DOE, JANE')

    def test_lobbying_names_and_totals(self):
        import families as F
        self.assertEqual(L.registrant_name('JANE Q DOE'), L.UNNAMED)
        for ok in ('SMITH & DOE', 'DOE STRATEGIES', 'DOE PARTNERS', 'DOE LAW PLLC'):
            self.assertEqual(L.registrant_name(ok), ok)
        base = [2025, 'first_quarter', '2025-04-01']
        rows = [dict(zip(L.COLS, r)) for r in [
            ['a', 'Q1', *base, 9, 'JANE Q DOE', 77, 'ACME COAL LLC', 'KY', 'KY', False, 20000.0, None, [], 'u1'],
            ['b', 'Q1', *base, 8, 'ACME COAL LLC', 78, 'ACME COAL, LLC AND AFFILIATED CORPORATIONS', 'KY', 'KY', True, None, 90000.0, [], 'u2'],
        ]]
        out, _ = M.link(self.nodes, self.corp, self.groups, lda=M.lda_clients(rows))
        self.assertEqual({c['id'] for c in out['c-1']['lda']}, {77, 78})     # the "and affiliated" filing is found
        self.assertNotIn('JANE', str(out))
        fam = F.family_money([out['c-1'], out['p-acme']])['lda']
        self.assertEqual((fam['in_house'], fam['firms']), ({'2025': 90000.0}, {'2025': 20000.0}))  # not added together

    def test_stored_copy_has_no_names_or_contacts(self):
        import json
        import tempfile
        base = [2025, 'first_quarter', '2025-04-01']
        rows = [['a', 'Q1', *base, 9, 'JANE Q DOE', 77, 'ACME COAL LLC 555-555-0100', 'KY', 'KY', False, 20000.0, None, [], 'u1'],
                ['b', 'Q1', *base, 8, 'ACME', 78, 'ACME COAL LLC', 'KY', 'KY', True, None, 9.0, [], 'u2'],
                ['c', 'Q1', *base, 7, 'DOE STRATEGIES', 79, 'JOHN DOE', 'KY', 'KY', False, 9.0, None, [], 'u3']]
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, 'lda'))
            p = os.path.join(t, 'lda', 'filings-2025.jsonl')
            with open(p, 'w', encoding='utf-8') as fh:
                fh.writelines(json.dumps(r) + '\n' for r in rows)
            self.assertEqual(L.prune(t), 1)
            with open(p, encoding='utf-8') as fh:
                got = [dict(zip(L.COLS, json.loads(x))) for x in fh]
        self.assertEqual([(g['registrant'], g['client']) for g in got], [(L.UNNAMED, 'ACME COAL LLC'), ('ACME', 'ACME COAL LLC')])

    def test_company_without_a_company_word_is_kept_only_when_on_the_site(self):
        import json
        import tempfile
        rows = [[u, 'Q1', 2025, 'first_quarter', '2025-04-01', 9, 'DOE STRATEGIES', i, name, 'IL', 'IL', False, 9.0, None, [], 'u']
                for i, (u, name) in enumerate([('a', 'ABBOTT LABORATORIES'), ('b', 'JOHN DOE'), ('c', 'Pat Roe'),
                                               ('d', 'Abbott Laboratories and its subsidiaries'), ('e', 'ABBOTT'),
                                               ('f', 'BOEING'), ('g', 'Adams County'), ('h', 'Vance Terminal')])]
        meta = {'cols': {'mines': ['controller', 'controller_person', 'operator', 'operator_person'], 'tri': ['parent']}}
        county = {'mines': [['John Doe', 1, 'Vance Terminal Inc', 0]],
                  'tri': [['BOEING CO'], ['ADAMS COUNTY CO'], ['ABBOTT LABORATORIES'], ['JOHN DOE'], [None]]}
        with tempfile.TemporaryDirectory() as t:
            for d in ('lda', 'c', 'empty/c'):
                os.makedirs(os.path.join(t, d))
            for f, v in (('meta.json', meta), ('c/17097.json', county), ('empty/meta.json', meta)):
                with open(os.path.join(t, f), 'w', encoding='utf-8') as fh:
                    json.dump(v, fh)
            p = os.path.join(t, 'lda', 'filings-2025.jsonl')
            with open(p, 'w', encoding='utf-8') as fh:
                fh.writelines(json.dumps(r) + '\n' for r in rows)
            with self.assertRaises(SystemExit):                    # missing county files stop the step
                L.site_companies(os.path.join(t, 'empty'))
            keep = L.site_companies(t)
            self.assertNotIn('john doe', keep)                     # an individual in the mine records is never kept
            self.assertEqual(L.prune(t, keep), 5)
            with open(p, encoding='utf-8') as fh:
                self.assertEqual([json.loads(x)[0] for x in fh], ['a', 'd', 'f'])

    def test_lobbying_report_without_the_legal_form(self):
        self.assertEqual([M.stem(M.EN.legal_key(x)) for x in ('General Dynamics Corp.', 'Merck & Co., Inc.', 'Acme', 'YKK Corp of America')],
                         ['general dynamics', 'merck', 'acme', 'ykk corp of america'])
        page = lambda name, st: {'names': {name}, 'states': {st}}  # noqa: E731
        nodes = {'p-gd': page('GENERAL DYNAMICS CORP', 'VA'), 'p-ti': page('TWIN INC', 'WV'), 'p-tl': page('TWIN LLC', 'WV'),
                 'p-e': page('EXACT', 'OH'), 'p-ei': page('EXACT INC', 'OH'), 'c-ad': page('Adams County Co', 'CO'),
                 'o-jd': page('John Doe Inc', 'KY'), 'c-ve': page('Vance Energy Inc', 'WV')}
        cl = {i: {'id': i, 'name': n, 'state': st, 'ppb': None, 'years': {}} for i, n, st in [
            (1, 'GENERAL DYNAMICS', 'VA'), (2, 'General Dynamics', 'TX'), (3, 'TWIN', 'WV'), (4, 'EXACT', 'OH'),
            (5, 'ADAMS COUNTY', 'CO'), (6, 'JOHN DOE', 'KY'), (7, 'Vance Energy', 'WV'), (8, 'GENERAL DYNAMICS LLC', 'VA')]}
        out, _ = M.link(nodes, {}, {}, lda=cl)
        self.assertEqual({k: [c['id'] for c in v['lda']] for k, v in out.items()}, {'p-gd': [1], 'p-e': [4], 'c-ve': [7]})
        self.assertIn('leaves off the legal form', out['p-gd']['lda'][0]['why'][0])
        self.assertNotIn('leaves off', out['p-e']['lda'][0]['why'][0])

    def test_fiscal_years(self):
        import datetime as dt
        self.assertEqual(M.fiscal_years(dt.date(2026, 12, 20)), [2025, 2026, 2027])
        self.assertEqual(M.fiscal_years(dt.date(2026, 9, 30)), [2024, 2025, 2026])


if __name__ == '__main__':
    unittest.main()
