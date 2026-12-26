import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import families, osha_companies as OC, plants as P  # noqa: E402

COLS = {k: i for i, k in enumerate(P.COLS)}


def gen(code, unit, who, tech, mw, own='S', uid='1', **x):
    return dict({'Utility ID': uid, 'Utility Name': who, 'Plant Code': str(code), 'State': 'KY', 'County': 'Harlan', 'Generator ID': unit, 'Technology': tech, 'Ownership': own, 'Nameplate Capacity (MW)': str(mw),
                 'Status': 'OP', 'Operating Year': '1980', 'Planned Retirement Year': ' ', 'Current Year': '2028'}, **x)


def plant(code, name, **x):
    return dict({'Plant Code': str(code), 'Plant Name': name, 'State': 'KY', 'County': 'Harlan', 'Latitude': '36', 'Longitude': '-83', 'Ash Impoundment?': 'N', 'Ash Impoundment Status': ''}, **x)


def make(**x):
    eia = {'running': [gen(1, 'A', 'Acme Power LLC', 'Conventional Steam Coal', 300, 'J'), gen(1, 'B', 'Acme Power LLC', 'Natural Gas Fired Combustion Turbine', 100, 'S', **{'Planned Retirement Year': '2030'}),
                       gen(2, '1', 'Jane Doe', 'Solar Photovoltaic', 2, uid='2'), gen(3, '1', 'Harlan', 'Conventional Hydroelectric', 3, uid='3')],
           'planned': [gen(1, 'C', 'Acme Power LLC', 'Batteries', 50, Status='U'), gen(4, '1', 'Acme Power LLC', 'Solar Photovoltaic', 20.5, Status='P')],
           'plants': [plant(1, 'Big Fork', **{'Ash Impoundment?': 'Y', 'Ash Impoundment Status': 'OP'}), plant(2, 'Doe Farm'), plant(3, 'Mill Dam'), plant(4, 'James Smith Solar')],
           'owners': [{'Plant Code': '1', 'Generator ID': 'A', 'Owner Name': 'Beta Energy Inc', 'Ownership ID': '9', 'Percent Owned': '0.5'}, {'Plant Code': '1', 'Generator ID': 'A', 'Owner Name': 'John Smith', 'Ownership ID': '', 'Percent Owned': '0.5'}],
           'types': {'1': 'Q', '2': 'COM', '3': 'M'}}
    eia.update(x)
    listed, named, counts, st = P.build(eia, {1: (1000.0, 900.4, 2.04, 3.0), 4: (5.0, 5.0, 5.0, 5.0)}, lambda s, c, lon, lat: '21095')
    return {r[0]: {k: r[i] for k, i in COLS.items()} for r in listed['21095']}, [dict(zip(P.ALL_COLS, r)) for r in named], counts['21095'], st


class Plants(unittest.TestCase):
    def test_build(self):
        r, named, c, st = make()
        a = r[1]
        self.assertEqual((a['title'], a['name'], a['fuels'], a['mw'], a['ash'], a['co2'], a['so2']), ('Big Fork', 'Acme Power LLC', [['coal', 300], ['gas', 100]], 400, 'OP', 900, 2.0))
        self.assertEqual((a['new'], a['new_mw'], a['retire']), ([['battery', 50, 2028, 1]], 50, [2030, 100]))
        self.assertEqual(a['owners'], [['Beta Energy Inc', 0.375, None], ['Acme Power LLC', 0.25, 'Q']])      # John Smith's part is left unnamed
        self.assertEqual((c['plant_sites'], c['plant_total'], c['plant_planned'], c['plant_mw'], c['plant_fossil_mw'], c['plant_new_mw'], c['plant_private']), (3, 4, 2, 405, 400, 70.5, 1))
        self.assertEqual((r[4]['mw'], r[4]['co2'], st['planned_only']), (0, None, 1))                          # not running: another year's figures aren't its own
        self.assertEqual([x['share'] for x in named if x['name'] == 'Beta Energy Inc'], [0.375])
        self.assertEqual([(x['run_mw'], x['own_mw'], x['co2']) for x in named if x['id'] == '1' and x['name'] == 'Beta Energy Inc'], [(0, 150, 0)])

    def test_people_are_not_named(self):
        r, named, _, _ = make()
        self.assertEqual((r[2]['name'], r[2]['title'], r[2]['otype'], r[2]['owners']), (None, None, None, []))
        self.assertNotIn('Doe', str(r) + str(named))
        self.assertNotIn('Smith', str(named) + str(r[1]))
        self.assertEqual((r[3]['name'], r[3]['otype']), ('Harlan', 'M'))           # EIA files it as a city utility
        big = P.namer({'Jane Doe Solar': 500, 'Red Hill Clean Energy': 100, 'Small Hill Clean Energies': 5}, {})
        self.assertEqual([big(x) for x in ('Jane Doe Solar', 'Red Hill Clean Energy', 'Small Hill Clean Energies')], [None, 'Red Hill Clean Energy', None])
        r, _, _, _ = make(plants=[plant(1, 'Big Fork'), plant(2, 'Doe Farm'), plant(3, 'James Smith Hydro'), plant(4, 'x')])
        self.assertIsNone(r[3]['title'])                                            # a small plant named after a person

    def test_check_rule(self):
        self.assertTrue(P.may_show('Harlan', 'M') and P.may_show('Acme Power LLC') and P.may_show('PacifiCorp', 'I') and P.may_show('RWE Clean Energy', 'Q'))
        self.assertFalse(P.may_show('Jane Doe', 'Q') or P.may_show('Jane Doe Solar', 'COM') or P.may_show('Jane Doe', None) or P.may_show('Jane Doe', ''))

    def test_fuel(self):
        self.assertEqual([P.fuel(x) for x in ('Coal Integrated Gasification Combined Cycle', 'Other Natural Gas', 'Petroleum Coke', 'Hydroelectric Pumped Storage', 'Solar Thermal with Energy Storage', 'Offshore Wind Turbine', 'Landfill Gas',
                                              'Municipal Solid Waste', 'Batteries', 'Other Gases', '')], ['coal', 'gas', 'oil', 'hydro', 'solar', 'wind', 'biomass', 'biomass', 'battery', 'other', 'other'])

    def test_newest_workbook(self):
        page = '<a href="/x/egrid2022_data.xlsx"><a href="https://www.epa.gov/y/egrid2023_data_rev1.xlsx"><a href="/y/egrid2023_data_rev2.xlsx"><a href="/y/egrid2023_data_metric_rev2.xlsx">'
        self.assertEqual(P.newest_egrid(page), (2023, 'https://www.epa.gov/y/egrid2023_data_rev2.xlsx'))
        self.assertRaises(RuntimeError, P.newest_egrid, '<p>gone</p>')

    def test_company_pages(self):
        _, named, _, _ = make()
        v = families.labor_sort([x for x in named if x['name'] == 'Acme Power LLC'], 'plant')
        self.assertEqual([x['id'] for x in v], ['1', '4'])
        b = families.osha_block(v, 1, 'plant')
        self.assertEqual((b['total'], b['run'], b['run_mw'], b['own_mw'], b['co2'], len(b['rows'])), (2, 1, 400, 100, 900, 1))
        g = OC.gather(plant=[('acme power llc', 'Acme Power LLC', x) for x in v])
        self.assertEqual([len(p['plant']) for p in g.values()], [2])


if __name__ == '__main__':
    unittest.main()
