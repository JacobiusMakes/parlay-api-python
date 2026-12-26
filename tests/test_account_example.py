"""Execute the first keyed Python example against the installed SDK, offline."""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit


README = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf8")
INTRO = README.split("## Build an odds dashboard", 1)[0]
CODE = INTRO.split("```python\n", 1)[1].split("\n```", 1)[0]


class AccountExampleTests(unittest.TestCase):
    def run_block(self, key="current-demo", market="moneyline", body=b"[]",
                  headers=None, status=200):
        env = {"PARLAYAPI_KEY": "older-demo"}
        if key is not None:
            env["PARLAY_API_KEY"] = key
        self.calls = []

        def respond(request, **kwargs):
            self.calls.append(request)
            if status != 200:
                raise HTTPError(request.full_url, status, "refused", {},
                                io.BytesIO(json.dumps(body).encode()))
            response = io.BytesIO(body)
            response.headers = headers or {}
            return response

        code = CODE.replace('market = "moneyline"', 'market = "' + market + '"')
        buf = io.StringIO()
        with patch.dict(os.environ, env, clear=True), patch("urllib.request.urlopen", respond):
            with contextlib.redirect_stdout(buf):
                try:
                    exec(compile(code, "README.md", "exec"), {})
                except SystemExit as error:
                    print(error)
        result = buf.getvalue()
        self.assertNotIn("older-demo", result)
        self.assertNotIn("current-demo", result)
        return result

    def test_blank_key_never_falls_back_to_another_account(self):
        for key in ("", "  ", "two keys", None):
            with self.subTest(key=key):
                result = self.run_block(key)
                self.assertEqual(len(self.calls), 0)
                self.assertIn("PARLAY_API_KEY", result)

    def check_request(self, path, markets, books):
        self.assertEqual(len(self.calls), 1)
        request = self.calls[0]
        url = urlsplit(request.full_url)
        self.assertEqual((url.scheme, url.netloc, url.path), ("https", "parlay-api.com", path))
        self.assertEqual(request.get_header("X-api-key"), "current-demo")
        params = parse_qs(url.query)
        self.assertNotIn("apiKey", params)
        self.assertEqual(params["markets"], [markets])
        self.assertEqual(params["bookmakers"], [books])
        return params

    def test_moneyline_only_by_default(self):
        result = self.run_block(body=b'[{"id":"demo"}]', headers={
            "x-requests-last": "1", "x-requests-remaining": "0"})
        params = self.check_request("/v4/sports/basketball_nba/odds", "h2h", "draftkings,fanduel")
        self.assertEqual(params["regions"], ["us"])
        self.assertIn("Game rows: 1", result)
        self.assertIn("Credits charged: 1", result)
        self.assertIn("Remaining: 0", result)

    def test_points_only_by_choice(self):
        result = self.run_block(market="player_points", headers={
            "x-requests-last": "3", "x-requests-remaining": "12"})
        self.check_request("/v1/sports/basketball_nba/props", "player_points", "prizepicks,underdog")
        self.assertIn("Prop rows: 0", result)
        self.assertIn("Credits charged: 3", result)
        self.assertIn("Remaining: 12", result)
        self.assertIn("Credits for 960 calls at this cost: 2880", result)

    def test_typo_makes_no_request(self):
        self.run_block(market="typo")
        self.assertFalse(self.calls)

    def test_absent_headers_stay_unknown(self):
        result = self.run_block()
        self.assertIn("Credits charged: unknown", result)
        self.assertIn("Remaining: unknown", result)
        self.assertNotIn("960 calls", result)

    def test_no_repeat_on_an_unexpected_board(self):
        result = self.run_block(body=b'{"unexpected": "response"}')
        self.assertEqual(len(self.calls), 1)
        self.assertIn("Unexpected response", result)
        self.assertNotIn("Game rows:", result)

    def test_credit_refusal_has_billing_route_but_rate_limit_does_not(self):
        result = self.run_block(status=403, body={"detail": {"error": "OUT_OF_USAGE_CREDITS"}})
        self.assertIn("https://parlay-api.com/dashboard/billing", result)
        self.assertEqual(len(self.calls), 1)
        for status in (401, 403, 429):
            result = self.run_block(status=status, body={"message": "current-demo"})
            if status == 401:
                self.assertIn("PARLAY_API_KEY", result)
            self.assertNotIn("/billing", result)
            self.assertNotIn("Game rows:", result)
            self.assertEqual(len(self.calls), 1)

    def test_workloads_match_the_selected_plan(self):
        checks = 12 * 4 * 20
        self.assertIn("960 credits", INTRO)
        self.assertIn("3,840 credits", INTRO)
        for name, cost in [("moneyline", checks), ("both", 4 * checks)]:
            links = [url for url in re.findall(r'\]\((https://parlay-api.com/signup[^)]+)\)', INTRO)
                     if url.endswith("utm_content=" + name)]
            self.assertEqual(len(links), 1)
            params = parse_qs(urlsplit(links[0]).query)
            self.assertEqual(params.get("tier"), ["starter"] if cost > 1000 else None)
            self.assertLessEqual(cost, 20000)


if __name__ == "__main__":
    unittest.main()
