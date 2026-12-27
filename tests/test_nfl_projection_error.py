"""Exercise the fictional notebook without an account, network or extra packages."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch


NOTEBOOK = Path(__file__).resolve().parents[1] / "examples" / "nfl-projection-error.ipynb"


class ReceivingYardsExampleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scope = {}
        cls.output = {}
        with patch("socket.socket.connect", side_effect=AssertionError("Unexpected network")):
            for cell in json.loads(NOTEBOOK.read_text())["cells"]:
                if cell["cell_type"] == "code":
                    result = StringIO()
                    with redirect_stdout(result):
                        exec(compile("".join(cell["source"]), cell["id"], "exec"), cls.scope)
                    saved = "".join("".join(o["text"]) for o in cell["outputs"])
                    cls.output[cell["id"]] = (result.getvalue(), saved)

    def test_saved_results(self):
        for key, (actual, saved) in self.output.items():
            with self.subTest(cell=key):
                self.assertEqual(actual, saved)
        self.assertIn("12.00 yd", self.output["first-pass"][0])
        self.assertIn("5.00 yd", self.output["first-pass"][0])
        self.assertIn("15.00 yd", self.output["sensitivity"][0])

    def test_disjoint_groups_and_cutoff(self):
        review, games = self.scope["review"], self.scope["games"]
        self.assertEqual(review(games), {
            "large": [("A", 15), ("B", 9)],
            "flat": [("C", 4), ("D", 6)],
            "small": [("E", 3)],
            "missing": [("F", None)],
        })
        self.assertEqual(review(games, 2.5)["small"], [("B", 9), ("E", 3)])

    def test_saved_directional_results(self):
        output = " ".join(self.output["direction-pass"][0].split())
        self.assertIn("up 1 0 1 0 -15.00 15.00", output)
        self.assertIn("down 1 1 0 0 +9.00 9.00", output)
        self.assertIn("flat 2 1 1 0 +1.00 5.00", output)
        self.assertIn("small up 1 0 1 0 -3.00 3.00", output)
        self.assertIn("small down 0 0 0 0 unknown unknown", output)
        self.assertIn("missing 1 - - - unknown unknown", output)
        alternate = " ".join(self.output["sensitivity"][0].split())
        self.assertIn("small down 1 1 0 0 +9.00 9.00", alternate)
        self.assertEqual(alternate.count("Cutoff = 2.5 points"), 2)

    def test_signed_errors_and_exact_hits(self):
        games = [("G", 45, 47, 7, 4), ("H", 40, 42, 7, 10), ("I", 39, 43, 7, 7)]
        result = self.scope["by_direction"](iter(games))
        self.assertEqual(result["up"], {
            "n": 3, "above": 1, "below": 1, "exact": 1, "signed": 0, "absolute": 2,
        })
        self.assertIsNone(result["flat"]["signed"])
        self.assertIsNone(result["flat"]["absolute"])

    def test_cutoff_is_shared_and_inclusive_in_both_directions(self):
        games = [
            ("G", 40, 42.5, 2, 4),
            ("H", 40, 37.5, 0, -2),
            ("I", 40, 42, 0, 0),
            ("J", 40, 38, 4, 4),
            ("K", 40, 40, 3, 4),
            ("L", 40, None, 6, 5),
        ]
        for cutoff in (2, 2.5, 3):
            size = self.scope["review"](games, cutoff)
            result = self.scope["by_direction"](games, cutoff)
            self.assertEqual(sum(g["n"] for g in result.values()), len(games))
            self.assertEqual(len(size["large"]), result["up"]["n"] + result["down"]["n"])
            small = result["small up"]["n"] + result["small down"]["n"]
            self.assertEqual(len(size["small"]), small)
            for key in ("flat", "missing"):
                self.assertEqual(len(size[key]), result[key]["n"])
        split = self.scope["by_direction"](games, 2.5)
        self.assertTrue(all(g["n"] == 1 for g in split.values()))
        self.assertEqual(split["down"]["signed"], -2)
        self.assertEqual(split["up"]["signed"], 2)
        self.assertEqual(split["small down"]["exact"], 1)
        self.assertEqual(split["small up"]["exact"], 1)

    def test_directional_missing_values_and_input_validation(self):
        by_direction = self.scope["by_direction"]
        valid = ("G", 40, 42, 2, 4)
        for index in range(1, 5):
            incomplete = list(valid)
            incomplete[index] = None
            result = by_direction([incomplete])
            self.assertEqual(result["missing"], {
                "n": 1, "above": None, "below": None, "exact": None,
                "signed": None, "absolute": None,
            })
            self.assertEqual(sum(g["n"] for g in result.values()), 1)
        with self.assertRaises(ValueError):
            by_direction([valid, valid])
        with self.assertRaises(ValueError):
            by_direction([], threshold=0)
        with self.assertRaises(ValueError):
            by_direction([("I", 40, 42, float("inf"), 4)])

    def test_no_imputation(self):
        for column in range(1, 5):
            game = ["G", 44, 44, -4, 1]
            game[column] = None
            with self.subTest(column=column):
                self.assertEqual(self.scope["review"]([game])["missing"], [("G", None)])
        self.assertEqual(self.scope["review"]([("H", 42, 42, 0, -2)])["flat"], [("H", 2)])

    def test_reject_duplicates_and_invalid_values(self):
        valid = ("A", 44, 46, 65, 60)
        with self.assertRaises(ValueError):
            self.scope["review"]([valid, (" A ", None, 46, 65, 60)])
        for value in (False, "2", -2, 0, float("nan"), float("inf")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.scope["review"]([valid], value)
                with self.assertRaises(ValueError):
                    self.scope["review"]([("B", 41, value, 68, 53)])

    def test_forecast_only_without_either_line(self):
        baseline = self.scope["baseline"]
        self.assertEqual(baseline["graded"], 6)
        self.assertEqual(baseline["missing"], 0)
        self.assertEqual(f"{baseline['signed']:.2f}", "-2.17")
        self.assertEqual(f"{baseline['absolute']:.2f}", "7.17")
        forecast = self.scope["forecast_only"]
        self.assertEqual(forecast([("A", 5, 0), ("B", 5, 10), ("C", 8, None)]),
                         {"graded": 2, "missing": 1, "signed": 0, "absolute": 5})
        self.assertIsNone(forecast([("D", None, 0)])["signed"])
        self.assertIsNone(forecast([])["absolute"])
        for invalid in [[("A", 1, 0), (" A ", 1, 0)], [("", 0, 0)], [("D", 1, float("nan"))]]:
            with self.assertRaises(ValueError):
                forecast(invalid)

    def test_round_trip_and_monthly_credits(self):
        replay = self.scope["poll_replay"]
        self.assertEqual(replay(0), (128, None))
        self.assertEqual(replay(1), (352, 36))
        self.assertEqual(replay(8), (1920, 36))
        self.assertEqual(replay(1, start=96), (352, None))
        self.assertEqual(replay(8, start=96), (1920, 96))
        self.assertEqual(replay(0, start=44), (128, 45))
        self.assertEqual(replay(0, start=43), (128, None))
        self.assertEqual(replay(0, start=60), (128, 60))
        self.assertEqual(replay(8, start=477), (1920, 477))

    def test_all_one_minute_offsets(self):
        replay = self.scope["poll_replay"]
        for hours in range(9):
            for start in range(1, 478):
                credits, seen = replay(hours, start=start)
                self.assertEqual(credits, 4 * (hours * 60 + (8 - hours) * 4))
                expected = next((m for m in (start, start + 1)
                                 if m < hours * 60 or m % 15 == 0), None)
                self.assertEqual(seen, expected)

    def test_schedule_rejects_out_of_window_or_fractional_inputs(self):
        replay = self.scope["poll_replay"]
        for hours in (-1, 9, True, 1.5, "2", None):
            with self.assertRaises(ValueError):
                replay(hours)
        for start in (0, -1, 478, True, 1.5, "5", None):
            with self.assertRaises(ValueError):
                replay(1, start=start)

    def test_no_error_estimate_for_empty_group(self):
        result = StringIO()
        with redirect_stdout(result):
            self.scope["report"]([])
        self.assertEqual(result.getvalue().count("unknown"), 4)


if __name__ == "__main__":
    unittest.main()
