"""Offline regressions for the live sample and the fictional reconnect trace."""
import contextlib
import copy
import importlib.util
import io
import json
import os
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

try:
    from websockets.exceptions import ConnectionClosedOK
    from websockets.sync.client import connect
    from websockets.sync.server import serve
except ImportError:
    connect = None


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
LAB = EXAMPLES / "websocket-replay"


def load_example(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


live = load_example("websocket_stream", EXAMPLES / "websocket_stream.py")
replay = load_example("replay", LAB / "replay.py")
TRACE = json.loads((LAB / "session.json").read_text())
ROW = TRACE[1]["frame"]["data"][0]
FIRST = ROW["last_update"]


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.selection = replay.SelectedMoneyline()
        self.selection.observe(TRACE[0])

    def rows(self, *rows):
        return self.selection.observe({
            "connection": 1, "action": "frame",
            "frame": {"type": "odds_update", "sport_key": replay.SPORT, "data": list(rows)},
        })

    def test_each_fictional_step(self):
        s = replay.SelectedMoneyline()
        first = (-115, 105, FIRST)
        second = (-120, 110, FIRST + 6000)
        expected = [
            ("Waiting for a matching observation", None), ("Observed price", first),
            ("Ignored duplicate", first), ("Observed price", second),
            ("Heartbeat", second), ("Connection closed", None),
            ("Waiting for a matching observation", None),
            ("Ignored callback from inactive connection", None),
            ("No matching price observed in this frame", None),
            ("Observed price", (-115, 105, FIRST + 12000)),
            ("Connection closed", None), ("Ignored callback from inactive connection", None),
        ]
        self.assertEqual(len(TRACE), len(expected))
        for index, (entry, pair) in enumerate(zip(TRACE, expected), 1):
            with self.subTest(step=index):
                result = s.observe(entry)
                self.assertEqual((result, s.quote), pair)

    def test_unrelated_selections_and_bad_prices(self):
        for changes in [
            {"bookmaker": "elsewhere"}, {"market_key": "spreads"}, {"period_key": "Q1"},
            {"sport_key": "icehockey_nhl"}, {"event_id": "other"}, {"kind": "prop"},
            {"home_team": "another"}, {"away_team": "other"}, {"home_ml": True},
            {"away_ml": None}, {"home_ml": 0}, {"last_update": None},
        ]:
            with self.subTest(changes=changes):
                self.rows(dict(ROW, **changes))
                self.assertIsNone(self.selection.quote)

    def test_empty_partial_does_not_withdraw_an_observation(self):
        self.rows(ROW)
        frame = copy.deepcopy(TRACE[8]["frame"])
        self.selection.observe({"connection": 1, "action": "frame", "frame": frame})
        self.assertEqual(self.selection.quote, (-115, 105, FIRST))

    def test_older_price_does_not_overwrite_newer_or_revive_removal(self):
        self.rows(ROW, dict(ROW, home_ml=-125, last_update=FIRST + 5), ROW)
        self.assertEqual(self.selection.quote, (-125, 105, FIRST + 5))
        self.rows(dict(ROW, available=False, action="remove", last_update=FIRST + 10), ROW)
        self.assertIsNone(self.selection.quote)

    def test_price_can_return_after_a_change(self):
        self.rows(ROW, dict(ROW, home_ml=-125, last_update=FIRST + 5),
                  dict(ROW, last_update=FIRST + 10))
        self.assertEqual(self.selection.quote, (-115, 105, FIRST + 10))

    def test_conflicting_row_clock_cannot_pick_a_winner(self):
        self.rows(ROW, dict(ROW, home_ml=-135))
        self.assertIsNone(self.selection.quote)
        self.rows(dict(ROW, last_update=FIRST + 1))
        self.assertEqual(self.selection.quote, (-115, 105, FIRST + 1))

    def test_reopen_callback_does_not_reactivate_closed_connection(self):
        self.selection.observe(TRACE[5])
        self.selection.observe(TRACE[0])
        self.selection.observe(TRACE[1])
        self.assertIsNone(self.selection.active_connection)
        self.assertIsNone(self.selection.quote)


class LiveSampleTests(unittest.TestCase):
    def test_connected_does_not_claim_a_price_or_echo_payload(self):
        self.assertEqual(live.frame_summary('{"type":"connected","key":"private-test"}'),
                         "Connected. No price in this acknowledgement.")

    @unittest.skipIf(connect is None, "install the ws extra for transport tests")
    def test_received_close_codes_on_one_local_connection_each(self):
        for code, hint in [(4001, "Business"), (4002, "idle connections"),
                           (4003, "missing"), (1008, "API key"), (4004, "allowance"),
                           (4005, "request"), (1013, "unavailable"),
                           (1000, "ended normally"), (4999, "unrecognized")]:
            with self.subTest(code=code):
                observed = []

                def handler(ws):
                    observed.append(ws.request.headers["X-API-Key"])
                    ws.close(code=code, reason="private-test / fake URL / Business")

                with serve(handler, "127.0.0.1", 0) as server:
                    worker = threading.Thread(target=server.serve_forever)
                    worker.start()
                    try:
                        def local_connect(url, **options):
                            port = server.socket.getsockname()[1]
                            return connect(f"ws://127.0.0.1:{port}/", **options)

                        output = io.StringIO()
                        with patch.dict(os.environ, {"PARLAY_API_KEY": "dummy-token"}), \
                                patch("websockets.sync.client.connect", side_effect=local_connect) as dial, \
                                contextlib.redirect_stderr(output), contextlib.redirect_stdout(output):
                            self.assertEqual(live.main(["basketball_nba"]), 1)
                        dial.assert_called_once()
                    finally:
                        server.shutdown()
                        worker.join(timeout=5)
                        self.assertFalse(worker.is_alive())
                self.assertEqual(observed, ["dummy-token"])
                message = output.getvalue()
                self.assertIn(str(code), message)
                self.assertIn(hint, message)
                self.assertIn("No reconnect", message)
                self.assertNotIn("private-test", message)
                self.assertNotIn("dummy-token", message)
                if code != 4001:
                    self.assertNotIn("Business", message)

    @unittest.skipIf(connect is None, "install the ws extra for transport tests")
    def test_client_sent_code_is_not_a_server_refusal(self):
        from websockets.exceptions import ConnectionClosedError
        from websockets.frames import Close

        error = ConnectionClosedError(None, Close(4001, "private-test"), None)
        output = io.StringIO()
        with patch.dict(os.environ, {"PARLAY_API_KEY": "private-test"}), \
                patch("websockets.sync.client.connect", side_effect=error) as dial, \
                contextlib.redirect_stderr(output), contextlib.redirect_stdout(output):
            self.assertEqual(live.main(["basketball_nba"]), 1)
        dial.assert_called_once()
        self.assertIn("No reconnect", output.getvalue())
        for detail in ("4001", "Business", "private-test"):
            self.assertNotIn(detail, output.getvalue())

    def test_distinct_frame_kinds_and_private_malformed_data(self):
        cases = [
            ('{"type":"odds_update","data":[{}]}', "Odds update: 1 returned rows."),
            ('{"type":"initial_state","data":[],"snapshot_complete":false}', "declared partial"),
            ('{"type":"initial_state","data":[],"snapshot_complete":true}', "declared complete"),
            ('{"type":"initial_state","data":[],"snapshot_complete":1}', "completeness unspecified"),
            ('{"type":"heartbeat","note":"dummy-secret"}', "Heartbeat."),
            ("dummy-secret", "Unreadable frame."), ("[]", "Unexpected frame shape."),
            ('{"type":"odds_update","data":{}}', "Unexpected row collection."),
            ('{"type":["dummy-secret"]}', "Other stream frame."),
        ]
        for raw, expected in cases:
            with self.subTest(raw=raw):
                result = live.frame_summary(raw)
                self.assertIn(expected, result)
                self.assertNotIn("dummy-secret", result)

    @unittest.skipIf(connect is None, "install the ws extra for transport tests")
    def test_key_and_frame_limit_checked_before_connect(self):
        with patch("websockets.sync.client.connect") as open_socket, contextlib.redirect_stderr(io.StringIO()):
            for key in ("", " ", "dummy\nkey"):
                with patch.dict(os.environ, {"PARLAY_API_KEY": key}):
                    self.assertEqual(live.main(["basketball_nba"]), 2)
            for extra in (["--frames", "0"], ["--frames", "51"]):
                with self.assertRaises(SystemExit):
                    live.main(["basketball_nba"] + extra)
            open_socket.assert_not_called()

    @unittest.skipIf(connect is None, "install the ws extra for transport tests")
    def test_connection_failure_is_redacted_and_single_attempt(self):
        output = io.StringIO()
        with patch.dict(os.environ, {"PARLAY_API_KEY": "private-test"}), \
                patch("websockets.sync.client.connect", side_effect=TimeoutError("private-test")) as dial, \
                contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            self.assertEqual(live.main(["basketball_nba"]), 1)
        dial.assert_called_once()
        self.assertNotIn("private-test", output.getvalue())

    @unittest.skipIf(connect is None, "install the ws extra for transport tests")
    def test_real_loopback_handshake_filter_and_graceful_close(self):
        observed = []
        closed = threading.Event()

        def handler(ws):
            observed.append((ws.request.path, ws.request.headers["X-API-Key"]))
            for entry in TRACE[1:5]:
                ws.send(json.dumps(entry["frame"]))
            try:
                ws.recv(timeout=5)
            except ConnectionClosedOK:
                closed.set()

        output = io.StringIO()
        with serve(handler, "127.0.0.1", 0) as server:
            worker = threading.Thread(target=server.serve_forever)
            worker.start()
            try:
                def local_connect(url, **options):
                    dest = urlsplit(url)
                    self.assertEqual((dest.scheme, dest.netloc), ("wss", "parlay-api.com"))
                    self.assertNotIn("private-test", url)
                    port = server.socket.getsockname()[1]
                    return connect(f"ws://127.0.0.1:{port}{dest.path}?{dest.query}", **options)

                with contextlib.redirect_stdout(output):
                    live.stream(local_connect, "basketball_nba", "event / 5", "private-test", 4)
                self.assertTrue(closed.wait(timeout=5))
            finally:
                server.shutdown()
                worker.join(timeout=5)
                self.assertFalse(worker.is_alive())
        self.assertEqual(observed, [("/ws/odds/basketball_nba?event_id=event+%2F+5", "private-test")])
        rendered = output.getvalue()
        self.assertIn("Initial state: 1", rendered)
        self.assertEqual(rendered.count("Odds update:"), 2)
        self.assertIn("Heartbeat.", rendered)
        self.assertNotIn("private-test", rendered)


if __name__ == "__main__":
    unittest.main()
