import csv, os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'home')]
import epa_owners  # noqa: E402
import meat  # noqa: E402
import sec_cases  # noqa: E402
import seccases  # noqa: E402

CTY = {'05007': {'state': 'AR', 'name': 'Benton County'}, '09190': {'state': 'CT', 'name': 'Western Connecticut'}}


class Areas:
    def containing(self, x, y):
        return ['09190']


class Meat(unittest.TestCase):
    def test_pack_and_build(self):
        a = [dict(establishment_id=str(i), establishment_number=f'P{i}', establishment_name=n, street='1 Main', city='Rogers', state=s, phone='555', grant_date='2001-02-03', size=z, latitude='41', longitude='-73', fips_code=f, dbas='Jane Doe')
             for i, n, s, z, f in ((1, 'Acme Poultry, Inc.', 'AR', 'Large', '5007'), (2, 'Jane Doe', 'AR', 'Very Small', '05007'), (3, 'Acme Meats LLC', 'CT', 'N / A', ''))]
        b = [dict({c: 'NA' for c in meat.GRADES.values()}, establishment_id=str(i), poultry_slaughter='Yes' if i == 1 else '', slaughter_volume_category='5.0' if i == 1 else '', processing_volume_category='',
                  category_start_date='2025-11-02', category_end_date='2026-10-31', chicken_parts_category='3' if i == 1 else '') for i in (1, 2, 3)]
        with tempfile.TemporaryDirectory() as d:
            for n, r in (('a', a), ('b', b)):
                with open(os.path.join(d, n), 'w', encoding='utf-8', newline='') as fh:
                    w = csv.DictWriter(fh, list(r[0]))
                    w.writeheader()
                    w.writerows(r)
            rows, s, e = meat.pack(os.path.join(d, 'a'), os.path.join(d, 'b'), CTY, Areas())
        self.assertEqual((s, e), ('2025-11-02', '2026-10-31'))
        for v in ('Doe', 'Main', '555', '-73'):          # no person, address, phone or place on the map is kept
            self.assertNotIn(v, repr(rows))
        listed, out, counts, st = meat.build([dict(zip(meat.KEEP, r)) for r in rows], CTY)
        x = dict(zip(meat.ALL_COLS, out[0]))
        self.assertEqual((x['name'], x['grades'], x['worst'], x['over'], x['kills'], x['size'], x['does']), ('Acme Poultry, Inc.', 'P3', 3, 1, 5, 'L', 'P'))
        self.assertEqual(counts['05007'], {'meat_total': 2, 'meat_slaughter': 1, 'meat_large': 1, 'meat_over': 1, 'meat_graded': 1, 'meat_private': 1})
        self.assertEqual((len(listed['05007']), len(listed['09190']), st['withheld']), (1, 1, 1))


class Sec(unittest.TestCase):
    def test_names(self):
        for text, want in (
                ('Jane Quimby Doe and Acme Trading Companies, LLC', ['Acme Trading Companies, LLC']),
                ('Jane R. Doe; Acme Lending, LLC; Zed Licensing, Inc.; and Business Funding, LLC, Relief Defendant.', ['Acme Lending, LLC', 'Zed Licensing, Inc.']),
                ('Acme Lending, LLC and, as relief defendants, Zed Inc. and Ace Inc.', []),
                ('Acme Energy Corp., John F. Doe, Jr., Zed Equities Inc., and Jane T. Doe', ['Acme Energy Corp.', 'Zed Equities Inc.']),
                ('Stifel, Nicolaus &amp; Company, Incorporated', ['Stifel, Nicolaus & Company, Incorporated']),
                ('Smith Research and Trading, LLC', []),
                ('Zed MC, LLC d/b/a Ace Capital, Jane P. Doe', ['Zed MC, LLC']),
                ('Jane Doe', [])):
            self.assertEqual(sec_cases.names(text), want, text)

    def test_rows_and_cases(self):
        row = ('<tr class="pr-list-page-row"><td><time datetime="{d}T17:00:00Z">x</time></td><td><div class=\'release-view__respondents\'><a href=\'{u}\'>{w}</a></div>'
               '<span class="view-table_subfield_label">Release No.</span> <span class="view-table_subfield_value">{r}</span><span class="view-table_subfield_label">File Number:</span> <span class="view-table_subfield_value">3-1</span></td></tr>')
        d = seccases.N.TODAY[:4]
        page = row.format(d=f'{int(d) - 1}-02-03', u='/files/a.pdf', w='Acme Inc. and Jane Doe', r='34-1') + row.format(d=f'{int(d) - 1}-05-03', u='https://elsewhere.example/b', w='Acme Inc.', r='34-2')
        got = sec_cases.rows(page, 'A')
        self.assertNotIn('Doe', repr(got))
        out, st = seccases.build(dict(zip(sec_cases.COLS, r)) for r in got)
        x = dict(zip(seccases.ALL_COLS, out[0]))
        self.assertEqual((len(out), x['releases'], x['date'][5:], x['url'], x['admin'], x['state']), (1, 2, '05-03', None, 1, ''))     # one file, one case

    def test_shared_numbers(self):
        r = [dict(release=str(i), file=f) for i, f in enumerate(('3-2', '3-1', '3-1, 3-2', '3-9', None))]
        self.assertEqual(sorted((f, len(v)) for f, v in seccases.cases(r)), [('3-1', 3), ('3-9', 1), ('4', 1)])


class PersonAnd(unittest.TestCase):
    def test_rule(self):
        for v in ('JAMES DOE AND ACME FARMS LLC', 'Mary K. Doe & Acme Inc'):
            self.assertIsNone(epa_owners.company_name(v), v)
        for v in ('JAMES DOE AND SONS INC', 'Acme Land and Cattle Co', 'JOHN DEERE AND COMPANY'):
            self.assertEqual(epa_owners.company_name(v), v)


if __name__ == '__main__':
    unittest.main()
