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
