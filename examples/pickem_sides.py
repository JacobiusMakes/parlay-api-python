#!/usr/bin/env python3
"""What do sportsbook prices say about a PrizePicks, Underdog or Sleeper line?

For each app line, take the sportsbooks that price both over and under at that same line,
remove the margin from each book's pair and average the chance of the over. When no book
prices that line, show how far the books' own main line is from it.

Standard library only. One request, 3 credits, with your own ParlayAPI key in PARLAY_API_KEY.
    python3 pickem_sides.py --with-gaps --estimate 240  # monthly estimate, no request
    python3 pickem_sides.py --dry-run        # show the budget, send nothing
    python3 pickem_sides.py --sport basketball_nba --markets player_points

The percent is what those prices imply, not a forecast. Pick'em payouts depend on the entry,
so no expected value is worked out. Games that have started are left out.
Not betting advice. 21+.
"""
import argparse
import json
import os
import statistics
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

APPS = ("prizepicks", "underdog", "sleeper")
BOOKS = ("draftkings", "fanduel", "betmgm", "betrivers", "caesars", "bovada")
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
    query = urllib.parse.urlencode({"bookmakers": ",".join(APPS + BOOKS), "markets": spellings(markets),
                                    "maxAgeSec": max_age, "limit": 10000})
    url = f"https://parlay-api.com/v1/sports/{urllib.parse.quote(sport, safe='')}/props?{query}"
    request = urllib.request.Request(url, headers={"User-Agent": "parlayapi-pickem-example"})
    request.add_unredirected_header("X-API-Key", key)  # never sent on to another address
    with urllib.request.urlopen(request, timeout=90) as response:
        return json.load(response), dict((k.lower(), v) for k, v in response.headers.items())


def chance(american):
    return 100 / (american + 100) if american > 0 else -american / (100 - american)


def no_vig_over(over, under):
    a, b = chance(over), chance(under)
    return a / (a + b)


def index_page(rows, max_age, now):
    """Choose the latest eligible line per app once for both reports."""
    apps, books = {}, {}
    for row in pregame(rows, now):
        source, player, age = row.get("bookmaker"), row.get("player") or "", row.get("age_seconds")
        line = row.get("line")
        if line is None or "+" in player or row.get("period") != "FULL":  # "A + B" is a combo
            continue
        if age is None or age > max_age:
            continue
        market = row.get("market_key")
        if not str(game_id(row) or "").strip() or not player.strip() or not (market or "").strip():
            continue  # unknown identities must never match each other
        key = (game_id(row), player, ONE_NAME.get(market, market))
        if source in APPS and row.get("odds_type") in (None, "standard"):
            best = apps.get(key + (source,))
            if best is None or age < best["age_seconds"]:  # a moved line: keep the latest seen
                apps[key + (source,)] = row
        elif source in BOOKS and row.get("over_price") and row.get("under_price"):
            lines = books.setdefault(key, {}).setdefault(source, {})
            if line not in lines or age < lines[line]["age_seconds"]:
                lines[line] = row
    return apps, books


def print_gaps(apps, top):
    by_selection = {}
    for (game, player, market, source), row in apps.items():
        by_selection.setdefault((game, player, market), {})[source] = row
    found = []
    for (_, player, market), quotes in by_selection.items():
        lines = [row["line"] for row in quotes.values()]
        distance = max(lines) - min(lines)
        if distance >= 0.5:
            found.append((distance, player, market, quotes))
    found.sort(key=lambda item: (-item[0], item[1], item[2]))
    print(f"App line gaps on this page: {len(found)} (at least 0.5)")
    for _, player, market, quotes in found[:top]:
        prices = ", ".join(f"{app} {quotes[app]['line']:g}" for app in APPS if app in quotes)
        print(f"  {player:24} {market:16} {prices}  [{game_label(next(iter(quotes.values())))}]")


def compare(rows, max_age=600, min_books=2, now=None):
    """(priced, moved): app lines with a fair over chance, and app lines the books left.

    priced: [(player, market, app, line, chance_of_over, books, game)], furthest from even first.
    moved:  [(player, market, app, line, books_median_line, books, game)], widest first.
    """
    apps, books = index_page(rows, max_age, now)
    return compare_index(apps, books, min_books)


