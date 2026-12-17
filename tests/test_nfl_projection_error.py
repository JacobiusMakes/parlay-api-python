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

    def test_no_error_estimate_for_empty_group(self):
        result = StringIO()
        with redirect_stdout(result):
            self.scope["report"]([])
        self.assertEqual(result.getvalue().count("unknown"), 4)


if __name__ == "__main__":
    unittest.main()
