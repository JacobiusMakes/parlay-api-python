import io
import unittest
from pathlib import Path

from replay_pair import replay_pair, utc_ms


class PairTest(unittest.TestCase):
    def setUp(self):
        self.text = Path(__file__).with_name("fictional-pair.csv").read_text()
        self.args = dict(event="fictional-final", team="Harbor Owls",
                         books=["north", "south"], received_at="2026-10-01T14:00:06Z")

    def test_fixture(self):
        a, b = replay_pair(io.StringIO(self.text), **self.args)
        self.assertEqual([a[1], b[1]], self.args["books"])
        self.assertEqual(a[3], "nba_preview_unspecified")
        self.assertEqual(a[6], "2026-10-01T14:00:06.000Z")
        self.assertAlmostEqual(float(a[-1]), 1 + 100 / 110)
        self.assertEqual(float(b[-1]), 2.05)

    def test_extra_selection_or_duplicate_opposite_side(self):
        row = self.text.splitlines()[1].replace(",Harbor Owls,,-110", ",Valley Foxes,,105")
        ok = self.text + row + "\n"
        self.assertEqual(len(replay_pair(io.StringIO(ok), **self.args)), 2)
        for extra in [row, row.replace(",Valley Foxes,,105", ",Draw,,220")]:
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                replay_pair(io.StringIO(ok + extra + "\n"), **self.args)

    def test_exact_offsets_and_precision(self):
        self.assertEqual(utc_ms("2026-10-01T10:00:05.50-04:00"), "2026-10-01T14:00:05.500Z")
        self.assertEqual(utc_ms("2026-10-01T14:00:05.12300000+00:00"), "2026-10-01T14:00:05.123Z")
        for clock in ["2026-10-01T14:00:05.1234Z","2026-10-01T14:00:05",
                      "2026-10-01T14:00:05-00:00","2026-10-01T14:00:05+01:71"]:
            with self.subTest(clock=clock), self.assertRaises(ValueError):
                utc_ms(clock)

    def test_missing_ambiguous_future_and_wrong_scope(self):
        for text in [self.text.replace("14:00:05.500Z","14:01:05.500Z"),
                     self.text.replace("2026-10-01T14:00:05.500Z",""),
                     self.text.replace("fictional-final","rematch",1),
                     self.text + self.text.splitlines()[-1] + "\n",
                     self.text.replace(",105\n",",N/A\n"),
                     self.text.replace("basketball_nba","baseball_mlb",1)]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                replay_pair(io.StringIO(text), **self.args)
        for books in [["north","north"],["north","absent"]]:
            with self.subTest(books=books), self.assertRaises(ValueError):
                replay_pair(io.StringIO(self.text), **dict(self.args, books=books))
