import csv, io, os, sys, tempfile, unittest, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import raises as K  # noqa: E402


def row(**k):
    return dict({'file': '021-1', 'acc': 'A1', 'cik': '0000123', 'first': '2025-01-02', 'last': '2025-03-04', 'name': 'Acme Robots, Inc.', 'city': 'HARLAN', 'state': 'KY', 'zip': '40831', 'group': 'Other Technology', 'fund': '', 'offered': None, 'sold': 5, 'investors': 2, 'nonacc': 0,
                 'insiders': 0, 'rule': '06b'}, **k)


class Raises(unittest.TestCase):
    def test_build(self):
        rows = [row(), row(acc='A2', name='Jane Doe'), row(acc='A3', name='Doe Family Partners LP'), row(acc='A4', name='Big Fund LP', group='Pooled Investment Fund', sold=30_000_000), row(acc='A5', name='Small Fund LP', group='Pooled Investment Fund'),
                row(acc='A6', name='Far Ltd', state='X0', zip='')]
        listed, out, counts, st = K.build(rows, {'40831': '21095'}, {'21095': {'state': 'KY'}})
        self.assertEqual(counts['21095'], {'raise_total': 4, 'raise_sold': 15, 'raise_funds': 1, 'raise_companies': 3, 'raise_private': 2})
        self.assertEqual([r[0] for r in listed['21095']], ['A4', 'A1'])
        self.assertNotIn('Doe', repr(listed) + repr(out))
        self.assertEqual([(r[2], r[K.ALL_COLS.index('state')]) for r in out][-1], ('Far Ltd', ''))
        self.assertEqual(st['small_funds'], 1)
        self.assertEqual(K.build([row(sold=999_999_750_000)], {'40831': '21095'}, {'21095': {'state': 'KY'}})[2]['21095']['raise_sold'], 0)

    def test_reduce(self):                              # an amendment replaces the first filing; people's tables are never needed
        with tempfile.TemporaryDirectory() as t:
            ini = os.path.join(t, 'settings.ini')
            with open(ini, 'w') as fh:
                fh.write(f'contact_email = a@example.org\ndata_dir = {t}\n')
            old = os.environ.get('PCF_SETTINGS')
            os.environ['PCF_SETTINGS'] = ini
            sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'home'))
            try:
                import form_d
                import sec_national
                sec_national.LOG.close()
            finally:
                os.environ.pop('PCF_SETTINGS') if old is None else os.environ.update(PCF_SETTINGS=old)

            def tsv(rows):
                s = io.StringIO()
                w = csv.DictWriter(s, list(rows[0]), delimiter='\t')
                w.writeheader()
                w.writerows(rows)
                return s.getvalue()
            of = {'INDUSTRYGROUPTYPE': 'Other', 'INVESTMENTFUNDTYPE': '', 'TOTALOFFERINGAMOUNT': 'Indefinite', 'TOTALNUMBERALREADYINVESTED': '3', 'NUMBERNONACCREDITEDINVESTORS': '', 'GROSSPROCEEDSUSED_DOLLARAMOUNT': '10', 'FEDERALEXEMPTIONS_ITEMS_LIST': '06b, 3C'}
            iss = {'IS_PRIMARYISSUER_FLAG': 'YES', 'CIK': '0000000009', 'ENTITYNAME': 'Acme, Inc.', 'STREET1': '1 Main St', 'CITY': 'Harlan', 'STATEORCOUNTRY': 'KY', 'ZIPCODE': '40831-1234', 'ISSUERPHONENUMBER': '6065550100'}
            p = os.path.join(t, 'q.zip')
            with zipfile.ZipFile(p, 'w') as z:
                z.writestr('Q/FORMDSUBMISSION.tsv', tsv([{'ACCESSIONNUMBER': a, 'FILE_NUM': '021-7   ', 'FILING_DATE': d, 'TESTORLIVE': 'LIVE'} for a, d in (('A', '01-JAN-2025'), ('B', '05-MAR-2025'))]))
                z.writestr('Q/ISSUERS.tsv', tsv([dict(iss, ACCESSIONNUMBER=a) for a in 'AB']))
                z.writestr('Q/OFFERING.tsv', tsv([dict(of, ACCESSIONNUMBER=a, TOTALAMOUNTSOLD=s) for a, s in (('A', '1'), ('B', '20'))]))
            got = [dict(zip(form_d.COLS, r)) for r in form_d.reduce([p])]
        self.assertEqual([(g['acc'], g['first'], g['last'], g['sold'], g['offered'], g['insiders'], g['zip'], g['rule']) for g in got], [('B', '2025-01-01', '2025-03-05', 20, None, 10, '40831', '06b')])
        self.assertFalse([x for x in ('Main', '6065550100') if x in repr(got)])
        h = form_d.hide([[row(**{'name': n}).get(k) for k in form_d.COLS] for n in ('Acme Robots, Inc.', 'Jane Doe')])
        self.assertEqual([[r[form_d.COLS.index(k)] for k in ('name', 'cik', 'zip')] for r in h], [['Acme Robots, Inc.', '0000123', '40831'], [None, None, '40831']])


if __name__ == '__main__':
    unittest.main()
