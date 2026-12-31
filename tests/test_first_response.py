"""Run the SDK's ordinary odds call against recorded HTTP shapes, without a network."""
import io
import json
import unittest
import urllib.error
from datetime import datetime, timezone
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
        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                if tz is not timezone.utc:
                    raise AssertionError("Check the sample against aware UTC")
                return cls(2026, 12, 1, tzinfo=tz)

        output = io.StringIO()
        with patch("urllib.request.urlopen", side_effect=[response]) as send, patch("sys.stdout", output):
            try:
                with patch("datetime.datetime", Clock):
                    exec(self.example, {})
            finally:
                send.assert_called_once_with("https://parlay-api.com/v1/try/basketball_nba/odds", timeout=10)
                self.output = output.getvalue()
        return self.output

    def test_prices_keep_market_time_and_book(self):
        market = {"key": "h2h", "last_update": "2026-12-01T00:00:00Z",
                  "outcomes": [{"name": "Stars", "price": 105}, {"name": "Moons", "price": -115}]}
        game = {"sport_key": "basketball_nba", "home_team": "Stars", "away_team": "Moons",
                "commence_time": "2026-12-01T01:00:00Z", "commence_time_reported": True,
                "bookmakers": [{"key": "a", "last_update": "book-clock",
                                "markets": [dict(market, key="spreads"), market]},
                               {"key": "b", "markets": [dict(market, last_update=None)]}]}
        output = self.run_example(self.sample([game, dict(game, home_team="Rockets")]))
        self.assertEqual(output.splitlines(), [
            "Games in this sample 2", "Moons at Stars 2026-12-01T01:00:00Z",
            "a 2026-12-01T00:00:00Z", "  Stars 105", "  Moons -115",
            "b time unknown", "  Stars 105", "  Moons -115",
        ])

    def game(self, start, **changes):
        return {"sport_key": "basketball_nba", "commence_time": start,
                "commence_time_reported": True, "away_team": "Moons", "home_team": "Stars",
                "bookmakers": [], **changes}

    def test_earliest_strictly_future_game_in_sample_order_on_ties(self):
        games = [
            self.game("2026-11-30T23:00:00Z"),
            self.game("2026-12-01T00:00:00Z"),
            self.game("2026-12-01T01:00:00Z"),
            self.game("2026-11-30T19:30:00.250-05:00", home_team="Rockets"),
            self.game("2026-12-01T00:30:00.250Z"),
        ]
        self.assertEqual(self.run_example(self.sample(games)).splitlines(), [
            "Games in this sample 5", "Moons at Rockets 2026-11-30T19:30:00.250-05:00",
        ])

    def test_nonempty_sample_without_a_reported_future_start(self):
        missing = self.game("2026-12-01T01:00:00Z")
        del missing["commence_time_reported"]
        games = [self.game("2026-11-30T23:00:00Z"), self.game("2026-12-01T00:00:00Z"),
                 self.game("2026-12-01T01:00:00Z", commence_time_reported=False), missing]
        self.assertEqual(self.run_example(self.sample(games)).splitlines(), [
            "Games in this sample 4", "No future start reported in this sample.",
            "Reported starts 2", "Separate minute checks 120", "Shared NBA board checks 120",
            "Credits for 20 repeats at one credit per check 2400",
        ])

    def test_after_tip_budget_merges_two_groups_and_never_prints_old_prices(self):
        games = [self.game("2026-11-30T" + clock + ":00Z",
                           bookmakers=[{"key": "old", "markets": [
                               {"key": "h2h", "outcomes": [{"name": "Stars", "price": 937}]}]}])
                 for clock in ("03:30", "00:10", "00:11", "03:10", "00:40")]
        self.assertEqual(self.run_example(self.sample(games)).splitlines(), [
            "Games in this sample 5", "No future start reported in this sample.",
            "Reported starts 5", "Separate minute checks 300", "Shared NBA board checks 170",
            "Credits for 20 repeats at one credit per check 3400",
        ])

    def test_shared_checks_use_whole_utc_minutes_even_across_midnight(self):
        # First two starts are the same instant. The last one admits one more tick.
        games = [self.game("2026-11-30T00:15:00Z"),
                 self.game("2026-11-29T19:15:00-05:00"),
                 self.game("2026-11-30T00:15:00.250Z")]
        output = self.run_example(self.sample(games))
        self.assertIn("Shared NBA board checks 61\n", output)
        self.assertIn("Credits for 20 repeats at one credit per check 1220", output)

    def test_unknown_starts_cannot_establish_zero_cost(self):
        games = [self.game("2026-11-30T00:15:00Z", commence_time_reported=False)]
        self.assertEqual(self.run_example(self.sample(games)).splitlines(), [
            "Games in this sample 1", "No future start reported in this sample.",
        ])

    def test_bad_time_or_sport_anywhere_stops_before_printing(self):
        valid = self.game("2026-12-01T02:00:00Z")
        for bad in [None, dict(valid, sport_key="baseball_mlb"), self.game(None),
                    self.game("2026-12-01T01:00:00"), self.game("2026-12-01T01:00:00+01:65"),
                    self.game("2026-02-30T01:00:00Z"), self.game("unknown")]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.run_example(self.sample([valid, bad]))
            self.assertEqual(self.output, "")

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

    def invoke(self, args, body=None, status=200, key="demo-credential", length=0, failure=False, extra=""):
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
                "GET", "/v1/sports/basketball_nba/props/coverage?markets=player_points&limit=50" + extra,
                headers={"X-API-Key": key, "Accept": "application/json"})
            conn.close.assert_called_once()
        else:
            factory.assert_not_called()
        return result, out.getvalue(), err.getvalue()

    def test_monthly_page_breakpoints(self):
        from urllib.parse import parse_qsl, urlsplit

        for pages, tier in [(333, "free"), (334, "starter"), (6666, "starter"),
                            (6667, "pro"), (33333, "pro"), (33334, "business")]:
            out = self.invoke(["--checks", str(pages), "--days", "1"])[1]
            self.assertIn("Smallest full monthly allowance: " + tier.title(), out)
            link, = [s for s in out.split() if s.startswith("https://parlay-api.com/signup?")]
            expected = dict(utm_source="python_sdk", utm_medium="example",
                            utm_campaign="nba_points_budget", utm_content="offline_" + tier)
            if tier != "free":
                expected.update(tier=tier, billing_interval="month")
            self.assertEqual(dict(parse_qsl(urlsplit(link).query)), expected)
        out = self.invoke(["--checks", "360", "--days", "10", "--pages", "2"])[1]
        self.assertIn("21,600 credits", out)
        self.assertIn("Starter fits up to 333 complete checks per day", out)
        self.assertIn("tier=pro&billing_interval=month", out)
        huge = self.invoke(["--checks", "86400", "--pages", "10000"])[1]
        self.assertIn("Above the listed", huge)
        self.assertNotIn("signup", huge)

    def test_filtered_coverage_budget(self):
        for book in ("draftkings", "fanduel"):
            data = {"sport_key": "basketball_nba", "sources": [{"bookmaker": book, "api_visible_rows": 2}]}
            args = ["--coverage", "--book", book, "--player", "Ari & Vale", "--days", "10", "--checks", "360"]
            extra = "&bookmakers=" + book + "&player=Ari+%26+Vale"
            result, out, err = self.invoke(args, data, extra=extra)
            self.assertEqual((result, err), (0, ""))
            self.assertIn(book + ": 2", out)
            self.assertNotIn("Ari", out)
            self.assertIn("utm_content=coverage_starter", out)
            self.assertNotIn(book, out.split("signup?")[1])
            for response in (dict(data, sources=[]),
                             dict(data, sources=[{"bookmaker": book, "api_visible_rows": 51}]),
                             dict(data, sources=[{"bookmaker": book, "api_visible_rows": 0}]),
                             dict(data, sources=[{"bookmaker": "other", "api_visible_rows": 1}])):
                result, out, err = self.invoke(args, response, extra=extra)
                self.assertNotIn("signup", out)
                self.assertTrue(result or "No visible rows" in out)
            for status in (403, 429, 503):
                result, out, err = self.invoke(args, data, status=status, extra=extra)
                self.assertNotIn("signup", out)
                self.assertTrue(result)

    def test_invalid_player_does_not_send_a_request(self):
        from contextlib import redirect_stderr, redirect_stdout
        import os

        for player in ("  ", "%", "a_b", "x" * 81, "demo-credential", "Ari\nVale"):
            out = io.StringIO()
            with patch.dict(os.environ, {"PARLAY_API_KEY": "demo-credential"}), \
                    patch("http.client.HTTPSConnection") as factory, redirect_stderr(out), redirect_stdout(out):
                self.assertEqual(self.run_example(["--coverage", "--player", player]), 1)
            factory.assert_not_called()
            self.assertNotIn("demo-credential", out.getvalue())
            self.assertNotIn("signup", out.getvalue())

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


