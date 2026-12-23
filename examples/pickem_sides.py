#!/usr/bin/env python3
"""What do sportsbook prices say about a PrizePicks, Underdog or Sleeper line?

For each app line, take the sportsbooks that price both over and under at that same line,
remove the margin from each book's pair and average the chance of the over. When no book
prices that line, show how far the books' own main line is from it.

Standard library only. One request, 3 credits, with your own ParlayAPI key in PARLAY_API_KEY.
    python3 pickem_sides.py --dry-run        # show the budget, send nothing
    python3 pickem_sides.py --sport basketball_nba --markets player_points

The percent is what those prices imply, not a forecast. Pick'em payouts depend on the entry,
so no expected value is worked out. Not betting advice. 21+.
"""
import argparse
import json
import os
import statistics
import sys
import urllib.error
import urllib.parse
import urllib.request

APPS = ("prizepicks", "underdog", "sleeper")
BOOKS = ("draftkings", "fanduel", "betmgm", "betrivers", "caesars", "bovada")
CREDITS = 3  # one /props request


def fetch(sport, markets, key, max_age):
    query = urllib.parse.urlencode({"bookmakers": ",".join(APPS + BOOKS), "markets": markets,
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


def compare(rows, max_age=600, min_books=2):
    """(priced, moved): app lines with a fair over chance, and app lines the books left.

    priced: [(player, market, app, line, chance_of_over, books)], furthest from even first.
    moved:  [(player, market, app, line, books_median_line, books)], widest first.
    """
    apps, books = {}, {}
    for row in rows:
        source, player, age = row.get("bookmaker"), row.get("player") or "", row.get("age_seconds")
        line = row.get("line")
        if line is None or "+" in player or row.get("period") != "FULL":  # "A + B" is a combo
            continue
        if age is None or age > max_age:
            continue
        key = (row.get("canonical_event_id") or row.get("event_id"), player, row.get("market_key"))
        if source in APPS and row.get("odds_type") in (None, "standard"):
            best = apps.get(key + (source,))
            if best is None or age < best["age_seconds"]:  # a moved line: keep the latest seen
                apps[key + (source,)] = row
        elif source in BOOKS and row.get("over_price") and row.get("under_price"):
            lines = books.setdefault(key, {}).setdefault(source, {})
            if line not in lines or age < lines[line]["age_seconds"]:
                lines[line] = row
    priced, moved = [], []
    for (game, player, market, app), row in apps.items():
        line, quoted = row["line"], books.get((game, player, market), {})
        fair = [no_vig_over(q[line]["over_price"], q[line]["under_price"])
                for q in quoted.values() if line in q]
        if len(fair) >= min_books:
            priced.append((player, market, app, line, sum(fair) / len(fair), len(fair)))
        elif not fair and len(quoted) >= min_books:
            # a book's main line is the one whose two chances are closest to each other
            mains = [min(q, key=lambda ln: abs(no_vig_over(q[ln]["over_price"],
                                                           q[ln]["under_price"]) - 0.5))
                     for q in quoted.values()]
            middle = statistics.median(mains)
            if middle != line:
                moved.append((player, market, app, line, middle, len(mains)))
    priced.sort(key=lambda p: (-abs(p[4] - 0.5), p[0], p[2]))
    moved.sort(key=lambda m: (-abs(m[4] - m[3]), m[0], m[2]))
    return priced, moved


def main(argv=None):
    parser = argparse.ArgumentParser(description="Sportsbook prices next to pick'em lines.")
    parser.add_argument("--sport", default="basketball_nba")
    parser.add_argument("--markets", default="player_points", help="comma separated market keys")
    parser.add_argument("--min-books", type=int, default=2)
    parser.add_argument("--max-age", type=int, default=600, help="seconds since a line was seen")
    parser.add_argument("--top", type=int, default=15)
    parser.add_argument("--dry-run", action="store_true", help="show the budget and stop")
    args = parser.parse_args(argv)

    print(f"Budget: 1 request, {CREDITS} credits.")
    if args.dry_run:
        print("Dry run: nothing was sent.")
        return 0
    key = (os.environ.get("PARLAY_API_KEY") or os.environ.get("PARLAYAPI_KEY") or "").strip()
    if not key:
        print("No API key, so nothing was sent. Get a free key (1,000 credits a month, no card) at\n"
              "https://parlay-api.com/signup and run: export PARLAY_API_KEY=your_key", file=sys.stderr)
        return 2
    try:
        rows, headers = fetch(args.sport, args.markets, key, args.max_age)
    except urllib.error.HTTPError as error:
        body = error.read(500).decode("utf-8", "replace")
        print(f"The API answered {error.code}: {body}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as error:
        print(f"The request failed: {error}", file=sys.stderr)
        return 1

    priced, moved = compare(rows, args.max_age, args.min_books)
    print(f"{len(rows)} rows.\n\nApp line also priced by {args.min_books}+ sportsbooks "
          f"({len(priced)}), furthest from even first:")
    for player, market, app, line, over, count in priced[: args.top]:
        side, share = ("over", over) if over >= 0.5 else ("under", 1 - over)
        print(f"  {player:24} {market:16} {app:10} {line:5g}  books: {side} {share:.0%} ({count})")
    print(f"\nNone of those sportsbooks prices both sides of the app's line ({len(moved)}), "
          "widest difference first:")
    for player, market, app, line, middle, count in moved[: args.top]:
        print(f"  {player:24} {market:16} {app:10} {line:5g}  books' main line {middle:g} ({count})")
    if headers.get("x-result-has-more") == "true":
        print("Note: the reply was cut off. Ask for fewer markets.")
    print(f"\nCredits used: {headers.get('x-requests-last', '?')}, "
          f"left: {headers.get('x-requests-remaining', '?')}.")
    print("The percent is the sportsbooks' prices with the margin removed, not a forecast and not\n"
          "a promise. Where an app row shows +100, -100 and 50 percent, that is a placeholder, not\n"
          "a price. App payouts depend on the entry, so no expected value is shown. Players are\n"
          "matched by exact name. Check the app before relying on a line. Not betting advice. 21+.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
