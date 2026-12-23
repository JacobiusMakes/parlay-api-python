import csv
from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from load_csv import load_export


class HistoricalImportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.csv = Path(self.tmp.name) / "export.csv"
        self.db = Path(self.tmp.name) / "private.sqlite"
        with Path(__file__).with_name("practice.csv").open(newline="") as f:
            self.rows = list(csv.reader(f))

    def write(self, rows):
        with self.csv.open("w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f).writerows(rows)

    def run_import(self, *flags):
        return subprocess.run(
            [sys.executable, "-B", str(Path(__file__).with_name("load_csv.py")),
             str(self.csv), str(self.db), *flags],
            capture_output=True, text=True, timeout=10,
        )

    def test_clean_truncation_at_record_boundary(self):
        self.write(self.rows[:-1])
        result = self.run_import("--expected-rows", "3")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Expected 3 rows, found 2", result.stderr)
        self.assertFalse(self.db.exists())

    def test_complete_extra_record(self):
        self.write(self.rows)
        result = self.run_import("--expected-rows", "2")
        self.assertIn("Expected 2 rows, found 3", result.stderr)
        self.assertFalse(self.db.exists())

    def test_matching_count_at_limit(self):
        self.write(self.rows)
        result = self.run_import("--expected-rows", "3", "--limit", "3",
                                 "--export-credits", "1", "--monthly-exports", "30")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("30 credits", result.stdout)
        self.assertIn("limit reached", result.stdout)
        self.assertTrue(self.db.exists())

    def test_larger_monthly_example(self):
        self.write([self.rows[0]] + [self.rows[1]] * 40000)
        result = self.run_import("--expected-rows", "40000", "--limit", "50000",
                                 "--export-credits", "40", "--monthly-exports", "30")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("1,200 credits", result.stdout)

    def test_count_records_not_newlines(self):
        self.rows[1][6] = "Example,\nAlex"
        self.write(self.rows)
        result = self.run_import("--expected-rows", "3", "--limit", "4")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Imported 3 rows", result.stdout)
        self.assertNotIn("limit reached", result.stdout)
        self.assertNotIn("credits", result.stdout)

    def test_header_only_is_a_valid_metered_export(self):
        self.write(self.rows[:1])
        result = self.run_import("--expected-rows", "0", "--export-credits", "1",
                                 "--monthly-exports", "30")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Imported 0 rows", result.stdout)
        self.assertIn("30 credits", result.stdout)

    def test_invalid_inputs_leave_no_database(self):
        self.write(self.rows)
        for flags in [("--expected-rows", "-1"), ("--limit", "0"), ("--limit", "2"), ("--limit", "500001"),
                      ("--export-credits", "0", "--monthly-exports", "30"),
                      ("--export-credits", "1"), ("--monthly-exports", "30"),
                      ("--export-credits", "1", "--monthly-exports", "-1")]:
            with self.subTest(flags=flags):
                self.assertNotEqual(self.run_import(*flags).returncode, 0)
                self.assertFalse(self.db.exists())

    def test_workshop_and_repeat(self):
        self.write(self.rows)
        self.assertEqual(load_export(self.csv, self.db), 3)
        with closing(sqlite3.connect(self.db)) as db:
            result = db.execute(
                "SELECT game_date, source, COUNT(*), SUM(over_price = '' OR under_price = '') "
                "FROM closing_lines GROUP BY game_date, source ORDER BY game_date, source"
            ).fetchall()
        self.assertEqual(result, [
            ("2024-08-16", "practice_book", 2, 1), ("2024-08-17", "practice_book", 1, 0)
        ])
        previous = self.db.read_bytes()
        with self.assertRaises(FileExistsError):
            load_export(self.csv, self.db)
        self.assertEqual(self.db.read_bytes(), previous)

    def test_truncated_record_leaves_no_partial_database(self):
        self.write(self.rows + [self.rows[1][:-1]])
        with self.assertRaisesRegex(ValueError, "Wrong number"):
            load_export(self.csv, self.db)
        self.assertFalse(self.db.exists())
        self.assertEqual(list(self.db.parent.iterdir()), [self.csv])

    def test_empty_export_and_old_headers(self):
        self.write([self.rows[0][:-2]])
        self.assertEqual(load_export(self.csv, self.db), 0)
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM closing_lines").fetchone(), (0,))

    def test_additional_fields_and_quoted_text_survive(self):
        self.rows[0].append("external_id")
        self.rows[1].append("0000042")
        self.rows[1][6] = 'Alex "A", Example'
        self.write(self.rows[:2])
        self.assertEqual(load_export(self.csv, self.db), 1)
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute("SELECT external_id, player_name FROM closing_lines").fetchone(),
                             ("0000042", 'Alex "A", Example'))

    def test_missing_or_equivalent_headers(self):
        for header in [self.rows[0][1:], self.rows[0] + ["GAME_DATE"]]:
            with self.subTest(header=header):
                self.write([header])
                with self.assertRaises(ValueError):
                    load_export(self.csv, self.db)
                self.assertFalse(self.db.exists())


if __name__ == "__main__":
    unittest.main()
