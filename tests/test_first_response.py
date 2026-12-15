"""Run the SDK's ordinary odds call against recorded HTTP shapes, without a network."""
import io
import json
import unittest
import urllib.error
from unittest.mock import patch

from parlay_api import (
    CreditLimitExceededError, InvalidAPIKeyError, ParlayAPI, ParlayAPIError,
    RateLimitedError, TierGatedError,
)


class FirstResponseTests(unittest.TestCase):
    def setUp(self):
        self.client = ParlayAPI("fixture-key")

    def check_error(self, status, body, expected_class, expected_message):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        error = urllib.error.HTTPError("https://example.invalid/odds", status,
                                      "fixture", {}, io.BytesIO(raw))
        with patch("urllib.request.urlopen", side_effect=error) as transport:
            with self.assertRaises(expected_class) as raised:
                self.client.odds("basketball_nba", markets="h2h")
        self.assertIs(type(raised.exception), expected_class)
        self.assertEqual(str(raised.exception), expected_message)
        transport.assert_called_once()

    def test_structured_refusals(self):
        cases = [
            (401, "UNAUTHORIZED", "Invalid key", InvalidAPIKeyError),
            (403, "TIER_INSUFFICIENT", "This route requires a different tier", TierGatedError),
            (403, "HISTORICAL_LIMIT", "This date exceeds your plan limit", TierGatedError),
            (403, "OUT_OF_USAGE_CREDITS", "Monthly allowance reached", CreditLimitExceededError),
            (403, "CREDIT_LIMIT_REACHED", "Budget exhausted", CreditLimitExceededError),
            (429, "TOO_MANY_REQUESTS", "Requests per second exceeded", RateLimitedError),
        ]
        for status, code, message, expected in cases:
            with self.subTest(code=code):
                self.check_error(status, {"detail": {"error": code, "message": message,
                                                     "request_id": "fixture-only"}},
                                 expected, message)

    def test_legacy_shapes_and_missing_messages(self):
        cases = [
            (403, {"message": "Credit limit exceeded for free tier"},
             CreditLimitExceededError, "Credit limit exceeded for free tier"),
            (403, {"detail": "Insufficient credits"}, CreditLimitExceededError, "Insufficient credits"),
            (403, {"detail": {"error": "FORBIDDEN", "message": "Credit limit exceeded"}},
             CreditLimitExceededError, "Credit limit exceeded"),
            (403, {"detail": {"error": "OUT_OF_USAGE_CREDITS"}},
             CreditLimitExceededError, "Credit limit exceeded"),
            (403, {"detail": {"error": "FORBIDDEN", "message": "Account cannot view credit history"}},
             TierGatedError, "Account cannot view credit history"),
            (403, {"detail": {"message": ["unexpected detail"]}}, TierGatedError, "Forbidden"),
            (401, b"Missing key", InvalidAPIKeyError, "Missing key"),
            (503, {"detail": {"message": "Temporarily unavailable"}}, ParlayAPIError,
             "HTTP 503: Temporarily unavailable"),
        ]
        for status, body, expected, message in cases:
            with self.subTest(status=status, body=body):
                self.check_error(status, body, expected, message)


