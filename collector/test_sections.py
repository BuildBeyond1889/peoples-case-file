import json, os, re, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import families  # noqa: E402
import osha  # noqa: E402
import osha_companies  # noqa: E402
from sections import SECT  # noqa: E402

SITE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'site')


class Sections(unittest.TestCase):
    def test_letters(self):
        """One search letter per kind of record: two kinds sharing one showed mines under Nonprofits (found 2027-01-01)."""
        with open(os.path.join(SITE, 'nat.js'), encoding='utf-8') as fh:
            t = re.search(r'const HAS = \{(.*)\};', fh.read())[1]
        own = re.findall(r"\b([A-Za-z]): '", t)
        with open(os.path.join(SITE, 'sect.js'), encoding='utf-8') as fh:
            js = dict(re.findall(r"sub: '(\w+)', letter: '(\w)'", fh.read()))
        every = own + list(js.values())
        self.assertEqual(len(own), 14)
        self.assertEqual(len(every), len(set(every)), sorted(every))
        self.assertEqual(js, {v[0]: v[1] for v in SECT.values() if v[0] in js})
        self.assertEqual(len({v[0] for v in SECT.values()}), len(SECT))
        self.assertLessEqual(set(SECT), set(families.LABOR))

    def test_company_page_words(self):
        """Every kind of record in sect.js has its line for the short version of a company page, and a place in the order of topics."""
        with open(os.path.join(SITE, 'sect.js'), encoding='utf-8') as fh:
            js = fh.read()
        with open(os.path.join(SITE, 'nat.js'), encoding='utf-8') as fh:
            order = re.findall(r"'(\w+)'", re.search(r'const ORDER = \[(.*)\];', fh.read())[1])
        kinds = re.findall(r"^  const (\w+) = \{\n    sub: '", js, re.M)
        self.assertEqual(len(kinds), len(re.findall(r"^    sub: '", js, re.M)))
        self.assertEqual(len(kinds), len(re.findall(r'^    top: \(r\) => \[', js, re.M)))
        self.assertLessEqual(set(kinds), set(order))

    def test_name_only_section(self):
        """A section without county files still gets its folder, and the page-linking step gets through it."""
        with tempfile.TemporaryDirectory() as d:
            nat = os.path.join(d, 'nat')
            os.makedirs(os.path.join(nat, 'c'))
            for p, v in (('counties.json', {'rows': [['05007', 'Benton', 'AR']]}), ('c/05007.json', {'counts': {}}), ('meta.json', {k: {} for k in ('cols', 'sources', 'stats', 'bytes', 'suppressions_applied', 'rules')})):
                with open(os.path.join(nat, p), 'w', encoding='utf-8') as fh:
                    json.dump(v, fh)
            osha.publish(nat, d, 'trade', 'tr', {}, [], {}, ['name'], ['name'], {'trade_total': 0}, {}, {'listed': 0}, 'x')
            self.assertEqual(osha_companies.mark(nat, 'tr', 'trade', ['name'], lambda n, s: None, set()), 0)


if __name__ == '__main__':
    unittest.main()
