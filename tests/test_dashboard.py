"""Exercise the downloadable file without an API key, a browser or an odds request."""
from contextlib import redirect_stderr, redirect_stdout
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO, StringIO
from pathlib import Path
import sys
from threading import Thread
from urllib.request import urlopen
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

FILE = Path(__file__).resolve().parents[1] / "examples" / "odds_dashboard.py"


class Dashboard(unittest.TestCase):
    def setUp(self):
        spec = spec_from_file_location("dashboard", FILE)
        self.app = module_from_spec(spec)
        spec.loader.exec_module(self.app)

    def test_estimate_stays_offline(self):
        for minutes, hours, days, credits in [(1, 6, 30, '10,800'), (15, 6, 30, '720'),
                                               (5, 6, 30, '2,160'), (60, 24, 31, '744')]:
            out = StringIO()
            with patch.object(sys, 'argv', ['dash', '--minutes', str(minutes), '--estimate', str(hours), str(days)]), \
                 patch.object(self.app, 'HTTPServer') as server, patch.object(self.app, 'fetch') as fetch, \
                 patch.dict(self.app.os.environ, {}, clear=True), redirect_stdout(out):
                self.assertEqual(self.app.main(), 0)
            self.assertIn(credits + ' credits', out.getvalue())
            server.assert_not_called()
            fetch.assert_not_called()

    def test_no_stale_rows_after_refusal(self):
        for code in [401, 403, 429, 503]:
            self.app.cache.update(at=None, events=[{'home_team': 'Old'}])
            refusal = HTTPError('https://example.invalid', code, '', {}, BytesIO(b'private body'))
            with patch.object(self.app, 'fetch', side_effect=refusal):
                self.app.refresh('dummy')
            self.assertIsNone(self.app.cache['events'])
            page = self.app.render(self.app.cache['events'], self.app.cache['note'])
            self.assertNotIn(b'private body', page)
            self.assertIn(str(code).encode(), page)
            self.assertNotIn(b'http-equiv=refresh', page)
            self.assertNotIn(b'No NBA games', page)

    def test_timeout_stops_auto_refresh(self):
        with patch.object(self.app, 'fetch', side_effect=TimeoutError('private detail')):
            self.app.refresh('dummy')
        page = self.app.render(self.app.cache['events'], self.app.cache['note'])
        self.assertNotIn(b'http-equiv=refresh', page)
        self.assertNotIn(b'private detail', page)

    def test_reload_shares_the_displayed_interval(self):
        with patch.object(self.app.time, 'monotonic', side_effect=[0, 899, 900]), \
             patch.object(self.app, 'fetch', return_value=([], {'x-requests-last':'1'})) as fetch:
            for expected in (1, 1, 2):
                self.app.refresh('dummy', 900)
                self.assertEqual(fetch.call_count, expected)
        page = self.app.render([], self.app.cache['note'], 900)
        self.assertIn(b'http-equiv=refresh content=900', page)
        self.assertIn(b'No NBA games', page)

    def test_last_credit_still_shows_result_but_stops(self):
        rows = [{'home_team':'A', 'away_team':'B', 'bookmakers':[{'title':'Sample', 'markets':[
            {'outcomes':[{'name':'A','price':115}]}]}]}]
        with patch.object(self.app, 'fetch', return_value=(rows, {'x-requests-remaining':'0'})):
            self.app.refresh('dummy')
        page = self.app.render(self.app.cache['events'], self.app.cache["note"], empty_balance=self.app.cache["empty_balance"])
        self.assertIn(b'A 115', page)
        self.assertNotIn(b'http-equiv=refresh', page)
        self.assertIn(b'/dashboard/billing', page)

    def test_invalid_inputs_make_no_request(self):
        for flags in ['--minutes 0', '--minutes 7', '--estimate 25 3', '--estimate 1 0',
                      '--estimate 1 32', '--estimate 0 1']:
            with patch.object(sys, 'argv', ['dash', *flags.split()]), redirect_stderr(StringIO()), \
                 patch.object(self.app, 'HTTPServer') as server, patch.object(self.app, 'fetch') as fetch:
                with self.assertRaises(SystemExit) as ex:
                    self.app.main()
                self.assertEqual(ex.exception.code, 2)
                server.assert_not_called()
                fetch.assert_not_called()

    def test_loopback_shares_request_and_does_not_send_key_to_browser(self):
        with self.app.HTTPServer(('127.0.0.1', 0), self.app.Page) as server, \
             patch.object(self.app, 'fetch', return_value=([], {})) as fetch:
            server.seconds = 900
            server.key = 'private-example'
            thread = Thread(target=server.serve_forever, args=(0.02,))
            thread.start()
            try:
                for _ in range(2):
                    with urlopen(f'http://127.0.0.1:{server.server_port}/', timeout=3) as response:
                        self.assertEqual(response.headers['Cache-Control'], 'no-store')
                        page = response.read()
                        self.assertIn(b'http-equiv=refresh content=900', page)
                        self.assertIn(b'4 credits per hour', page)
                        self.assertNotIn(server.key.encode(), page)
                fetch.assert_called_once_with(server.key)
            finally:
                server.shutdown()
                thread.join()


if __name__ == '__main__':
    unittest.main()
