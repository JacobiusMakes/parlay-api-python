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
