import csv
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from capture import record

BASE = Path(__file__).parent
URL = "https://parlay-api.com/v1/try/basketball_nba/odds"


class Response(io.BytesIO):
    def __init__(self, body, status=200, length=None):
        super().__init__(body)
        self.status = status
        self.headers = {"Content-Length": str(len(body) if length is None else length)}


def demo(events):
    return {"demo": True, "sport_key": "basketball_nba", "events_returned": len(events), "events": events}


def fixture():
    book = {"key": "north", "markets": [{"key": "h2h", "last_update": "2025-12-31T23:59:59.1230000Z",
            "outcomes": [{"name": "Owls", "price": -110}, {"name": "Foxes", "price": 105}]}]}
    return demo([{"id": "demo-game", "sport_key": "basketball_nba", "home_team": "Owls",
                  "away_team": "Foxes", "bookmakers": [book, {**book, "key": "south"}]}])


class CaptureTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.parent = Path(temp.name)

    def capture(self, data, **response_options):
        response = Response(json.dumps(data).encode(), **response_options)
        def measured():
            self.assertEqual(response.tell(), len(response.getvalue()))
            return 1767225600000000001
        with patch("capture.build_opener") as opener, patch("capture.time.time_ns", measured), \
                patch.dict(os.environ, {"PARLAY_API_KEY": "dummy", "PARLAYAPI_KEY": "dummy"}):
            opener.return_value.open.return_value = response
            try:
                return record(self.parent)
            finally:
                opener.return_value.open.assert_called_once()
                request = opener.return_value.open.call_args.args[0]
                self.assertEqual(request.full_url, URL)
                self.assertEqual(request.get_method(), "GET")
                self.assertEqual(set(dict(request.header_items())), {"Accept", "User-agent"})

    def replay(self, folder):
        return subprocess.run([sys.executable, str(BASE / "replay_pair.py"), str(folder / "odds.csv"),
                               "--receipt", str(folder / "receipt.json"), "--event", "demo-game",
                               "--team", "Owls", "--books", "north", "south"], capture_output=True, text=True)

    def test_receipt_rounds_up_and_replays_exact_csv(self):
        folder, receipt = self.capture(fixture())
        self.assertEqual(receipt["exported_rows"], 4)
        self.assertIn("2025-12-31T23:59:59.1230000Z", (folder / "odds.csv").read_text())
        self.assertEqual(receipt["received_utc"], "2026-01-01T00:00:00.001Z")
        self.assertIn(receipt["received_utc"], (folder / "report.html").read_text())
        replay = self.replay(folder)
        self.assertEqual(replay.returncode, 0, replay.stderr)
        rows = list(csv.DictReader(io.StringIO(replay.stdout)))
        self.assertEqual([row["received_utc"] for row in rows], [receipt["received_utc"]] * 2)
        with (folder / "odds.csv").open("ab") as f:
            f.write(b"\n")
        replay = self.replay(folder)
        self.assertEqual(replay.returncode, 1)
        self.assertEqual(replay.stdout, "")
        self.assertIn("matches these CSV bytes", replay.stderr)

    def test_empty_then_unpriced_keeps_both_captures(self):
        folder, first = self.capture(demo([]))
        unpriced = fixture()
        unpriced["events"][0]["bookmakers"] = []
        second_folder, second = self.capture(unpriced)
        self.assertEqual((first["events_returned"], first["exported_rows"]), (0, 0))
        self.assertEqual((second["events_returned"], second["exported_rows"]), (1, 0))
        self.assertNotEqual(folder, second_folder)
        self.assertEqual(json.loads((folder / "receipt.json").read_text()), first)

    def test_rejected_responses_create_no_folder(self):
        for data, options in ((demo([]), {"length": 900}), (demo([]), {"status": 429}),
                              ({**demo([]), "sport_key": "icehockey_nhl"}, {}),
                              ({**demo([]), "events_returned": 2}, {}), ([], {})):
            with self.subTest(data=data, options=options):
                with self.assertRaises(ValueError):
                    self.capture(data, **options)
                self.assertEqual(list(self.parent.iterdir()), [])

    def test_failed_write_removes_only_its_capture(self):
        original, _ = self.capture(demo([]))
        with patch.object(Path, "write_bytes", side_effect=OSError("full disk")):
            with self.assertRaises(OSError):
                self.capture(demo([]))
        self.assertEqual(list(self.parent.iterdir()), [original])
