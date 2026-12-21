import os, sys, unittest, urllib.error
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collect


class HostOutage(unittest.TestCase):
    def setUp(self):
        collect._host_fails.clear()

    def test_dead_host_is_skipped_after_repeated_failures(self):
        calls = []

        def down(req, timeout=None):
            calls.append(req.full_url)
            raise urllib.error.HTTPError(req.full_url, 502, 'Proxy Error', {}, None)
        with mock.patch('urllib.request.urlopen', down), mock.patch('time.sleep'):
            for i in range(collect.DOWN_AFTER):
                with self.assertRaises(urllib.error.HTTPError):
                    collect.fetch('https://down.example/x', {'p': i})
            n = len(calls)
            self.assertEqual(n, collect.DOWN_AFTER * 5)
            with self.assertRaises(urllib.error.HTTPError) as cm:
                collect.fetch('https://down.example/y')
            self.assertEqual(len(calls), n)            # no request sent
            self.assertEqual(cm.exception.code, 503)

    def test_success_resets_the_count(self):
        class R:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return b'ok'
        collect._host_fails['up.example'] = collect.DOWN_AFTER - 1
        with mock.patch('urllib.request.urlopen', lambda req, timeout=None: R()), mock.patch('time.sleep'):
            self.assertEqual(collect.fetch('https://up.example/z')[1], b'ok')
        self.assertEqual(collect._host_fails['up.example'], 0)


if __name__ == '__main__':
    unittest.main()