def compare_index(apps, books, min_books):
    priced, moved = [], []
    for (game, player, market, app), row in apps.items():
        line, quoted = row["line"], books.get((game, player, market), {})
        fair = [no_vig_over(q[line]["over_price"], q[line]["under_price"])
                for q in quoted.values() if line in q]
        if len(fair) >= min_books:
            priced.append((player, market, app, line, sum(fair) / len(fair), len(fair),
                           game_label(row)))
        elif not fair and len(quoted) >= min_books:
            # a book's main line is the one whose two chances are closest to each other
            mains = [min(q, key=lambda ln: abs(no_vig_over(q[ln]["over_price"],
                                                           q[ln]["under_price"]) - 0.5))
                     for q in quoted.values()]
            middle = statistics.median(mains)
            if middle != line:
                moved.append((player, market, app, line, middle, len(mains), game_label(row)))
    priced.sort(key=lambda p: (-abs(p[4] - 0.5), p[0], p[2]))
    moved.sort(key=lambda m: (-abs(m[4] - m[3]), m[0], m[2]))
    return priced, moved


def main(argv=None):
    parser = argparse.ArgumentParser(description="Sportsbook prices next to pick'em lines.")
    parser.add_argument("--sport", default="basketball_nba")
    parser.add_argument("--markets", default="player_points", help="comma separated market keys")
    parser.add_argument("--min-books", type=number(1), default=2)
    parser.add_argument("--max-age", type=number(1, 3600), default=600,
                        help="seconds since a line was seen, 1 to 3600")
    parser.add_argument("--top", type=number(1), default=15)
    parser.add_argument("--dry-run", action="store_true", help="show the budget and stop")
    parser.add_argument("--with-gaps", action="store_true",
                        help="also show app lines at least 0.5 apart from the same response")
    parser.add_argument("--estimate", type=number(1), metavar="CHECKS",
                        help="estimate credits for this many checks and exit without a request")
    args = parser.parse_args(argv)

    if args.estimate is not None:
        cost = args.estimate * CREDITS
        print(f"{args.estimate:,} checks at one page per check: {cost:,} credits.")
        if args.with_gaps:
            print(f"Running pickem_gap.py and pickem_sides.py separately: {2 * cost:,} credits.")
        print("Estimate only, nothing was sent. Count extra pages and retries separately.")
        return 0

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

    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        print("Unexpected props response. Check usage before retrying.", file=sys.stderr)
        return 1
    now = datetime.now(timezone.utc)
    apps, books = index_page(rows, args.max_age, now)
    priced, moved = compare_index(apps, books, args.min_books)
    print(f"{len(rows)} rows.")
    print(f"Left out: {len(rows) - len(pregame(rows, now))} rows of games that started or have no start time.")
    warnings(headers)
    if args.with_gaps:
        print_gaps(apps, args.top)
    print(f"\nApp line also priced by {args.min_books}+ sportsbooks "
          f"({len(priced)}), furthest from even first:")
    for player, market, app, line, over, count, game in priced[: args.top]:
        side, share = ("over", over) if over >= 0.5 else ("under", 1 - over)
        print(f"  {player:24} {market:16} {app:10} {line:5g}  books: {side} {share:.0%} ({count})  "
              f"[{game}]")
    print(f"\nNone of those sportsbooks prices both sides of the app's line ({len(moved)}), "
          "widest difference first:")
    for player, market, app, line, middle, count, game in moved[: args.top]:
        print(f"  {player:24} {market:16} {app:10} {line:5g}  books' main line {middle:g} ({count})  "
              f"[{game}]")
    print(f"\nCredits used: {headers.get('x-requests-last', '?')}, "
          f"left: {headers.get('x-requests-remaining', '?')}.")
    print("The percent is the sportsbooks' prices with the margin removed, not a forecast and not\n"
          "a promise. Where an app row shows +100, -100 and 50 percent, that is a placeholder, not\n"
          "a price. App payouts depend on the entry, so no expected value is shown. Players are\n"
          "matched by exact name. Check the app before relying on a line. Not betting advice. 21+.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
