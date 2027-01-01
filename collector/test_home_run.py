"""home/run.py: a file left blank by a power cut is never published."""
import gzip, importlib.util, os, subprocess, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))


class Repair(unittest.TestCase):
    def test_blank_files(self):
        spec = importlib.util.spec_from_file_location('home_run', os.path.join(HERE, '..', 'home', 'run.py'))
        run = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(run)
        with tempfile.TemporaryDirectory() as t:
            def put(n, b):
                os.makedirs(os.path.join(t, 'sec', 'c'), exist_ok=True)
                with open(os.path.join(t, 'sec', 'c', n), 'wb') as f:
                    f.write(b)

            def git(*a):
                subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-c', 'core.autocrlf=false', *a], cwd=t, check=True, capture_output=True)
            put('1.json', b'{"a":1}')
            put('2.json', b'{"a":2}')
            put('f.json.gz', gzip.compress(b'[1]'))
            git('init', '-q')
            git('add', '-A')
            git('commit', '-q', '-m', 'x')
            put('1.json', b'\0' * 7)                # was good: put back
            put('3.json', b'\0' * 9)                # never good: left out
            put('f.json.gz', gzip.compress(b'[1]')[:9])
            put('4.json.part', b'{')
            self.assertEqual([sorted(x) for x in run.repair(t)], [['sec/c/1.json', 'sec/c/f.json.gz'], ['sec/c/3.json']])
            self.assertEqual(sorted(os.listdir(os.path.join(t, 'sec', 'c'))), ['1.json', '2.json', 'f.json.gz'])
            with open(os.path.join(t, 'sec', 'c', '1.json'), 'rb') as f:
                self.assertEqual(f.read(), b'{"a":1}')
            self.assertEqual(run.repair(t), ([], []))


if __name__ == '__main__':
    unittest.main()
