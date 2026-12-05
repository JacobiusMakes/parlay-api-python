"""Run the published notebook and exercise its decision-time boundary."""
from contextlib import redirect_stdout
from decimal import Decimal
from io import StringIO
import json
from pathlib import Path
import unittest


NOTEBOOK = Path(__file__).resolve().parents[1] / "examples" / "finals-forecast.ipynb"


class FinalsForecastTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cells = json.loads(NOTEBOOK.read_text())["cells"]
        cls.scope = {}
        cls.captured = {}
        for cell in cls.cells:
            if cell["cell_type"] == "code":
                output = StringIO()
                with redirect_stdout(output):
                    exec(compile("".join(cell["source"]), cell["id"], "exec"), cls.scope)
                cls.captured[cell["id"]] = output.getvalue()

    def test_saved_outputs_match_execution(self):
        for cell in self.cells:
            if cell["cell_type"] == "code":
                saved = "".join("".join(o["text"]) for o in cell["outputs"])
                self.assertEqual(saved, self.captured[cell["id"]])
        self.assertIn("Coverage: 4 of 5 games", self.captured["grade"])
        self.assertIn("Forecast Brier: 0.2108", self.captured["grade"])
        self.assertIn("late edits: 0.1274", self.captured["contrast"])

    def score(self, *csv_rows):
        return self.scope["score_finals"]("\n".join(["game,available_at,boston_win_probability", *csv_rows]))

    def test_snapshot_selection_is_independent_of_input_order(self):
        _, *observations = self.scope["FORECASTS"].splitlines()
        self.assertEqual(self.score(*reversed(observations)), self.scope["rows"])
        third, fourth = self.scope["rows"][2:4]
        self.assertIsNone(third["probability"])
        self.assertEqual((fourth["probability"], fourth["latest"], fourth["error"]),
                         (Decimal(".58"), Decimal(".05"), Decimal(".3364")))

    def test_cutoff_is_inclusive_and_offset_aware(self):
        rows = self.score("1,2024-06-06T12:00:00-04:00,0",
                          "1,2024-06-06T16:00:00.000001Z,1")
        self.assertEqual(rows[0]["probability"], 0)
        self.assertEqual(rows[0]["error"], 1)
        self.assertIsNone(rows[1]["error"])

    def test_empty_input_scores_nothing(self):
        self.assertTrue(all(row["error"] is None for row in self.score()))

    def test_bad_input_fails_before_scoring(self):
        for bad in ("1,2024-06-06T12:00:00,.5", "6,2024-06-06T16:00:00Z,.5",
                    "1,2024-06-06T16:00:00Z,NaN", "1,2024-06-06T16:00:00Z,-.1",
                    "1,2024-06-06T16:00:00Z,1.1", "1,,.5", "1,2024-06-06T16:00:00Z",
                    "1,2024-06-06T16:00:00Z,.5,extra"):
            with self.subTest(row=bad), self.assertRaisesRegex(ValueError, "line 2"):
                self.score(bad)
        with self.assertRaisesRegex(ValueError, "Duplicate observation time"):
            self.score("1,2024-06-06T16:00:00Z,.5", "1,2024-06-06T12:00:00-04:00,.9")


if __name__ == "__main__":
    unittest.main()
