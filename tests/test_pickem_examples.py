import contextlib
import importlib.util
import io
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def load(name):
    spec = importlib.util.spec_from_file_location(name, EXAMPLES / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gap, sides = load("pickem_gap"), load("pickem_sides")


def row(app, line, player="Alex Sample", over=100, under=-100, age=10, **extra):
    return {"bookmaker": app, "line": line, "player": player, "over_price": over,
            "under_price": under, "age_seconds": age, "period": "FULL",
            "market_key": "player_points", "canonical_event_id": "game1",
            "commence_time": "2099-01-02T01:00:00Z", "game_date": "2099-01-01",
            "away_team": "Away Club", "home_team": "Home Club", **extra}


def run(module, argv, env):
    out, err = io.StringIO(), io.StringIO()
    with patch.dict(os.environ, env, clear=True), contextlib.redirect_stdout(out), \
            contextlib.redirect_stderr(err):
        code = module.main(argv)
    return code, out.getvalue(), err.getvalue()


class Gap(unittest.TestCase):
    def test_widest_first_and_single_app_left_out(self):
        rows = [row("prizepicks", 20.5), row("underdog", 21), row("sleeper", 22.5),
                row("prizepicks", 5.5, "Blair Example"), row("sleeper", 6, "Blair Example"),
                row("underdog", 9.5, "Casey Demo")]
        self.assertEqual([(g[0], g[1]) for g in gap.gaps(rows)],
                         [(2.0, "Alex Sample"), (0.5, "Blair Example")])

    def test_specials_combos_parts_and_old_rows_do_not_make_a_gap(self):
        rows = [row("underdog", 20.5),
                row("prizepicks", 30.5, odds_type="demon"),
                row("prizepicks", 30.5, age=900),
                row("prizepicks", 10.5, period="1H"),
                row("prizepicks", 30.5, "Alex Sample + Blair Example"),
                row("sleeper", 20.5, odds_type=None),
                row("underdog", 40.5, "Alex Sample + Blair Example")]
        self.assertEqual(gap.gaps(rows), [])

    def test_a_moved_line_uses_the_row_seen_last(self):
        rows = [row("prizepicks", 11.5, age=70), row("prizepicks", 12.5, age=15),
                row("underdog", 12.5)]
        self.assertEqual(gap.gaps(rows), [])


class Sides(unittest.TestCase):
    def test_margin_is_removed_at_the_apps_line(self):
        rows = [row("prizepicks", 20.5),
                row("draftkings", 20.5, over=-150, under=120),
                row("fanduel", 20.5, over=-150, under=120),
                row("betmgm", 25.5, over=300, under=-400),
                row("caesars", 20.5, over=-110, under=None)]
        priced, moved = sides.compare(rows)
        self.assertEqual(len(priced), 1)
        self.assertEqual(priced[0][:4] + priced[0][5:6],
                         ("Alex Sample", "player_points", "prizepicks", 20.5, 2))
        self.assertAlmostEqual(priced[0][4], 0.6 / (0.6 + 100 / 220))
        self.assertEqual(moved, [])

    def test_no_price_at_the_line_shows_the_books_main_line(self):
        rows = [row("underdog", 20.5),
                row("draftkings", 22.5, over=-110, under=-110),
                row("draftkings", 26.5, over=250, under=-350),
                row("fanduel", 23.5, over=-115, under=-105)]
        priced, moved = sides.compare(rows)
        self.assertEqual(priced, [])
        self.assertEqual(moved, [("Alex Sample", "player_points", "underdog", 20.5, 23.0, 2,
                                  "2099-01-01 Away Club at Home Club")])

    def test_the_fifty_percent_on_an_app_row_is_never_counted_as_a_price(self):
        rows = [row("prizepicks", 20.5), row("underdog", 20.5), row("sleeper", 20.5)]
        self.assertEqual(sides.compare(rows), ([], []))


class SpellingsAndStartedGames(unittest.TestCase):
    def test_two_spellings_of_one_stat_are_joined(self):
        rows = [row("prizepicks", 185.5, market_key="player_pass_yds"),
                row("sleeper", 189.5, market_key="player_passing_yards"),
                row("underdog", 192.5, market_key="player_pass_yards"),
                row("sleeper", 75.5, "Blair Example", market_key="player_receiving_yards"),
                row("fanduel", 75.5, "Blair Example", market_key="player_rec_yds"),
                # a different stat for the same player must not be joined
                row("prizepicks", 1.5, market_key="player_int"),
                row("sleeper", 0.5, market_key="player_interceptions")]
        found = gap.gaps(rows)
        self.assertEqual([(g[0], g[2], sorted(g[3])) for g in found],
                         [(7.0, "player_pass_yds", ["prizepicks", "sleeper", "underdog"])])
        priced, moved = sides.compare(rows, min_books=1)
        self.assertEqual([(p[0], p[1], p[5]) for p in priced],
                         [("Blair Example", "player_receiving_yards", 1)])
        self.assertEqual(moved, [])

    def test_started_and_undated_games_are_left_out(self):
        for start in ("2020-01-01T13:00:00.000-05:00", "2020-01-01T18:00:00Z", "", None):
            rows = [row("prizepicks", 22.5, commence_time=start),
                    row("underdog", 20.5, commence_time=start),
                    row("draftkings", 14.5, commence_time=start),
                    row("fanduel", 14.5, commence_time=start)]
            self.assertEqual(gap.gaps(rows), [], start)
            self.assertEqual(sides.compare(rows), ([], []), start)

    def test_one_past_start_time_removes_the_whole_game(self):
        rows = [row("prizepicks", 22.5), row("underdog", 20.5),
                row("sleeper", 20.5, commence_time="2020-01-01T18:00:00Z")]
        self.assertEqual(gap.gaps(rows), [])

    def test_every_spelling_is_asked_for(self):
        for module in (gap, sides):
            self.assertEqual(module.spellings("player_points"), "player_points")
            asked = module.spellings("player_pass_completions, player_points").split(",")
            self.assertIn("player_completions", asked)
            self.assertIn("player_points", asked)


def answer(body, headers):
    def reply(request, timeout):
        response = io.BytesIO(json.dumps(body).encode())
        response.headers = headers
        return response
    return patch("urllib.request.urlopen", side_effect=reply)


class SharedPage(unittest.TestCase):
    def test_same_response_gives_both_views_with_one_charge(self):
        rows = [row("prizepicks", 20.5), row("underdog", 21.5),
                row("draftkings", 20.5, over=-150, under=120),
                row("fanduel", 20.5, over=-150, under=120)]
        headers = {"X-Requests-Last": "3", "X-Requests-Remaining": "997"}
        with answer(rows, headers) as send:
            code, out, _ = run(sides, ["--with-gaps"], {"PARLAY_API_KEY": "fixture"})
        self.assertEqual((code, send.call_count), (0, 1))
        self.assertIn("prizepicks 20.5, underdog 21.5", out)
        self.assertIn("over 57% (2)", out)
        self.assertEqual(out.count("Credits used: 3, left: 997."), 1)
        for source in sides.APPS + sides.BOOKS:
            self.assertIn(source, send.call_args.args[0].full_url)

    def test_no_match_across_anonymous_games_or_players(self):
        for missing in [dict(canonical_event_id=None), dict(canonical_event_id=" "),
                        dict(player=""), dict(market_key=None)]:
            rows = [row(app, line, **missing) for app, line in
                    [("prizepicks", 20.5), ("underdog", 21.5),
                     ("draftkings", 20.5), ("fanduel", 20.5)]]
            self.assertEqual(sides.compare(rows), ([], []))
            self.assertEqual(gap.gaps(rows), [])
            with answer(rows, {}):
                _, out, _ = run(sides, ["--with-gaps"], {"PARLAY_API_KEY": "fixture"})
            self.assertIn("App line gaps on this page: 0", out)

    def test_shared_page_preserves_game_scope_and_exclusions(self):
        rows = [row("prizepicks", 20.5), row("underdog", 21.5, canonical_event_id="game2"),
                row("sleeper", 25.5, period="1H"), row("sleeper", 22.5, age=601),
                row("sleeper", 24.5, odds_type="goblin")]
        with answer(rows, {"X-Result-Has-More": "true"}) as send:
            _, out, _ = run(sides, ["--with-gaps"], {"PARLAY_API_KEY": "fixture"})
        self.assertEqual(send.call_count, 1)
        self.assertIn("App line gaps on this page: 0", out)
        self.assertIn("incomplete", out)

    def test_gap_uses_latest_line_and_does_not_need_sportsbooks(self):
        rows = [row("prizepicks", 21.5, age=15), row("prizepicks", 25, age=100),
                row("underdog", 20.5)]
        with answer(rows, {}):
            _, out, _ = run(sides, ["--with-gaps"], {"PARLAY_API_KEY": "fixture"})
        self.assertIn("prizepicks 21.5, underdog 20.5", out)
        self.assertNotIn("prizepicks 25", out)
        self.assertIn("App line gaps on this page: 1", out)

    def test_monthly_estimate_is_always_offline_even_with_key(self):
        with patch("urllib.request.urlopen", side_effect=AssertionError("sent")):
            for checks in (240, 480):
                code, out, _ = run(sides, ["--with-gaps", "--estimate", str(checks)],
                                   {"PARLAY_API_KEY": "fixture"})
                self.assertEqual(code, 0)
                self.assertIn(f"{checks*3:,} credits", out)
                self.assertIn(f"{checks*6:,} credits", out)
                self.assertIn("nothing was sent", out)
            with self.assertRaises(SystemExit):
                run(sides, ["--estimate", "0"], {"PARLAY_API_KEY": "fixture"})

    def test_original_mode_is_still_prices_only(self):
        with answer([row("prizepicks", 20.5), row("underdog", 21.5)], {}):
            _, out, _ = run(sides, [], {"PARLAY_API_KEY": "fixture"})
        self.assertNotIn("App line gaps", out)


class CommandLine(unittest.TestCase):
    def test_each_row_names_its_game(self):
        rows = [row("prizepicks", 20.5), row("underdog", 22.5), row("draftkings", 20.5),
                row("fanduel", 20.5)]
        for module in (gap, sides):
            with answer(rows, {}):
                _, out, _ = run(module, [], {"PARLAY_API_KEY": "fixture"})
            self.assertIn("[2099-01-01 Away Club at Home Club]", out)
            self.assertNotIn("incomplete", out)

    def test_an_incomplete_reply_is_said_to_be_incomplete(self):
        for module in (gap, sides):
            for headers in ({"X-Result-Degraded": "fanduel", "X-Result-Truncated": "true"},
                            {"X-Result-Truncated": "true"}, {"X-Result-Has-More": "true"}):
                with answer([], headers):
                    _, out, _ = run(module, [], {"PARLAY_API_KEY": "fixture"})
                self.assertIn("this list is incomplete", out)

    def test_values_that_cannot_work_stop_before_any_credit_is_spent(self):
        cases = [(sides, ["--min-books", "0"])]
        cases += [(m, a) for m in (gap, sides)
                  for a in (["--max-age", "3601"], ["--max-age", "0"], ["--top", "0"])]
        for module, argv in cases:
            with patch("urllib.request.urlopen", side_effect=AssertionError("sent")):
                with self.assertRaises(SystemExit, msg=argv) as stop:
                    run(module, argv, {"PARLAY_API_KEY": "fixture"})
            self.assertEqual(stop.exception.code, 2)

    def test_blank_prompt_does_not_bill_legacy_key(self):
        for module in (gap, sides):
            for key in ("", "   "):
                with patch("urllib.request.urlopen", side_effect=AssertionError("sent")):
                    code, _, _ = run(module, [], {"PARLAY_API_KEY": key, "PARLAYAPI_KEY": "fixture"})
                self.assertEqual(code, 2)

    def test_invalid_page_never_reports_zero_gaps(self):
        for payload in ({"error": "unknown"}, [None]):
            with answer(payload, {}) as send:
                code, out, err = run(sides, ["--with-gaps"], {"PARLAY_API_KEY": "fixture"})
            self.assertEqual((code, send.call_count), (1, 1))
            self.assertIn("Unexpected props response", err)
            self.assertNotIn("App line gaps", out)

    def test_without_a_key_nothing_is_sent(self):
        for module in (gap, sides):
            with patch("urllib.request.urlopen", side_effect=AssertionError("sent")):
                code, out, err = run(module, [], {})
            self.assertEqual(code, 2)
            self.assertIn("Budget: 1 request, 3 credits.", out)
            self.assertIn("No API key, so nothing was sent", err)
            self.assertIn("https://parlay-api.com/signup", err)

    def test_dry_run_shows_the_budget_and_sends_nothing(self):
        for module in (gap, sides):
            with patch("urllib.request.urlopen", side_effect=AssertionError("sent")):
                code, out, _ = run(module, ["--dry-run"], {"PARLAY_API_KEY": "fixture"})
            self.assertEqual((code, "3 credits" in out), (0, True))

    def test_one_request_with_the_key_in_a_header_and_the_cost_shown(self):
        for module in (gap, sides):
            sent = []

            def reply(request, timeout):
                sent.append(request)
                response = io.BytesIO(b"[]")
                response.headers = {"X-Requests-Last": "3", "X-Requests-Remaining": "997"}
                return response

            with patch("urllib.request.urlopen", side_effect=reply):
                code, out, _ = run(module, [], {"PARLAY_API_KEY": "fixture"})
            self.assertEqual((code, len(sent)), (0, 1))
            self.assertIn("Credits used: 3, left: 997.", out)
            self.assertNotIn("fixture", sent[0].full_url)
            self.assertIn("limit=10000", sent[0].full_url)
            self.assertEqual(sent[0].unredirected_hdrs["X-api-key"], "fixture")

    def test_an_api_error_is_shown_without_the_key(self):
        error = sides.urllib.error.HTTPError("u", 429, "Too Many", {},
                                             io.BytesIO(b'{"error":"LIMIT"}'))
        with patch("urllib.request.urlopen", side_effect=error):
            code, out, err = run(sides, [], {"PARLAY_API_KEY": "fixture"})
        self.assertEqual(code, 1)
        self.assertIn('429: {"error":"LIMIT"}', err)
        self.assertNotIn("fixture", out + err)


if __name__ == "__main__":
    unittest.main()
