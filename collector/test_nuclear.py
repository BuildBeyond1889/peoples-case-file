import io, json, os, sys, unittest, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import families, nuclear as H, osha_companies as OC

CELL = '<td>{}</td>'


def table(rows, before=''):
    return '<main>' + before + '<table>' + ''.join('<tr>' + ''.join(c if c.startswith('<td') else CELL.format(c) for c in r) + '</tr>' for r in rows) + '</table></main>'


class Nuclear(unittest.TestCase):
    def act(self, *c):
        return H.action('materials', [CELL.format(x) for x in c])

    def test_action(self):
        a = self.act('EA-03-187<br>Acme Testing, Inc., TX', '<a href="/docs/ML1.pdf">NOVCP<br>(SL II)</a> $ 5,500', '7/9/2003', 'Mr. John Smith did it')
        self.assertEqual((a['id'], a['name'], a['state'], a['date'], a['type'], a['sev'], a['fine'], a['link']), ('EA-03-187', 'Acme Testing, Inc.', 'TX', '2003-07-09', 'F', 'SL II', 5500, '/docs/ML1.pdf'))
        a = self.act('Acme Testing, South Dakota EAF-RIV-2025-0049 / EA-24-133', 'NOV (White)', 'October 19, 2023', '')
        self.assertEqual((a['id'], a['name'], a['state'], a['sev'], a['type'], a['date']), ('EA-RIV-2025-0049', 'Acme Testing', 'SD', 'White', 'N', '2023-10-19'))
        self.assertEqual([self.act('EA-01-001 X Inc', w, '01/01/2001', '')['sev'] for w in ('NOV (SLIII)', 'NOV (Yellow/White/SLIII)', 'NOV (SL 3)', 'NOV (SL II & III)', 'NOV')], ['SL III', 'Yellow, White, SL III', 'SL III', 'SL II, SL III', None])
        self.assertEqual([self.act('EA-01-001 X Inc', w, '01/01/2001', '')['fine'] for w in ('NOVCP $110,000 Withdrawal', 'NOVCP (SL III) $5,500 CPORDER $5,500', 'NOVCP (SL I) $6,000 NOVCP (SL III) $3,000')], [0, 5500, 9000])
        self.assertIsNone(self.act('Name', 'Type', 'Date', 'Text'))
        a = self.act('Acme Testing, Inc., TX', 'NOV (SL III)', '06/30/2015', '')
        self.assertEqual((a['name'], a['state'], a['id'][:8]), ('Acme Testing, Inc.', 'TX', 'EA-none/'))
        self.assertIsNone(H.day('03/08/004'))
        self.assertEqual([H.docket(x) for x in ('050-00313', '05000313', '50-423', '052-0026', '05200025')], ['313', '313', '423', '5226', '5225'])

    def test_rowspan(self):
        g = H.tables(table([['<td rowspan="2">A</td>', 'x'], ['y']]))[0][1]
        self.assertEqual([[H.text(c) for c in r] for r in g], [['A', 'x'], ['A', 'y']])

    def test_build(self):
        units = table([['<a href="/x/pali">Palisades</a><br>05000255', 'DPR-20', 'PWR', '5 miles S of South Haven, MI', 'Holtec Palisades, LLC', '3']])
        decom = table([['Pilgrim', 'PNPS', '05000293', 'DPR-35', 'x', 'Plymouth, MA']])
        fuel = table([['NFS [70-143 (07000143)]', 'Erwin, TN', 'Reports']])
        rx = table([['EA-05-001 Palisades', 'NOVCP (SL II) $60,000', '01/02/2005', ''], ['EA-05-001 Palisades', 'CPORDER $60,000', '03/02/2005', '']], 'Palisades - Docket No. 050-00255')
        mat = table([['EA-99-001 Acme Testing, Inc., TX', 'NOVCP (SL III) $500', '01/02/1999', ''], ['EA-99-001 Acme Testing, Inc., TX', 'CPORDER $500', '05/02/1999', ''], ['', 'ORDER', '01/02/2000', ''], ['EA-98-007 Gone Testing, Inc., TX', 'ORDER', '01/02/1998', ''], ['EA-98-007 Gone Testing, Inc., TX', 'Withdrawal', '03/02/1998', ''], ['EA-99-002 Jane Q. Doe, M.D., PA', 'NOV (SL III)', '01/02/1999', 'Jane Q. Doe']])
        fc = table([['EA-10-001 Nuclear Fuel Services, Inc., TN', 'NOV (SL III)', '01/02/2010', '']])
        eia = {1715: {'state': 'MI', 'county': 'Van Buren', 'lon': 0, 'lat': 0, 'units': {'1': 800.0}, 'owners': [('Holtec Palisades LLC', 0.75, '1'), ('Salt River Project', 0.25, '1')]}}
        m = {'UpdatedDate': 'x', 'ActionMatrixColumns': [{'LicenseeResponse': None, 'RegulatoryResponse': {'DocketNum': '05000255'}}]}
        listed, named, counts, st = H.build(units, decom, fuel, m, {'reactor': [rx], 'fuel': [fc], 'materials': [mat]}, eia, lambda *a: '26159')
        p = dict(zip(H.COLS, listed['26159'][0]))
        self.assertEqual((p['title'], p['name'], p['column'], p['actions'], p['serious'], p['fined']), ('Palisades', 'Holtec Palisades, LLC', 2, 2, 1, 60000))         # proposed, then ordered: one fine
        self.assertEqual(p['owners'], [['Holtec Palisades, LLC', 'W', '75%', None], ['Salt River Project', 'W', '25%', None]])
        self.assertEqual(dict(zip(H.COLS, listed['25023'][0]))['kind'], 'D')
        f = dict(zip(H.COLS, listed['47171'][0]))
        self.assertEqual((f['name'], f['named_on'], f['actions']), ('Nuclear Fuel Services, Inc.', '2010-01-02', 1))
        n = [dict(zip(H.ALL_COLS, r)) for r in named]
        self.assertEqual(sorted((r['name'], r['site'], r['roles'], r['type']) for r in n if r['name'].startswith(('Acme', 'Holtec'))), sorted([('Acme Testing, Inc.', 0, None, 'F'), ('Acme Testing, Inc.', 0, None, 'F'), ('Acme Testing, Inc.', 0, None, 'O'), ('Holtec Palisades, LLC', 1, 'OW', None)], key=str))
        self.assertEqual(sum(r['counted'] for r in n), 500)
        self.assertNotIn('Gone', json.dumps(named))
        self.assertNotIn('Doe', json.dumps([listed, named]))
        self.assertEqual((st['names_withheld'], counts['26159']['nuke_watched']), (1, 1))
        b = families.osha_block(families.labor_sort([r for r in n if r['name'].startswith('Nuclear Fuel')], 'nuke'), 100, 'nuke')
        self.assertEqual((b['total'], b['viol'], b['site'], b['states'], b['rows'][0][b['cols'].index('site')]), (2, 1, 1, ['TN'], 1))
        g = OC.gather(nuke=[('acme testing inc', 'Acme Testing, Inc.', dict(n[0], state=''))])
        self.assertEqual([v['states'] for v in g.values()], [set()])

    def test_xlsx(self):
        ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
        b = io.BytesIO()
        with zipfile.ZipFile(b, 'w') as z:
            z.writestr('xl/workbook.xml', f'<workbook {ns} xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="a" r:id="r1"/></sheets></workbook>')
            z.writestr('xl/_rels/workbook.xml.rels', '<Relationships><Relationship Id="r1" Target="worksheets/sheet1.xml"/></Relationships>')
            z.writestr('xl/sharedStrings.xml', f'<sst {ns}><si><t>Plant Code</t></si><si><r><t>Sta</t></r><r><t>te</t></r></si></sst>')
            z.writestr('xl/worksheets/sheet1.xml', f'<worksheet {ns}><sheetData><row><c r="A1" t="inlineStr"><is><t>title</t></is></c></row><row><c r="A2" t="s"><v>0</v></c><c r="C2" t="s"><v>1</v></c></row><row><c r="A3"><v>46</v></c><c r="C3" t="inlineStr"><is><t>AL</t></is></c></row></sheetData></worksheet>')
        self.assertEqual(list(H.records(b.getvalue())), [{'Plant Code': '46', '': '', 'State': 'AL'}])


if __name__ == '__main__':
    unittest.main()