class PlayerPointSnapshots(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import runpy
        from pathlib import Path

        script = Path(__file__).resolve().parents[1] / "examples/nba-player-points/points.py"
        cls.fn = runpy.run_path(str(script))
        a, b = cls.fn["demo"]()
        cls.first, cls.later = a[0], b[0]

    def test_side_identity_and_price_change(self):
        compare = self.fn["compare"]
        changes, same = compare(*self.fn["demo"]())
        self.assertEqual(same, 1)
        self.assertEqual(len(changes), 1)
        self.assertIn("Ari Vale over 22.5 points | -105 to -120", changes[0])
        self.assertEqual(compare([self.first], [dict(self.later, over_sid="new")]), ([], 1))
        self.assertEqual(compare([self.first], [dict(self.later, over_sid=None)]), ([], 1))
        self.assertEqual(compare([self.first], [dict(self.later, under_sid="new")])[1], 0)
        self.assertEqual(compare([self.first], [dict(self.later, under_price=None)])[1], 0)
        self.assertEqual(compare([self.first], [dict(self.later, over_price=120)])[1], 1)

    def test_even_money_sign_does_not_change_the_payout(self):
        compare = self.fn["compare"]
        for old in (100, -100):
            first = dict(self.first, over_price=old, under_price=-old)
            for stamp in (self.first["last_update"], self.later["last_update"]):
                with self.subTest(old=old, stamp=stamp):
                    later = dict(first, over_price=-old, under_price=old, last_update=stamp)
                    self.assertEqual(compare([first], [later]), ([], 2))
                    self.assertEqual(compare([first], [dict(later, over_sid="other")]), ([], 1))
                    self.assertEqual((first["over_price"], later["over_price"]), (old, -old))

    def test_opposite_signs_away_from_even_money_are_different(self):
        compare = self.fn["compare"]
        later = dict(self.later, over_price=105)
        changes, same = compare([self.first], [later])
        self.assertEqual((len(changes), same), (1, 1))
        self.assertIn("-105 to +105", changes[0])
        conflict = dict(later, last_update=self.first["last_update"])
        self.assertEqual(compare([self.first], [conflict]), ([], 1))

    def test_changed_or_ambiguous_selection_is_excluded(self):
        compare = self.fn["compare"]
        for change in ({"line": 23.5}, {"line": True}, {"canonical_event_id": "other"},
                       {"home_team": "Sun"}, {"game_date": "2026-12-20"}, {"player": "Other"},
                       {"bookmaker": "draftkings"}, {"period": "1H"}, {"is_suspended": True},
                       {"is_dfs_flat_payout": True}, {"dfs_normalized": True},
                       {"last_update": "2026-12-17T10:00:00+00:00"},
                       {"last_update": "2026-12-18T14:00:00"}, {"last_update": None}):
            with self.subTest(change=change):
                self.assertEqual(compare([self.first], [dict(self.later, **change)]), ([], 0))
        self.assertEqual(compare([self.first], [self.later, self.later]), ([], 0))
        self.assertEqual(compare([self.first] * 2, [self.later]), ([], 0))
        stale = dict(self.later, last_update=self.first["last_update"])
        self.assertEqual(compare([self.first], [stale]), ([], 1))
        for price in (None, False, -1, 2.1, "-110", 103.5):
            self.assertEqual(compare([self.first], [dict(self.later, over_price=price)]), ([], 1))

    def test_valid_date_and_reported_clock_required(self):
        decode = self.fn["decode"]
        compare = self.fn["compare"]
        for day in ("2026-02-30", "20261218", "2026-W51-5", "unknown"):
            with self.subTest(day=day), self.assertRaises(ValueError):
                decode(json.dumps([dict(self.first, game_date=day)]).encode())
        for value in ("2026-12-18T16:00:00+00:61", "2026-12-18T16:00:00+01:60",
                      "2026-02-30T00:00:00Z", "2026-12-18T24:00:00Z",
                      "2026-12-18T16:00:00.1234567Z"):
            with self.subTest(value=value):
                self.assertEqual(compare([self.first], [dict(self.later, last_update=value)]), ([], 0))
        for value in ("2026-12-17T10:00:00.1-05:00", "2026-12-17T15:00:00.000001Z",
                      "2026-12-17T16:00:00.12345+01:00"):
            with self.subTest(value=value):
                changes, same = compare([self.first], [dict(self.later, last_update=value)])
                self.assertEqual((len(changes), same), (1, 1))

    def test_bad_inputs_rejected(self):
        decode = self.fn["decode"]
        for value in (None, {"error": "stop"}, {"props": [self.first]}, [None], [{}],
                      [dict(self.first, sport_key="other")], [dict(self.first, market_key="other")],
                      [dict(self.first, canonical_event_id="")], [dict(self.first, player="bad\n")]):
            with self.assertRaises(ValueError):
                decode(json.dumps(value))
        with self.assertRaises(ValueError):
            decode('[{"x":1,"x":2}]')
        with self.assertRaises(ValueError):
            decode(json.dumps([self.first]), "draftkings")

    def run_cli(self, args, payload=None, key="fixture-secret", status=200, length=0,
                timeout=False, partial=False, extra_headers=None):
        import os
        from contextlib import redirect_stderr, redirect_stdout

        out, err = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, {"PARLAY_API_KEY": key}), patch("http.client.HTTPSConnection") as factory:
            conn = factory.return_value
            response = conn.getresponse.return_value
            response.read.return_value = json.dumps(payload).encode()
            if timeout:
                response.read.side_effect = TimeoutError()
            response.status, response.length = status, length
            headers = {"x-requests-last": "3", "x-requests-remaining": "997",
                       "x-result-has-more": str(partial).lower()}
            headers.update(extra_headers or {})
            response.getheader.side_effect = headers.get
            with redirect_stdout(out), redirect_stderr(err):
                try:
                    self.fn["main"](args)
                    ok = True
                except SystemExit as exc:
                    ok = False
                    print(exc, file=err)
        self.assertNotIn("fixture-secret", out.getvalue() + err.getvalue())
        if factory.called:
            factory.assert_called_once_with("parlay-api.com", timeout=12)
            conn.request.assert_called_once()
            method, route = conn.request.call_args.args
            self.assertEqual(method, "GET")
            query = ("draftkings" if "draftkings" in args else "fanduel")
            suffix = "&player=Ari+Vale" if "--player" in args else ""
            self.assertEqual(route, "/v1/sports/basketball_nba/props?markets=player_points"
                             f"&bookmakers={query}&limit=50&includeSids=true&oddsFormat=american&grouped=false"
                             + suffix)
            self.assertEqual(conn.request.call_args.kwargs["headers"]["X-API-Key"], key)
            conn.close.assert_called_once()
        return ok, factory.call_count, out.getvalue()

    def test_two_manual_snapshots_and_offline_comparison(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            a, b = (str(Path(tmp) / n) for n in ("a.json", "b.json"))
            opts = ["--book", "fanduel", "--spend-3"]
            self.assertEqual(self.run_cli(["demo"])[:2], (True, 0))
            name = str(Path(tmp) / "filtered.json")
            self.assertEqual(self.run_cli(["save", name, "--book", "draftkings", "--player",
                                          "Ari Vale", "--spend-3"],
                                         [dict(self.first, bookmaker="draftkings")])[:2], (True, 1))
            for path, row in ((a, self.first), (b, self.later)):
                ok, calls, out = self.run_cli(["save", path] + opts, [row], partial=True)
                self.assertEqual((ok, calls), (True, 1))
                self.assertIn("997", out)
                self.assertIn("Partial page", out)
                self.assertEqual(json.loads(Path(path).read_bytes()), [row])
            self.assertEqual(self.run_cli(["save", a] + opts, [])[:2], (False, 0))
            ok, calls, out = self.run_cli(["compare", a, b])
            self.assertEqual((ok, calls), (True, 0))
            self.assertIn("-105 to -120", out)
            self.assertIn("Movement is unknown", self.run_cli(["compare", b, a])[2])
            Path(a).write_text("[]")
            self.assertIn("Movement is unknown", self.run_cli(["compare", a, b])[2])
            Path(a).write_text("HTTP/2 403")
            self.assertEqual(self.run_cli(["compare", a, b])[:2], (False, 0))

    def test_save_requires_explicit_spend_and_never_retries(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            start = ["save", str(Path(tmp) / "out.json"), "--book", "fanduel"]
            for suffix in ([], ["--spend"], ["--spend-3", "--player", "fixture-secret"]):
                self.assertEqual(self.run_cli(start + suffix)[:2], (False, 0))
            for key in ("", " ", "x\n", "a b"):
                self.assertEqual(self.run_cli(start + ["--spend-3"], key=key)[:2], (False, 0))
            for n, case in enumerate(({"status": 302}, {"status": 403}, {"status": 429},
                                      {"timeout": True}, {"length": 5}, {"payload": {}},
                                      {"extra_headers": {"x-result-degraded": "sample"}},
                                      {"extra_headers": {"content-length": "9999999"}})):
                path = Path(tmp) / f"{n}.json"
                result = self.run_cli(["save", str(path), "--book", "fanduel", "--spend-3"],
                                      **dict({"payload": [self.first]}, **case))
                self.assertEqual(result, (False, 1, ""))
                self.assertEqual(path.read_bytes(), b"")
            self.assertIn("No rows", self.run_cli(start + ["--spend-3"], [])[2])

    def test_preflight_rejections_never_start_a_paid_save(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            for i, name in enumerate(("%", "Ari_Vale", "Ari\\Vale", "Ari%", " ", "A" * 81)):
                path = Path(tmp) / f"player-{i}.json"
                with self.subTest(name=name):
                    self.assertEqual(self.run_cli(["save", str(path), "--book", "fanduel",
                                                   "--player", name, "--spend-3"], [self.first]),
                                     (False, 0, ""))
                    self.assertFalse(path.exists())

    def test_offline_pair_budget(self):
        for raw in ("0", "2", "3", "5", "6", "29", "1000"):
            ok, calls, out = self.run_cli(["demo", "--remaining", raw], key="")
            self.assertEqual((ok, calls), (True, 0))
            self.assertIn(f"Single pages left: {int(raw)//3}", out)
            self.assertIn(f"New two-page pairs: {int(raw)//6}", out)
            self.assertEqual("Short of one follow-up" in out, int(raw) < 3)
        for raw in ("-1", "1e8", "3.0", "٣", "1" * 5000, "3, 3"):
            self.assertEqual(self.run_cli(["demo", "--remaining", raw])[:2], (False, 0))

    def test_budget_uses_only_reported_balance_and_usable_rows(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            def capture(n, headers, rows=None):
                path = Path(tmp) / f"{n}.json"
                ok, calls, out = self.run_cli(
                    ["save", str(path), "--book", "fanduel", "--spend-3"],
                    [self.first] if rows is None else rows, extra_headers=headers)
                self.assertEqual((ok, calls), (True, 1))
                return out
            out = capture("good", {"x-requests-remaining": "29", "x-requests-last": "3"})
            self.assertIn("Single pages left: 9", out)
            self.assertIn("New two-page pairs: 4", out)
            self.assertIn("Short of one follow-up", capture("low", {"x-requests-remaining": "2"}))
            for i, raw in enumerate((None, "-1", "4, 4", "7.5", "٣", "1"*5000)):
                out = capture(i, {"x-requests-remaining": raw})
                self.assertIn("Remaining credits: unknown", out)
                self.assertNotIn("Single pages left", out)
            warnings = [{"x-result-has-more": "true"}, {"x-result-truncated": "true"},
                        {"x-requests-last": "4"}, {"x-parlay-stale-age-seconds": "5"},
                        {"x-requests-last": None}]
            for i, header in enumerate(warnings):
                self.assertNotIn("Single pages left", capture(f"warning-{i}", header))
            self.assertNotIn("Single pages left", capture("empty", {}, []))
            self.assertNotIn("Single pages left", capture("off", {}, [dict(self.first, suspended=True)]))

    def test_ignored_filters_do_not_create_a_reusable_snapshot(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ignored.json"
            self.assertEqual(self.run_cli(
                ["save", str(path), "--book", "fanduel", "--spend-3", "--player", "Ari Vale"],
                [self.first], extra_headers={"x-ignored-parameters": "player"}), (False, 1, ""))
            self.assertEqual(path.read_bytes(), b"")

    def test_documented_demo_is_the_real_output(self):
        from pathlib import Path

        example = Path(__file__).resolve().parents[1] / "examples/nba-player-points"
        docs = (example / "README.md").read_text(encoding="utf-8")
        result = self.run_cli(["demo"])
        self.assertIn("```text\n" + result[2] + "```", docs)
        self.assertEqual(docs.count("points.py save "), 2)
        self.assertEqual(docs.count("--spend-3"), 2)


class CreditWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import contextlib
        import re
        from pathlib import Path

        cls.docs = (Path(__file__).resolve().parents[1] / "examples" / "first-response"
                    / "README.md").read_text(encoding="utf-8")
        code = re.findall(r"```python\n(.*?)\n```", cls.docs, re.S)
        cls.example = {}
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch("urllib.request.urlopen") as network:
            for block in code:
                exec(compile(block, "first-response/README.md", "exec"), cls.example)
            network.assert_not_called()
        cls.demo = output.getvalue()

    def test_cutoff_and_documented_totals(self):
        self.assertIn("```text\n" + self.demo + "```", self.docs)
        window = self.example["nba_window"]
        self.assertEqual(window(2, 1), dict(checks_covered=0, checks_short=1, credits_left=2))
        self.assertEqual(window(3, 1), dict(checks_covered=1, checks_short=0, credits_left=0))
        self.assertEqual(window(560, 180)["credits_left"], 20)
        self.assertEqual(window(560, 181, 5)["checks_covered"], 37)
        for days, interval, credits, label in [(5, 5, 720, "Free"),
                                                (28, 5, 4032, "Starter"),
                                                (28, 1, 20160, "Pro")]:
            checks = window(100000, days * 240, interval)["checks_covered"]
            self.assertEqual(3 * checks, credits)
            self.assertIn(f"| {checks:,} | {credits:,} | [{label}", self.docs)
        for invalid in (None, -1, "0", True, 1.5):
            with self.assertRaises(ValueError):
                window(invalid)
        for invalid in (0, -1, True, 2.5):
            with self.assertRaises(ValueError):
                window(123, minutes=invalid)
            with self.assertRaises(ValueError):
                window(123, interval=invalid)

    def test_response_budget_is_local_and_does_not_reuse_the_last_charge(self):
        check = self.example["remaining_window"]
        client = ParlayAPI("fixture-key")
        with self.assertRaises(ValueError):
            check(client, 240, 1)
        reply = io.BytesIO(b"[]")
        reply.headers = {"x-requests-remaining": "560", "x-requests-last": "1"}
        with patch("urllib.request.urlopen", return_value=reply) as transport:
            client.odds("basketball_nba", markets="h2h")
            self.assertEqual(check(client, 240, 1)["checks_short"], 54)
            transport.assert_called_once()

    def test_missing_malformed_or_exhausted_balance(self):
        for raw in (None, "", "bad", "-1", "0"):
            client = ParlayAPI("fixture-key")
            reply = io.BytesIO(b"[]")
            reply.headers = {} if raw is None else {"x-requests-remaining": raw}
            with patch("urllib.request.urlopen", return_value=reply) as transport:
                client.odds("basketball_nba")
                check = self.example["remaining_window"]
                if raw == "0":
                    self.assertEqual(check(client, 240, 1)["checks_short"], 240)
                else:
                    with self.assertRaises(ValueError):
                        check(client, 240, 1)
                transport.assert_called_once()


class StandaloneDownloadTests(unittest.TestCase):
    """The links in the 0.3.3 PyPI description open these two files on main."""

    examples = (("arb_finder.py", "basketball_nba"),
                ("ev_scanner.py", "basketball_nba", "player_points"))

    def launch(self, command, failure):
        import os
        from pathlib import Path
        import runpy
        import sys

        path = Path(__file__).resolve().parents[1] / "examples" / command[0]
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, "argv", list(command)), patch.object(sys, "path", sys.path[:]), \
                patch.dict(os.environ, {"PARLAY_API_KEY": "fixture-only"}), \
                patch("sys.stdout", out), patch("sys.stderr", err), \
                patch("urllib.request.urlopen", side_effect=failure) as transport:
            with self.assertRaises(SystemExit) as stop:
                runpy.run_path(str(path), run_name="__main__")
        transport.assert_called_once()
        self.assertEqual(stop.exception.code, 1)
        self.assertEqual(out.getvalue(), "")
        self.assertNotIn("fixture-only", err.getvalue())
        return err.getvalue()

    def test_one_call_and_no_raw_errors(self):
        for command in self.examples:
            for status, hint in [(401, "PARLAY_API_KEY"), (402, "billing"), (403, "credits"),
                                 (429, "Retry-After"), (503, "failed")]:
                with self.subTest(file=command[0], status=status):
                    body = io.BytesIO(b'{"detail":{"message":"fixture-only"}}')
                    failure = urllib.error.HTTPError("https://example.invalid/?key=fixture-only",
                                                     status, "fixture-only", {}, body)
                    self.assertIn(hint, self.launch(command, failure))
                    self.assertTrue(body.closed)
            self.assertIn("timeout", self.launch(command, TimeoutError("fixture-only")))

    def test_legacy_decoder_failure_requires_403_context(self):
        for command in self.examples:
            with self.assertRaises(AttributeError):
                self.launch(command, AttributeError("unrelated"))
            failure = urllib.error.HTTPError("https://example.invalid/", 403, "fixture-only",
                                             {}, io.BytesIO(b'{"detail":{"error":"HISTORICAL_LIMIT"}}'))
            with patch.object(ParlayAPI, "_handle_error", side_effect=AttributeError("fixture-only")):
                self.assertIn("HTTP 403", self.launch(command, failure))

    def test_invalid_url_and_incomplete_refusal_keep_details_private(self):
        from http.client import IncompleteRead, InvalidURL

        class Truncated(io.BytesIO):
            def read(self, *args):
                raise IncompleteRead(b"fixture-only")

        for command in self.examples:
            self.assertIn("failed", self.launch(command, InvalidURL("fixture-only")))
            failure = urllib.error.HTTPError("https://example.invalid/", 403, "fixture-only",
                                             {}, Truncated())
            self.assertIn("HTTP 403", self.launch(command, failure))
            self.assertIn("timeout", self.launch(command, urllib.error.URLError(TimeoutError("fixture-only"))))


class LocalizedMoneylineTests(unittest.TestCase):
    """Run the copyable examples against a single offline public preview."""

    examples = {
        "nhl.en-CA.md": ("icehockey_nhl", "Complete markets"),
        "nhl.fr-CA.md": ("icehockey_nhl", "Marchés complets"),
        "football-1x2.es.md": ("soccer_epl", "Mercados completos"),
        "football-1x2.pt-BR.md": ("soccer_epl", "Mercados completos"),
    }

    def run_example(self, filename, events):
        from contextlib import redirect_stdout
        from pathlib import Path

        sport, _ = self.examples[filename]
        source = (Path(__file__).resolve().parents[1] / "examples" / filename).read_text("utf-8")
        _, code = source.split("```python\n")
        code, _ = code.split("\n```", 1)
        payload = io.BytesIO(json.dumps({"sport_key": sport, "events": events}).encode())
        output = io.StringIO()
        with patch("urllib.request.urlopen", return_value=payload) as request, redirect_stdout(output):
            exec(compile(code, filename, "exec"), {"__name__": "__main__"})
        request.assert_called_once_with(f"https://parlay-api.com/v1/try/{sport}/odds", timeout=10)
        return output.getvalue().splitlines()

    @staticmethod
    def game(sport, away="South"):
        outcomes = [{"name": away, "price": 200}, {"name": "North", "price": -250}]
        if sport == "soccer_epl":
            outcomes.append({"name": "Draw", "price": 300})
        market = {"key": "h2h", "outcomes": outcomes}
        return {"id": "fixture", "home_team": "North", "away_team": away,
                "bookmakers": [{"key": "sample", "markets": [market]}]}

    def test_reordered_complete_market_and_empty_board(self):
        for filename, (sport, label) in self.examples.items():
            with self.subTest(filename=filename):
                self.assertEqual(self.run_example(filename, []), [label + " 0"])
                rows = self.run_example(filename, [self.game(sport)])
                self.assertEqual(rows[0], "fixture sample ?")
                self.assertEqual(rows[-1], label + " 1")
                expected = [["North", "-250"], ["South", "+200"]]
                if sport == "soccer_epl":
                    expected.insert(1, ["Draw", "+300"])
                self.assertEqual([line.split()[:2] for line in rows[1:-1]], expected)
                total = sum(float(line.split()[-1].rstrip("%")) for line in rows[1:-1])
                self.assertAlmostEqual(total, 100, delta=0.02)

    def test_reject_ambiguous_teams(self):
        for filename, (sport, label) in self.examples.items():
            invalid = [None, "", "  ", "North", "north", " North ", " nOrTh "]
            if sport == "soccer_epl":
                invalid.extend(["Draw", "DRAW", " draw "])
            for away in invalid:
                with self.subTest(filename=filename, away=away):
                    self.assertEqual(self.run_example(filename, [self.game(sport, away)]),
                                     [label + " 0"])

    def test_skip_malformed_rows_and_keep_next_market(self):
        for filename, (sport, _) in self.examples.items():
            expected = self.run_example(filename, [self.game(sport)])
            for case in ("missing team", "null book", "null market", "null outcome", "duplicate",
                         "incomplete", "short price", "string price", "missing price"):
                with self.subTest(filename=filename, case=case):
                    game = self.game(sport)
                    books = game["bookmakers"]
                    markets = books[0]["markets"]
                    good = markets[0]
                    outcomes = good["outcomes"]
                    events = [game]
                    if case == "missing team":
                        del game["home_team"]
                        events.append(self.game(sport))
                    elif case == "null book":
                        books.insert(0, None)
                    elif case == "null market":
                        markets.insert(0, None)
                    else:
                        first = {"null outcome": None, "duplicate": outcomes[1],
                                 "short price": {"name": "South", "price": 99},
                                 "string price": {"name": "South", "price": "200"},
                                 "missing price": {"name": "South"}}.get(case)
                        bad = outcomes[1:] if case == "incomplete" else [first] + outcomes[1:]
                        markets.insert(0, {"key": "h2h", "outcomes": bad})
                    self.assertEqual(self.run_example(filename, events), expected)
