"""Exercise the example with no real requests, credentials or account."""

from concurrent.futures import ThreadPoolExecutor
import importlib.util
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/event-budget/event_cap.py"
spec = importlib.util.spec_from_file_location("event_cap", EXAMPLE)
cap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cap)


class DailyLimits(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ledger = Path(folder.name) / "cap #1.db"
        self.plan = Path(folder.name) / "plan.csv"
        self.plan.write_text(cap.DEMO, encoding="utf-8-sig")
        clock = patch.object(cap, "_today", return_value=11000)
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        self.events = [str(i) for i in range(8)]
        self.markets = list("abcd")
        self.regions = list("xy")
        self.hit = Mock()
        cap.start(self.plan, self.ledger)

    def run_one(self):
        return cap.run_pass(self.ledger, self.events, self.markets, self.regions, self.hit)

    def test_planner_math_and_restart(self):
        self.assertEqual(cap.status(self.ledger), (1, 2, 64))
        self.assertEqual(len(self.run_one()), 8)
        self.hit.assert_called_with("7", tuple(self.markets), tuple(self.regions))
        with self.assertRaises(FileExistsError):
            cap.start(self.plan, self.ledger)
        self.run_one()
        self.assertRaises(cap.StopPass, self.run_one)
        self.assertEqual(self.hit.call_count, 16)
        self.assertEqual(cap.status(self.ledger), (1, 0, 64))
        self.clock.return_value += 1
        self.assertEqual(cap.status(self.ledger), (2, 2, 64))

    def test_failed_attempt_keeps_its_reservation(self):
        self.hit.side_effect = TimeoutError()
        self.assertRaises(TimeoutError, self.run_one)
        self.assertEqual(self.hit.call_count, 1)
        self.assertEqual(cap.status(self.ledger), (1, 1, 64))

    def test_no_carry_over_or_rewind(self):
        self.clock.return_value += 6
        self.run_one()
        self.assertEqual(cap.status(self.ledger), (7, 1, 64))
        self.clock.return_value -= 1
        self.assertRaises(cap.StopPass, self.run_one)
        self.clock.return_value += 2
        self.assertRaises(cap.StopPass, self.run_one)
        self.assertEqual(self.hit.call_count, 8)

    def test_day_change_stops_remaining_games(self):
        def jump(*args):
            self.clock.return_value += 1
        self.hit.side_effect = jump
        self.assertRaises(cap.StopPass, self.run_one)
        self.assertEqual(self.hit.call_count, 1)
        self.assertEqual(cap.status(self.ledger), (2, 2, 64))

    def test_missing_database_does_not_restart(self):
        self.ledger.unlink()
        self.assertRaises(sqlite3.Error, self.run_one)
        self.assertFalse(self.ledger.exists())
        self.hit.assert_not_called()

    def test_unusable_database(self):
        self.ledger.write_bytes(b"unusable")
        self.assertRaises(sqlite3.Error, self.run_one)
        self.hit.assert_not_called()

    def test_shape_and_labels(self):
        for name, wrong in (("events", ["1"] * 8), ("events", []), ("regions", "xy"),
                            ("markets", ["a,b", "c", "d", "e"]), ("markets", ["a"]),
                            ("regions", ["x", "y", "z"]), ("events", [str(i) for i in range(7)])):
            with self.subTest(name=name, value=wrong), patch.object(self, name, wrong):
                with self.assertRaises((ValueError, cap.StopPass)):
                    self.run_one()
        self.assertEqual(cap.status(self.ledger), (1, 2, 64))
        self.hit.assert_not_called()

    def test_invalid_plans(self):
        good = cap.DEMO
        for old, new in (("active_day", "day"), ("64", "63"), ("128", "127"),
                         ("1,8,", "2,8,"), ("7,8,", "9,8,"), ("104", "105"),
                         ("872", "873"), ("8,4,2", "8,2,4"), ("8,4,2", "8,0,2"),
                         ("8,4,2", "-8,4,2"), ("128,", "128,0,")):
            with self.subTest(old=old, new=new):
                self.plan.write_text(good.replace(old, new, 1))
                other = self.ledger.parent / "other.db"
                with self.assertRaises(ValueError):
                    cap.start(self.plan, other)
                self.assertFalse(other.exists())

    def test_header_without_days(self):
        self.plan.write_text(cap.HEADER)
        self.assertRaises(ValueError, cap.start, self.plan, self.ledger.parent / "empty.db")

    def test_competing_jobs_share_the_same_limit(self):
        def attempt(_):
            try:
                return len(self.run_one())
            except cap.StopPass:
                return 0
        with ThreadPoolExecutor(max_workers=6) as pool:
            counts = list(pool.map(attempt, range(12)))
        self.assertEqual(sorted(counts), [0] * 10 + [8, 8])
        self.assertEqual(cap.status(self.ledger), (1, 0, 64))


if __name__ == "__main__":
    unittest.main()
