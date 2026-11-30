"""Exercise the SDK's HTTP and redirect handling without opening any sockets."""
import io
import json
import unittest
import urllib.request
from email.message import Message
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from urllib.response import addinfourl

from parlay_api import InvalidAPIKeyError, ParlayAPI, ParlayAPIError


class RecordedHTTPS(urllib.request.HTTPSHandler):
    def __init__(self, responses):
        super().__init__()
        self.responses = iter(responses)
        self.requests = []

    def https_open(self, request):
        self.requests.append(request)
        status, headers, payload = next(self.responses)
        metadata = Message()
        for key, value in headers.items():
            metadata[key] = value
        response = addinfourl(io.BytesIO(json.dumps(payload).encode()),
                              metadata, request.full_url, status)
        response.msg = "fixture"
        return response


class OddsCoverageTests(unittest.TestCase):
    def setUp(self):
        self.client = ParlayAPI("unit-test-key")
        self.real_build_opener = urllib.request.build_opener

    def serve_coverage(self, replies):
        handler = RecordedHTTPS(replies)
        self.addCleanup(patch.stopall)
        patch("urllib.request.build_opener", side_effect=lambda *handlers:
              self.real_build_opener(handler, *handlers)).start()
        return handler.requests

    def test_filtered_report_keeps_source_rows_and_uses_header(self):
        report = {"sources": [{"source": "bet365", "games_covered": 0, "games_in_play": 3,
                               "latest_age_seconds": None}], "sources_count": 0}
        requests = self.serve_coverage([(200, {"x-requests-last": "0"}, report)])
        result = self.client.odds_coverage(
            "soccer_epl", regions="us,uk", markets=("h2h", "totals"),
            bookmakers=["bet365", "caesars"], event_ids=iter(["abc", "def"]),
            commence_time_from="2026-11-30T00:00:00Z", commence_time_to="2026-11-30T12:00:00Z",
            include_live=True, fresh_within_seconds=60)
        self.assertEqual(result, report)
        self.assertEqual(self.client.last_quota.requests_last, 0)
        self.assertEqual(len(requests), 1)
        req = requests[0]
        self.assertEqual(req.get_method(), "GET")
        url = urlsplit(req.full_url)
        self.assertEqual((url.scheme, url.netloc, url.path),
                         ("https", "parlay-api.com", "/v1/sports/soccer_epl/odds/coverage"))
        self.assertEqual(parse_qs(url.query), {
            "regions": ["us,uk"], "markets": ["h2h,totals"], "bookmakers": ["bet365,caesars"],
            "eventIds": ["abc,def"], "commenceTimeFrom": ["2026-11-30T00:00:00Z"],
            "commenceTimeTo": ["2026-11-30T12:00:00Z"], "live": ["false"],
            "include_live": ["true"], "fresh_within_seconds": ["60"]})
        self.assertEqual(req.get_header("X-api-key"), "unit-test-key")
        self.assertNotIn("unit-test-key", req.full_url)

    def test_empty_board_date_and_defaults(self):
        report = {"sources": [], "sources_count": 0, "total_games_covered": 0}
        requests = self.serve_coverage([(200, {}, report)])
        self.assertEqual(self.client.odds_coverage("soccer_epl", date="2026-11-30"), report)
        self.assertEqual(parse_qs(urlsplit(requests[0].full_url).query), {
            "regions": ["us"], "markets": ["h2h"], "date": ["2026-11-30"],
            "live": ["false"], "include_live": ["false"], "fresh_within_seconds": ["900"]})

    def test_missing_key_and_plain_http_make_no_request(self):
        requests = self.serve_coverage([])
        with patch.dict("os.environ", {"PARLAYAPI_KEY": ""}):
            with self.assertRaises(InvalidAPIKeyError):
                ParlayAPI().odds_coverage("soccer_epl")
        with self.assertRaises(ValueError):
            ParlayAPI("unit-test-key", base_url="http://localhost").odds_coverage("soccer_epl")
        self.assertEqual(requests, [])

    def test_coverage_does_not_follow_redirect(self):
        requests = self.serve_coverage([(302, {"Location": "https://other.invalid/"}, {})])
        with self.assertRaisesRegex(ParlayAPIError, "HTTP 302"):
            self.client.odds_coverage("soccer_epl")
        self.assertEqual(len(requests), 1)

    def test_default_odds_read_keeps_key_private_across_redirect(self):
        handler = RecordedHTTPS([(302, {"Location": "https://other.invalid/"}, {}),
                                 (200, {}, [])])
        with patch("urllib.request.urlopen", self.real_build_opener(handler).open):
            self.assertEqual(self.client.odds("soccer_epl", bookmakers="bet365,caesars"), [])
        first, second = handler.requests
        self.assertEqual(first.get_header("X-api-key"), "unit-test-key")
        self.assertIsNone(second.get_header("X-api-key"))
        for req in handler.requests:
            self.assertNotIn("unit-test-key", req.full_url)
            self.assertNotIn("apiKey", parse_qs(urlsplit(req.full_url).query))

    def test_existing_custom_gateway_keeps_legacy_odds_auth(self):
        handler = RecordedHTTPS([(200, {}, [])])
        with patch("urllib.request.urlopen", self.real_build_opener(handler).open):
            ParlayAPI("test", base_url="https://custom.invalid").odds("soccer_epl")
        self.assertEqual(parse_qs(urlsplit(handler.requests[0].full_url).query)["apiKey"], ["test"])
