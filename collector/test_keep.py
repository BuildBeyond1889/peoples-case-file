"""keep.sh: the last good copies survive between runs, and raw files are never among them."""
import os, re, shutil, subprocess, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
BASH = shutil.which('bash') if os.name != 'nt' else next((p for p in (r'C:\Program Files\Git\bin\bash.exe',) if os.path.exists(p)), None)


@unittest.skipUnless(BASH, 'needs bash')
class Keep(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as t:
            def put(p, s, when=1700000000):
                p = os.path.join(t, *p.split('/'))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, 'w') as f:
                    f.write(s)
                os.utime(p, (when, when))

            def run(*a):
                subprocess.run([BASH, os.path.join(HERE, 'keep.sh').replace('\\', '/'), *a], cwd=t, check=True, capture_output=True)
            good = ['osha_build.json.gz', 'frs_owners.json.gz', 'labor/2026-01.json.gz', 'wells/KS_sums.json.gz']
            for g in good:
                put('cache/' + g, g)
            for raw in ('big.csv', 'osha_rows.json.gz', 'wells/KS.zip', 'wells/WY.json.gz'):
                put('cache/' + raw, 'raw')
            put('start/wells/WY_sums.json.gz', 'starter')
            put('start/wells/KS_sums.json.gz', 'older')
            run('restore', 'keep', 'fresh', 'start')                              # nothing saved yet: only the starters
            self.assertTrue(os.path.exists(os.path.join(t, 'fresh', 'wells', 'WY_sums.json.gz')))
            run('save', 'keep', 'cache')
            self.assertEqual(sorted(os.path.relpath(os.path.join(d, f), os.path.join(t, 'keep')).replace('\\', '/') for d, _, fs in os.walk(os.path.join(t, 'keep')) for f in fs), sorted(good))
            run('restore', 'keep', 'next', 'start')
            with open(os.path.join(t, 'next', 'wells', 'KS_sums.json.gz')) as f:
                self.assertEqual(f.read(), 'wells/KS_sums.json.gz')               # a saved copy beats a starter
            self.assertEqual(int(os.path.getmtime(os.path.join(t, 'next', 'osha_build.json.gz'))), 1700000000)      # its age still counts

    def test_the_path_never_changes(self):
        with open(os.path.join(HERE, '..', '.github', 'workflows', 'national.yml'), encoding='utf-8') as f:
            s = f.read()
        self.assertRegex(s, r"uses: actions/cache@v4\s+with:\s+path: nat-keep\s+key: keep-")
        self.assertLess(s.index('keep.sh restore'), s.index('collector/osha.py nat'))
        self.assertGreater(s.index('keep.sh save'), max(m.start() for m in re.finditer(r'collector/\w+\.py nat --cache', s)))


if __name__ == '__main__':
    unittest.main()
