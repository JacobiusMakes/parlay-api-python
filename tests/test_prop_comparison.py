import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples"))
import ev_scanner as example


class PlayerPropComparisonTests(unittest.TestCase):
    def setUp(self):
        self.ref, self.friday, self.sunday = example.example_rows()

    def compare(self, *rows):
        return example.compare_rows(list(rows), "basketball_nba", "player_points", ["demo_reference"], 3)

    def test_same_line_different_games(self):
        self.assertEqual(self.compare(self.ref, self.sunday), [])

    def test_same_event_and_estimate(self):
        row, = self.compare(self.sunday, self.ref, self.friday)
        self.assertEqual((row.event, row.period, row.player, row.market, row.line, row.book,
                          row.side, row.book_price, row.baseline_price),
                         ("game-friday", "FULL", "Jules Reed", "player_points", 19.5, "demo_book",
                          "Over", 120, -110))
        self.assertAlmostEqual(row.fair_prob, 0.5)
        self.assertAlmostEqual(row.book_implied, 1 / 2.2)
        self.assertAlmostEqual(row.edge_pct, 4.54545454545)

    def test_full_identity_required_on_both_rows(self):
        for field in ("canonical_event_id", "player", "market_key", "line", "period"):
            rows = [dict(self.ref), dict(self.friday)]
            for row in rows:
                del row[field]
            with self.subTest(field=field):
                self.assertEqual(self.compare(*rows), [])
        for field, other in (("period", "1H"), ("line", 16.5), ("sport_key", "basketball_wnba"),
                             ("player", "J. Reed"), ("market_key", "player_rebounds")):
            with self.subTest(field=field):
                self.assertEqual(self.compare(self.ref, dict(self.friday, **{field: other})), [])
        self.assertEqual(self.compare(dict(self.ref, period="UNKNOWN"),
                                      dict(self.friday, period="UNKNOWN")), [])

    def test_zero_line_is_distinct_from_missing(self):
        self.assertEqual(len(self.compare(dict(self.ref, line=0), dict(self.friday, line=0))), 1)
        for value in (None, "", False, "N/A", "NaN", float("inf")):
            with self.subTest(value=value):
                self.assertEqual(self.compare(dict(self.ref, line=0), dict(self.friday, line=value)), [])

    def test_conflicting_repeat_is_order_independent(self):
        changed = dict(self.friday, over_price=150)
        self.assertEqual(self.compare(self.ref, changed, self.friday), [])
        self.assertEqual(self.compare(self.ref, self.friday, changed), [])
        self.assertEqual(self.compare(self.ref, self.friday, self.friday), self.compare(self.ref, self.friday))
        self.assertEqual(self.compare(self.ref, dict(self.ref, under_price=-130), self.friday), [])

    def test_dfs_normalization_is_ineligible_even_with_two_prices(self):
        for flag in ("dfs_normalized", "is_dfs_flat_payout"):
            with self.subTest(flag=flag):
                self.assertEqual(self.compare(dict(self.ref, **{flag: True}), self.friday), [])
                self.assertEqual(self.compare(self.ref, dict(self.friday, **{flag: True})), [])

    def test_reference_needs_both_valid_american_prices(self):
        for price in (None, 1.9, 0, False, 115.5, "NaN"):
            with self.subTest(price=price):
                self.assertEqual(self.compare(dict(self.ref, under_price=price), self.friday), [])
        self.assertEqual(len(self.compare(self.ref, dict(self.friday, under_price=None))), 1)

    def test_request_and_empty_response(self):
        api = Mock()
        api.props.return_value = []
        args = (api, "basketball_nba", "player_points", ["demo_reference"], 3)
        self.assertEqual(example.find_edges(*args), [])
        api.props.assert_called_once_with("basketball_nba", markets=["player_points"], odds_format="american")
        api.props.return_value = {"error": "response unavailable"}
        with self.assertRaisesRegex(ValueError, "flat array"):
            example.find_edges(*args)

    def test_one_page_diagnosis_and_balance_even_when_no_price_qualifies(self):
        for rows, message in [
            ([], "No rows returned on this page"),
            ([self.friday], "No eligible two-sided reference"),
            ([self.ref, self.sunday], "No price from another book matched"),
            ([self.ref, self.friday, self.friday, self.sunday], "Compared 2 prices"),
        ]:
            with self.subTest(message=message):
                response = io.BytesIO(json.dumps(rows).encode())
                response.headers = {"X-Requests-Remaining": "0", "X-Requests-Last": "3"}
                with patch("urllib.request.urlopen", return_value=response) as transport, \
                     redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(example.main(["basketball_nba", "player_points", "--edge", "5",
                                                   "--baseline", "demo_reference", "--api-key", "fixture-key"]), 0)
                transport.assert_called_once()
                result = output.getvalue()
                self.assertIn(message, result)
                self.assertIn("Credits remaining: 0", result)
                self.assertIn("Last request: 3", result)
                self.assertNotIn("fixture-key", result)
                self.assertIn("#read-an-empty-scan", result)
                self.assertEqual("none reached 5 pp" in result, message.startswith("Compared"))

    def test_missing_headers_and_one_priced_side(self):
        response = io.BytesIO(json.dumps([self.ref, dict(self.friday, under_price=None)]).encode())
        response.headers = {}
        with patch("urllib.request.urlopen", return_value=response), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(example.main(["basketball_nba", "player_points", "--baseline", "demo_reference",
                                           "--api-key", "fixture-key"]), 0)
        self.assertIn("Compared 1 price ", output.getvalue())
        self.assertIn("Credits remaining: unknown", output.getvalue())
        self.assertIn("Difference +4.55 pp", output.getvalue())
        self.assertNotIn("#read-an-empty-scan", output.getvalue())

    def test_offline_threshold_and_unrelated_sport(self):
        with patch("urllib.request.urlopen", side_effect=AssertionError("unexpected transport")), \
             redirect_stdout(io.StringIO()) as out:
            self.assertEqual(example.main(["--example", "--edge", "5"]), 0)
        self.assertIn("Compared 2 prices", out.getvalue())
        self.assertIn("none reached 5 pp", out.getvalue())
        self.assertNotIn("Credits remaining", out.getvalue())
        with patch.object(example.ParlayAPI, "props", return_value=[]), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(example.main(["baseball_mlb", "pitcher_strikeouts", "--api-key", "fixture-key"]), 0)
        self.assertIn("No rows returned on this page", out.getvalue())
        self.assertNotIn("#read-an-empty-scan", out.getvalue())

    def test_offline_cli(self):
        with patch("urllib.request.urlopen", side_effect=AssertionError("unexpected transport")), \
             patch.dict("os.environ", {"PARLAY_API_KEY": "unused-demo"}), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(example.main(["--example"]), 0)
        self.assertIn("Sunday: Over +150", out.getvalue())
        self.assertIn("Difference +4.55 pp", out.getvalue())
        self.assertEqual(out.getvalue().count("Difference"), 1)


if __name__ == "__main__":
    unittest.main()
