import os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import national  # noqa: E402
import raw_archive  # noqa: E402


class RawArchive(unittest.TestCase):
    def test_only_approved(self):
        """A file with people in it never goes up, even if it is still on disk and its note says it is published."""
        with tempfile.TemporaryDirectory() as d:
            for f in ('a.zip', 'b.csv', 'c.json'):
                open(os.path.join(d, f), 'w').close()
            src = {'msha_mines': {'file': 'a.zip'}, 'oig': {'file': 'b.csv', 'raw_published': True}, 'state_tx': {'file': 'c.json', 'raw_published': True}, 'tri': {'file': 'gone.csv'}, 'echo': {'file': '../a.zip'}, 'fec': {}}
            self.assertEqual(raw_archive.pick(src, d), ['a.zip'])

    def test_people_sources_stay_out(self):
        for k in ('sdwa', 'epa_cases', 'osha_insp', 'osha_inj', 'whd', 'nh_own', 'hc_own_h', 'oig', 'state_tx', 'state_ct', 'reg_ct', 'phmsa_enf', 'eia860'):
            self.assertNotIn(k, national.PUBLISHED_RAW)


if __name__ == '__main__':
    unittest.main()
