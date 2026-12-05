import sys
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples"))
import arb_finder as example


class PricePairTests(unittest.TestCase):
    def setUp(self):
        self.event = example.fictional_event()
        self.sport = self.event["sport_key"]
        self.books = self.event["bookmakers"]

    def scan(self):
        return example.compare_events([self.event], self.sport, 0.5)

    def test_complete_pair_and_units(self):
        row, = self.scan()
        self.assertEqual((row["team_a"], row["book_a"], row["team_b"], row["book_b"]),
                         ("Comets", "North", "Owls", "South"))
        self.assertAlmostEqual(row["edge_pct"], 4.76190476)
        self.assertAlmostEqual(row["implied_total"], 95.23809524)
        self.assertEqual(example.stake_split(row["price_a"], row["price_b"], 100), (50, 50, 5))
        self.books[1]["markets"][0]["outcomes"].reverse()
        self.assertEqual(self.scan(), [row])

    def test_missing_sides_at_separate_books(self):
        self.books[0]["markets"][0]["outcomes"].pop()
        self.books[1]["markets"][0]["outcomes"].pop(0)
        self.assertEqual(self.scan(), [])

    def test_soccer_refused_before_account_request(self):
        api = Mock()
        self.event["sport_key"] = "soccer_epl"
        self.assertEqual(example.compare_events([self.event], "soccer_epl", 0.5), [])
        self.assertEqual(example.find_h2h_arbs(api, "soccer_epl", 0.5), [])
        api.odds.assert_not_called()

    def test_draw_at_another_book_invalidates_two_outcome_assumption(self):
        self.books.append({"key": "Third", "markets": [{"key": "h2h", "outcomes": [{"name": "Draw"}]}]})
        self.assertEqual(self.scan(), [])

    def test_repeated_market_or_book_cannot_supply_a_side(self):
        self.books[0]["markets"].append(deepcopy(self.books[0]["markets"][0]))
        self.assertEqual(self.scan(), [])
        self.books[0]["markets"].pop()
        twin = deepcopy(self.books[0])
        twin["key"] = " north "
        self.books.append(twin)
        self.assertEqual(self.scan(), [])

    def test_duplicate_team_or_unpriced_side(self):
        rows = self.books[0]["markets"][0]["outcomes"]
        for value in [None, True, 0, 1.91, "110", float("nan"), float("inf")]:
            with self.subTest(price=value):
                rows[0]["price"] = value
                self.assertEqual(self.scan(), [])
        rows[:] = [{"name": "Comets", "price": 110}] * 2
        self.assertEqual(self.scan(), [])

    def test_reject_mismatched_sport_or_missing_event_identity(self):
        self.event["sport_key"] = "soccer_epl"
        self.assertEqual(self.scan(), [])
        self.event["sport_key"] = self.sport
        del self.event["id"]
        self.assertEqual(self.scan(), [])

    def test_break_even_is_not_a_positive_gap(self):
        self.books[1]["markets"][0]["outcomes"][1]["price"] = -110
        self.assertEqual(example.compare_events([self.event], self.sport, 0), [])

    def test_empty_board_and_request_shape(self):
        api = Mock()
        api.odds.return_value = []
        self.assertEqual(example.find_h2h_arbs(api, self.sport, 0.5), [])
        api.odds.assert_called_once_with(self.sport, markets="h2h", odds_format="american")
        with self.assertRaises(ValueError):
            example.compare_events({"detail": "unavailable"}, self.sport, 0.5)

    def test_example_never_opens_a_transport(self):
        with patch.object(sys, "argv", ["arb_finder.py", "--example", "--bankroll", "100"]), \
             patch("urllib.request.urlopen", side_effect=AssertionError("Unexpected HTTP request")), \
             patch.dict("os.environ", {"PARLAY_API_KEY": "unused-fixture"}), patch("builtins.print"):
            self.assertEqual(example.main(), 0)


if __name__ == "__main__":
    unittest.main()
