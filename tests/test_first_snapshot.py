"""Read only local fixture files and prove the paid path stays idle."""
from contextlib import redirect_stdout
import importlib.util
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "examples" / "nba-player-points" / "points.py"
spec = importlib.util.spec_from_file_location("nba_points_first", SCRIPT)
points = importlib.util.module_from_spec(spec)
spec.loader.exec_module(points)


class InspectTests(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.file = Path(self.folder.name) / "before.json"
        self.row = points.demo()[0][0]
        for target, name in [(points, "save"), (points.http.client, "HTTPSConnection")]:
            guard = patch.object(target, name, side_effect=AssertionError("Unexpected paid path"))
            mock = guard.start()
            self.addCleanup(guard.stop)
            self.addCleanup(mock.assert_not_called)

    def inspect(self, data, *args):
        raw = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.file.write_bytes(raw)
        output = StringIO()
        with redirect_stdout(output):
            points.main(["inspect", str(self.file), *args])
        self.assertEqual(self.file.read_bytes(), raw)
        return output.getvalue()

    def test_first_page(self):
        output = self.inspect([self.row])
        for token in ["Ari Vale over 22.5 points | -105", "under 22.5 points | -115",
                      "updated 2026-12-17T15:00:00+00:00", "Usable sides shown: 2"]:
            self.assertIn(token, output)
        self.assertNotIn(self.row["over_sid"], output)

    def test_example(self):
        with redirect_stdout(StringIO()) as output:
            points.main(["inspect", "--example", "--player", "vALE"])
        self.assertIn("Fictional first page.", output.getvalue())
        self.assertIn("Usable sides shown: 2", output.getvalue())

    def test_partial_name(self):
        other = dict(self.row, player="Ari Grant")
        output = self.inspect([self.row, other], "--player", " VAle  ")
        self.assertIn("Ari Vale", output)
        self.assertNotIn("Grant", output)

    def test_wrong_name(self):
        self.assertIn("No matching", self.inspect([self.row], "--player", "ZX"))

    def test_one_side_only(self):
        output = self.inspect([dict(self.row, over_price=None)])
        self.assertIn("Usable sides shown: 1", output)
        self.assertNotIn("over 22.5", output)

    def test_empty_ambiguous_and_ineligible(self):
        for rows in ([], [self.row, self.row], [dict(self.row, is_suspended=True)],
                     [dict(self.row, period="Q1")], [dict(self.row, last_update="2026-05-01")],
                     [dict(self.row, over_price=0, under_price=None)]):
            self.assertIn("before spending more", self.inspect(rows))

    def test_invalid_files(self):
        for data in ([None], b"[", [dict(self.row, sport_key="other")],
                     b'[{"key":"private-value","key":3}]', b" " * (points.LIMIT + 1)):
            with self.assertRaises(SystemExit) as result:
                self.inspect(data)
            self.assertIn("Check the file", str(result.exception))
            self.assertNotIn("private-value", str(result.exception))

    def test_bad_filter(self):
        with self.assertRaises(SystemExit):
            self.inspect([self.row], "--player", "   ")
