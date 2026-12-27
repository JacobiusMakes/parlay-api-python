from decimal import Decimal
import io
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

    def test_split_preserves_an_odd_cent(self):
        a, b, lower = example.stake_split(110, 110, 100.01)
        self.assertEqual((a, b, lower), (Decimal("50.00"), Decimal("50.01"), Decimal("4.99")))
        self.assertEqual(a + b, Decimal("100.01"))

    def test_rounding_can_remove_the_apparent_gain(self):
        self.assertEqual(example.stake_split(110, 110, "0.11"),
                         (Decimal("0.05"), Decimal("0.06"), Decimal("-0.01")))
        self.assertEqual(example.stake_split(-110, 110, "100")[2], Decimal("-0.01"))

    def test_invalid_amount_stops_before_account_request(self):
        with patch.object(example, "find_h2h_arbs") as request:
            for value in ("0.01", "0.001", "10.009", "-1", "nan", "inf", "0"):
                argv = ["arb_finder.py", self.sport, "--bankroll", value]
                with self.subTest(value=value), patch.object(sys, "argv", argv), \
                     patch.dict("os.environ", {"PARLAY_API_KEY": "unused-fixture"}), \
                     patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit) as stop:
                    example.main()
                self.assertEqual(stop.exception.code, 2)
            request.assert_not_called()

    def test_cent_split_matches_best_lower_payout_by_enumeration(self):
        # Compute integer gross returns directly from American prices.
        def gross(cents, price):
            return cents + (cents * price // 100 if price > 0 else cents * 100 // -price)

        for first in (100, 110, -106, -250, 425):
            for second in (100, 112, -115, 300, -550):
                for cents in range(2, 102):
                    amount = Decimal(cents) / 100
                    a, b, net = example.stake_split(first, second, amount)
                    self.assertEqual(a + b, amount)
                    self.assertGreaterEqual(min(a, b), Decimal("0.01"))
                    best = max(min(gross(i, first), gross(cents - i, second))
                               for i in range(1, cents))
                    self.assertEqual(net * 100, best - cents)
                    self.assertEqual(min(gross(int(a * 100), first),
                                         gross(int(b * 100), second)), best)

    def test_notebook_and_cli_share_the_cent_model(self):
        import inspect
        import json
        notebook = Path(__file__).resolve().parents[1] / "examples" / "price-pair.ipynb"
        cells = json.loads(notebook.read_text(encoding="utf-8"))["cells"]
        code = next("".join(c["source"]) for c in cells if c["id"] == "whole-cents")
        self.assertIn(inspect.getsource(example.stake_split).strip(), code)
        with patch("sys.stdout", new_callable=io.StringIO) as out:
            exec(code, {"HOME_PRICE": 110, "AWAY_PRICE": 110})
        self.assertIn("50.00 / 50.01", out.getvalue())
        self.assertIn("+4.99", out.getvalue())

    def test_account_example_makes_one_us_moneyline_request(self):
        import json
        from urllib.parse import parse_qs, urlsplit

        args = ["arb_finder.py", self.sport, "--bankroll", "100.01"]
        with patch.dict("os.environ", {"PARLAY_API_KEY": "unused-fixture"}, clear=True), \
             patch.object(sys, "argv", args), patch("sys.stdout", new_callable=io.StringIO) as out, \
             patch("urllib.request.urlopen") as request:
            response = request.return_value.__enter__.return_value
            response.headers = {}
            response.read.return_value = json.dumps([self.event]).encode()
            self.assertEqual(example.main(), 0)
        request.assert_called_once()
        url = urlsplit(request.call_args.args[0].full_url)
        self.assertEqual(url.path, "/v4/sports/basketball_nba/odds")
        self.assertEqual(parse_qs(url.query), {"regions": ["us"], "markets": ["h2h"],
                                               "oddsFormat": ["american"], "dateFormat": ["iso"]})
        self.assertIn("Lower modeled net +4.99 on 100.01", out.getvalue())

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