class PublicNBAReadmeTests(unittest.TestCase):
    """Run the copyable Python section against local responses only."""

    @classmethod
    def setUpClass(cls):
        from pathlib import Path

        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        section = readme.split("## Test NBA odds in Python without an API key\n")[1].split("\n## ")[0]
        cls.example = compile(section.split("```python\n")[1].split("\n```")[0], "README.md", "exec")

    def sample(self, games, **changes):
        payload = {"sport_key": "basketball_nba", "events_returned": len(games), "events": games}
        return io.BytesIO(json.dumps({**payload, **changes}).encode())

    def run_example(self, response):
        output = io.StringIO()
        with patch("urllib.request.urlopen", side_effect=[response]) as send, patch("sys.stdout", output):
            try:
                exec(self.example, {})
            finally:
                send.assert_called_once_with("https://parlay-api.com/v1/try/basketball_nba/odds", timeout=10)
                self.output = output.getvalue()
        return self.output

    def test_prices_keep_market_time_and_book(self):
        market = {"key": "h2h", "last_update": "2026-12-01T00:00:00Z",
                  "outcomes": [{"name": "Stars", "price": 105}, {"name": "Moons", "price": -115}]}
        game = {"sport_key": "basketball_nba", "home_team": "Stars", "away_team": "Moons", "commence_time": "2026-12-01T01:00:00Z",
                "bookmakers": [{"key": "a", "last_update": "book-clock",
                                "markets": [dict(market, key="spreads"), market]},
                               {"key": "b", "markets": [dict(market, last_update=None)]}]}
        output = self.run_example(self.sample([game, dict(game, home_team="Rockets")]))
        self.assertEqual(output.splitlines(), [
            "Games in this sample 2", "Moons at Stars 2026-12-01T01:00:00Z",
            "a 2026-12-01T00:00:00Z", "  Stars 105", "  Moons -115",
            "b time unknown", "  Stars 105", "  Moons -115",
        ])

    def test_empty_board(self):
        self.assertEqual(self.run_example(self.sample([])), "Games in this sample 0\n")

    def test_mismatched_board(self):
        for change in ({"sport_key": "baseball_mlb"}, {"events_returned": 1}, {"events_returned": False}, {"events": {}}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.run_example(self.sample([], **change))
            self.assertEqual(self.output, "")

    def test_failed_requests_do_not_print_zero_or_retry(self):
        for error in (TimeoutError(), urllib.error.HTTPError(
                "https://example.invalid/odds", 429, "rate limited", {}, io.BytesIO())):
            with self.subTest(error=error), self.assertRaises(type(error)):
                self.run_example(error)
            self.assertEqual(self.output, "")


class PointsExample(unittest.TestCase):
    """Run the linked example with only a local HTTP fixture."""

    @classmethod
    def setUpClass(cls):
        import runpy
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        cls.run_example = staticmethod(runpy.run_path(str(root / "examples/nba-player-points/check.py"))["main"])

    def invoke(self, args, body=None, status=200, key="demo-credential", length=0, failure=False):
        from contextlib import redirect_stdout, redirect_stderr
        import os

        out, err = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, {"PARLAY_API_KEY": key}), patch("http.client.HTTPSConnection") as factory:
            conn = factory.return_value
            response = conn.getresponse.return_value
            response.status, response.length = status, length
            response.read.return_value = json.dumps(body).encode()
            if failure:
                response.read.side_effect = TimeoutError("demo-credential")
            with redirect_stdout(out), redirect_stderr(err):
                result = self.run_example(args)
        self.assertNotIn("demo-credential", out.getvalue() + err.getvalue())
        if "--coverage" in args and key.strip():
            factory.assert_called_once_with("parlay-api.com", timeout=12)
            conn.request.assert_called_once_with(
                "GET", "/v1/sports/basketball_nba/props/coverage?markets=player_points&limit=50",
                headers={"X-API-Key": key, "Accept": "application/json"})
            conn.close.assert_called_once()
        else:
            factory.assert_not_called()
        return result, out.getvalue(), err.getvalue()

    def test_cost_examples_are_offline(self):
        self.assertIn("180 credits", self.invoke([])[1])
        self.assertIn("1,080 credits", self.invoke(["--checks", "360", "--days", "1"])[1])
        self.assertIn("360 credits", self.invoke(["--pages", "2"])[1])
        for value in ("", "  "):
            self.assertEqual(self.invoke(["--coverage"], key=value)[0], 1)

    def test_counts(self):
        data = {"sport_key": "basketball_nba", "sources": []}
        self.assertIn("No sources", self.invoke(["--coverage"], data)[1])
        data["sources"].append({"bookmaker": "fixture", "api_visible_rows": 0})
        self.assertIn("fixture: 0", self.invoke(["--coverage"], data)[1])
        data["sources"][0]["api_visible_rows"] = 7
        self.assertIn("fixture: 7", self.invoke(["--checks", "360", "--coverage"], data)[1])

    def test_never_retry_or_report_missing_data_as_zero(self):
        data = {"sport_key": "basketball_nba", "sources": [{"bookmaker": "fixture", "api_visible_rows": 0}]}
        for params in ({"status": 302}, {"status": 403}, {"status": 429}, {"failure": True},
                       {"length": 10}, {"body": {}}, {"body": dict(data, sport_key="other")},
                       {"body": dict(data, sources=[None])}, {"body": dict(data, sources=data["sources"] * 2)}):
            result, out, err = self.invoke(["--coverage"], **dict({"body": data}, **params))
            self.assertTrue(err and result)
            self.assertNotIn("fixture:", out)
            self.assertNotIn("No sources", out)
