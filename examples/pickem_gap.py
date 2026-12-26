#!/usr/bin/env python3
"""Where do PrizePicks, Underdog and Sleeper differ on the same player and stat right now?

Standard library only. One request, 3 credits, with your own ParlayAPI key in PARLAY_API_KEY.
    python3 pickem_gap.py --dry-run          # show the budget, send nothing
    python3 pickem_gap.py --sport basketball_nba --markets player_points

A difference between two lines is not a sign that either one is wrong or worth playing.
Games that have started are left out.
Not betting advice. 21+.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

APPS = ("prizepicks", "underdog", "sleeper")
CREDITS = 3  # one /props request


# The apps and books spell some stats differently. These spellings are one full game stat.
SAME_STAT = (
    "player_pass_yds player_passing_yards player_pass_yards",
    "player_rush_yds player_rushing_yards player_rush_yards",
    "player_receiving_yards player_rec_yds player_reception_yds player_receiving_yds",
    "player_pass_tds player_passing_tds player_passing_touchdowns",
    "player_pass_completions player_passing_completions player_completions",
    "player_pass_attempts player_passing_attempts",
    "player_rush_attempts player_rushing_attempts",
    "player_longest_reception player_longest_rec",
    "player_longest_completion player_longest_passing_completion",
    "player_pass_interceptions player_passing_interceptions player_interceptions_thrown "
    "player_ints_thrown player_interceptions",
    "player_rush_reception_yds player_rush_plus_rec_yds player_rushing_and_receiving_yards "
    "player_rushing_+_receiving_yards player_rushing_receiving_yards player_rush_rec_yds "
    "player_rush___rec_yards player_rush__rec_yards",
    "player_pass_rush_yds player_pass_plus_rush_yds player_passing_and_rushing_yards "
    "player_passing_+_rushing_yards player_passing_rushing_yards player_pass___rush_yards",
    "player_field_goals_made player_fg_made player_field_goal_made player_field_goals",
    "player_pats player_xp_made player_extra_point_made player_extra_points_made",
    "player_rec_targets player_receiving_targets player_targets",
    "player_threes player_threes_made player_three_pointers_made player_three_pointers",
    "player_pts_rebs_asts player_points_rebounds_assists player_pra player_pts_reb_ast",
    "player_pts_rebs player_points_rebounds",
    "player_pts_asts player_points_assists player_points_and_assists",
    "player_rebs_asts player_rebounds_assists player_assists_rebounds",
)
ONE_NAME = {name: group.split()[0] for group in SAME_STAT for name in group.split()}


def spellings(markets):
    """The requested market keys plus every other spelling of the same stats."""
    wanted = []
    for name in filter(None, (part.strip() for part in markets.split(","))):
        same = next((g.split() for g in SAME_STAT if name in g.split()), [name])
        wanted += [n for n in same if n not in wanted]
    return ",".join(wanted)


def start_time(row):
    try:
        start = datetime.fromisoformat((row.get("commence_time") or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return start if start.tzinfo else None


def game_id(row):
    return row.get("canonical_event_id") or row.get("event_id")


def pregame(rows, now=None):
    """Rows of games that have not started. No readable start time counts as started."""
    now = now or datetime.now(timezone.utc)
    begun = {game_id(r) for r in rows if (start_time(r) or now) < now}
    return [r for r in rows if game_id(r) not in begun and (start_time(r) or now) > now]


def game_label(row):
    teams = f"{row.get('away_team') or '?'} at {row.get('home_team') or '?'}"
    return f"{row.get('game_date') or (row.get('commence_time') or '')[:10]} {teams}"


def number(low, high=None):
    def parse(text):
        value = int(text)
        if value < low or (high is not None and value > high):
            limit = f"from {low} to {high}" if high is not None else f"at least {low}"
            raise argparse.ArgumentTypeError(f"must be {limit}")
        return value
    return parse


def warnings(headers):
    if headers.get("x-result-has-more") == "true":
        print("Note: the reply was cut off, so this list is incomplete. Ask for fewer markets.")
    elif headers.get("x-result-degraded") or headers.get("x-result-truncated") == "true":
        missing = headers.get("x-result-degraded") or "some sources"
        print(f"Note: the server could not read everything ({missing}), so this list is "
              "incomplete. Run it again later.")


def fetch(sport, markets, key, max_age):
    query = urllib.parse.urlencode({"bookmakers": ",".join(APPS), "markets": spellings(markets),
                                    "maxAgeSec": max_age, "limit": 10000})
    url = f"https://parlay-api.com/v1/sports/{urllib.parse.quote(sport, safe='')}/props?{query}"
    request = urllib.request.Request(url, headers={"User-Agent": "parlayapi-pickem-example"})
    request.add_unredirected_header("X-API-Key", key)  # never sent on to another address
    with urllib.request.urlopen(request, timeout=90) as response:
        return json.load(response), dict((k.lower(), v) for k, v in response.headers.items())


def app_lines(rows, max_age, now=None):
    """{(game, player, market): {app: row}} for full-game, single-player, standard lines."""
    board = {}
    for row in pregame(rows, now):
        app, player, age = row.get("bookmaker"), row.get("player") or "", row.get("age_seconds")
        if app not in APPS or row.get("line") is None or "+" in player:  # "A + B" is a combo
            continue
        if row.get("period") != "FULL" or row.get("odds_type") not in (None, "standard"):
            continue  # part of a game, or a goblin, demon or other special line
        if age is None or age > max_age:
            continue
        market = row.get("market_key")
        if not str(game_id(row) or "").strip() or not player.strip() or not (market or "").strip():
            continue  # unknown identities must never match each other
        key = (game_id(row), player, ONE_NAME.get(market, market))
        best = board.setdefault(key, {}).get(app)
        if best is None or age < best["age_seconds"]:  # a moved line: keep the latest seen
            board[key][app] = row
    return board


def gaps(rows, max_age=600, min_gap=0.5, now=None):
    """[(gap, player, market, {app: row})], widest first."""
    found = []
    for (_, player, market), apps in app_lines(rows, max_age, now).items():
        if len(apps) < 2:
            continue
        lines = [row["line"] for row in apps.values()]
        gap = max(lines) - min(lines)
        if gap >= min_gap:
            found.append((gap, player, market, apps))
    return sorted(found, key=lambda item: (-item[0], item[1], item[2]))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Pick'em line differences between apps.")
    parser.add_argument("--sport", default="basketball_nba")
    parser.add_argument("--markets", default="player_points", help="comma separated market keys")
    parser.add_argument("--min-gap", type=float, default=0.5)
    parser.add_argument("--max-age", type=number(1, 3600), default=600,
                        help="seconds since a line was seen, 1 to 3600")
    parser.add_argument("--top", type=number(1), default=25)
    parser.add_argument("--dry-run", action="store_true", help="show the budget and stop")
    args = parser.parse_args(argv)

    print(f"Budget: 1 request, {CREDITS} credits.")
    if args.dry_run:
        print("Dry run: nothing was sent.")
        return 0
    key = os.environ.get("PARLAY_API_KEY", os.environ.get("PARLAYAPI_KEY", "")).strip()
    if not key:
        print("No API key, so nothing was sent. Get a free key (1,000 credits a month, no card) at\n"
              "https://parlay-api.com/signup and set PARLAY_API_KEY privately.", file=sys.stderr)
        return 2
    try:
        rows, headers = fetch(args.sport, args.markets, key, args.max_age)
    except urllib.error.HTTPError as error:
        with error:
            body = error.read(500).decode("utf-8", "replace")
        print(f"The API answered {error.code}: {body}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as error:
        print(f"The request failed: {error}", file=sys.stderr)
        return 1

    found = gaps(rows, args.max_age, args.min_gap)
    print(f"{len(rows)} rows. Player and stat pairs that differ by {args.min_gap:g} or more: {len(found)}.")
    print(f"Left out: {len(rows) - len(pregame(rows))} rows of games that started or have no start time.")
    warnings(headers)
    for _, player, market, apps in found[: args.top]:
        lines = ", ".join(f"{app} {apps[app]['line']:g} ({apps[app]['age_seconds']:.0f}s)"
                          for app in APPS if app in apps)
        print(f"  {player:24} {market:16} {lines}  [{game_label(next(iter(apps.values())))}]")
    if len(found) > args.top:
        print(f"  ... {len(found) - args.top} more (raise --top)")
    print(f"Credits used: {headers.get('x-requests-last', '?')}, "
          f"left: {headers.get('x-requests-remaining', '?')}.")
    print("Players are matched by exact name, so some are missed. The number in brackets is how\n"
          "long ago the line was seen: check the app before relying on it. Where an app row shows\n"
          "+100, -100 and 50 percent, that is a placeholder, not a price. Not betting advice. 21+.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
