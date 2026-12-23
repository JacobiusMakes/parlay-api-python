#!/usr/bin/env python3
"""Where do PrizePicks, Underdog and Sleeper differ on the same player and stat right now?

Standard library only. One request, 3 credits, with your own ParlayAPI key in PARLAY_API_KEY.
    python3 pickem_gap.py --dry-run          # show the budget, send nothing
    python3 pickem_gap.py --sport basketball_nba --markets player_points

A difference between two lines is not a sign that either one is wrong or worth playing.
Not betting advice. 21+.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

APPS = ("prizepicks", "underdog", "sleeper")
CREDITS = 3  # one /props request


def fetch(sport, markets, key, max_age):
    query = urllib.parse.urlencode({"bookmakers": ",".join(APPS), "markets": markets,
                                    "maxAgeSec": max_age, "limit": 10000})
    url = f"https://parlay-api.com/v1/sports/{urllib.parse.quote(sport, safe='')}/props?{query}"
    request = urllib.request.Request(url, headers={"User-Agent": "parlayapi-pickem-example"})
    request.add_unredirected_header("X-API-Key", key)  # never sent on to another address
    with urllib.request.urlopen(request, timeout=90) as response:
        return json.load(response), dict((k.lower(), v) for k, v in response.headers.items())


def app_lines(rows, max_age):
    """{(game, player, market): {app: row}} for full-game, single-player, standard lines."""
    board = {}
    for row in rows:
        app, player, age = row.get("bookmaker"), row.get("player") or "", row.get("age_seconds")
        if app not in APPS or row.get("line") is None or "+" in player:  # "A + B" is a combo
            continue
        if row.get("period") != "FULL" or row.get("odds_type") not in (None, "standard"):
            continue  # part of a game, or a goblin, demon or other special line
        if age is None or age > max_age:
            continue
        key = (row.get("canonical_event_id") or row.get("event_id"), player, row.get("market_key"))
        best = board.setdefault(key, {}).get(app)
        if best is None or age < best["age_seconds"]:  # a moved line: keep the latest seen
            board[key][app] = row
    return board


def gaps(rows, max_age=600, min_gap=0.5):
    """[(gap, player, market, {app: row})], widest first."""
    found = []
    for (_, player, market), apps in app_lines(rows, max_age).items():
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
    parser.add_argument("--max-age", type=int, default=600, help="seconds since a line was seen")
    parser.add_argument("--top", type=int, default=25)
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

    found = gaps(rows, args.max_age, args.min_gap)
    print(f"{len(rows)} rows. Player and stat pairs that differ by {args.min_gap:g} or more: {len(found)}.")
    for _, player, market, apps in found[: args.top]:
        lines = ", ".join(f"{app} {apps[app]['line']:g} ({apps[app]['age_seconds']:.0f}s)"
                          for app in APPS if app in apps)
        print(f"  {player:24} {market:16} {lines}")
    if len(found) > args.top:
        print(f"  ... {len(found) - args.top} more (raise --top)")
    if headers.get("x-result-has-more") == "true":
        print("Note: the reply was cut off. Ask for fewer markets.")
    print(f"Credits used: {headers.get('x-requests-last', '?')}, "
          f"left: {headers.get('x-requests-remaining', '?')}.")
    print("Players are matched by exact name, so some are missed. The number in brackets is how\n"
          "long ago the line was seen: check the app before relying on it. Where an app row shows\n"
          "+100, -100 and 50 percent, that is a placeholder, not a price. Not betting advice. 21+.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
