import csv
import io
import unittest
from pathlib import Path

from report import render, clock_label


class ReportTest(unittest.TestCase):
    def setUp(self):
        with Path(__file__).with_name("fictional.csv").open() as source:
            reader = csv.DictReader(source)
            self.rows = list(reader)
            self.fields = reader.fieldnames

    def render_rows(self, rows):
        text = io.StringIO()
        writer = csv.DictWriter(text, fieldnames=self.fields)
        writer.writeheader()
        writer.writerows(rows)
        text.seek(0)
        return render(text)

    def test_sample(self):
        page = self.render_rows(self.rows)
        self.assertIn("Both prices", page)
        self.assertIn("Missing or invalid price", page)
        self.assertIn("Market time missing", page)
        self.assertIn('<td>+105</td><td>-115</td>', page)
        self.assertNotIn("<script", page)

    def test_split_books(self):
        self.rows[1]["bookmaker_key"] = "second"
        self.assertNotIn("Both prices", self.render_rows(self.rows))

    def test_conflicting_duplicate(self):
        self.assertIn("Ambiguous outcomes", self.render_rows(self.rows + self.rows[:1]))

    def test_unusable_american_price(self):
        for value in ["", "0", "NaN", "inf", "1.95", "1_10", "111foo"]:
            self.rows[0]["price"] = value
            self.assertNotIn("Both prices", self.render_rows(self.rows))

    def test_distinct_fixture(self):
        self.rows[1]["event_id"] = "rematch"
        self.assertEqual(self.render_rows(self.rows).count("<section>"), 2)
        self.assertNotIn("Both prices", self.render_rows(self.rows))

    def test_escaped_identity(self):
        self.rows[0]["bookmaker_key"] = "<North>"
        self.assertIn("&lt;North&gt;", self.render_rows(self.rows))

    def test_empty_export(self):
        self.assertIn("No rows in this CSV", self.render_rows([]))

    def test_wrong_sport_and_event_conflict(self):
        self.rows[1]["away_team"] = "other"
        with self.assertRaises(ValueError):
            self.render_rows(self.rows)
        self.rows[1]["sport_key"] = "soccer_epl"
        with self.assertRaises(ValueError):
            self.render_rows(self.rows[1:2])

    def test_clock_precision_and_missing_offset(self):
        a, b = self.rows[:2]
        a["market_last_update"] = "2026-10-01T14:00:01.1234567Z"
        b["market_last_update"] = a["market_last_update"]
        self.assertEqual(clock_label([a,b]), a["market_last_update"])
        b["market_last_update"] = "2026-10-01T14:00:01.1234568Z"
        self.assertEqual(clock_label([a,b]), "Market time fields differ")
        b["market_last_update"] = "2026-10-01T14:00:01"
        self.assertIn("unreadable", clock_label([b]))
