"""Compare two-team h2h prices from different bookmakers.

With parlay-api installed, run `python arb_finder.py --example` for a
fictional basketball comparison. The example makes no requests. For an
account request, set PARLAY_API_KEY and supply a sport such as basketball_nba.
The two-outcome calculation does not cover a regulation soccer draw.
"""
from __future__ import annotations

import argparse
from collections import Counter
import math
import os
from pathlib import Path
import sys

# A standalone download uses the installed SDK. Also support an uninstalled checkout.
if (Path(__file__).resolve().parents[1] / "parlay_api" / "__init__.py").is_file():
    sys.path.append(str(Path(__file__).resolve().parents[1]))
from parlay_api import ParlayAPI, ParlayAPIError


def named(value):
    return isinstance(value, str) and bool(value.strip())


def american_price(value):
    return type(value) in (int, float) and math.isfinite(value) and abs(value) >= 100


def complete_quotes(event, teams):
    """Keep each identified book's single, two-sided market together."""
    books = event.get("bookmakers")
    if not isinstance(books, list):
        return []
    counts = Counter(b["key"].strip().casefold() for b in books
                     if isinstance(b, dict) and named(b.get("key")))
    complete = []
    for book in books:
        if not isinstance(book, dict) or not isinstance(book.get("markets"), list):
            continue
        markets = [m for m in book["markets"] if isinstance(m, dict) and m.get("key") == "h2h"]
        for market in markets:
            outcomes = market.get("outcomes")
            if isinstance(outcomes, list) and any(
                isinstance(row, dict) and named(row.get("name")) and row["name"] not in teams
                for row in outcomes
            ):
                return []  # Another selection makes this a different outcome set.
        key = book.get("key")
        if not named(key) or counts[key.strip().casefold()] != 1 or len(markets) != 1:
            continue
        outcomes = markets[0].get("outcomes")
        if not isinstance(outcomes, list) or len(outcomes) != 2:
            continue
        prices = {row["name"]: row["price"] for row in outcomes
                  if isinstance(row, dict) and named(row.get("name")) and american_price(row.get("price"))}
        if set(prices) == set(teams):
            complete.append((key, prices))
    return complete


def compare_events(events, sport, min_edge_pct):
    if not isinstance(events, list):
        raise ValueError("Expected a list of events")
    matches = []
    if sport.casefold().startswith("soccer"):
        return matches
    for event in events:
        if not isinstance(event, dict) or event.get("sport_key") != sport or not named(event.get("id")):
            continue
        home, away = event.get("home_team"), event.get("away_team")
        if not all(named(team) for team in (home, away)):
            continue
        names = {team.strip().casefold() for team in (home, away)}
        if len(names) != 2 or names.intersection({"draw", "tie"}):
            continue
        books = complete_quotes(event, (home, away))
        for home_book, home_prices in books:
            for away_book, away_prices in books:
                if home_book == away_book:
                    continue
                home_price, away_price = home_prices[home], away_prices[away]
                total = ParlayAPI.american_to_implied(home_price) + ParlayAPI.american_to_implied(away_price)
                gap = (1.0 - total) * 100
                if gap > 1e-10 and gap >= min_edge_pct:
                    matches.append(dict(event_id=event["id"], matchup=f"{away} @ {home}",
                                        team_a=home, team_b=away, book_a=home_book, book_b=away_book,
                                        price_a=home_price, price_b=away_price, edge_pct=gap,
                                        implied_total=total * 100))
    return sorted(matches, key=lambda row: -row["edge_pct"])


def find_h2h_arbs(api: ParlayAPI, sport: str, min_edge_pct: float) -> list[dict]:
    if sport.casefold().startswith("soccer"):
        return []
    return compare_events(api.odds(sport, markets="h2h", odds_format="american"), sport, min_edge_pct)


def stake_split(price_a: float, price_b: float, bankroll: float) -> tuple[float, float, float]:
    """Equal-payout arithmetic for two mutually exclusive, exhaustive outcomes."""
    dec_a = ParlayAPI.american_to_decimal(price_a)
    dec_b = ParlayAPI.american_to_decimal(price_b)
    stake_a = bankroll / (1.0 + dec_a / dec_b)
    return stake_a, bankroll - stake_a, stake_a * dec_a - bankroll


def fictional_event():
    teams = ("Comets", "Owls")
    books = []
    for book, prices in (("North", (110, -130)), ("South", (-130, 110))):
        outcomes = [{"name": team, "price": price} for team, price in zip(teams, prices)]
        books.append({"key": book, "markets": [{"key": "h2h", "outcomes": outcomes}]})
    return {"id": "fictional-comets-owls", "sport_key": "basketball_nba",
            "home_team": teams[0], "away_team": teams[1], "bookmakers": books}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sport", nargs="?")
    parser.add_argument("--example", action="store_true", help="Run the fictional basketball example offline")
    parser.add_argument("--min-edge", type=float, default=0.5, help="Minimum implied-total gap in percentage points")
    parser.add_argument("--bankroll", type=float, default=1000.0, help="Illustrative total for payout arithmetic")
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument("--api-key", default=os.environ.get("PARLAY_API_KEY"))
    args = parser.parse_args()
    if args.example == bool(args.sport):
        parser.error("Choose --example or supply one sport")
    if not math.isfinite(args.min_edge) or args.min_edge < 0 or args.top < 1:
        parser.error("Use a nonnegative finite threshold and a positive --top")
    if not math.isfinite(args.bankroll) or args.bankroll <= 0:
        parser.error("Use a positive finite illustrative amount")
    if args.example:
        event = fictional_event()
        rows = compare_events([event], event["sport_key"], args.min_edge)
        print("Fictional basketball prices")
    else:
        if args.sport.casefold().startswith("soccer"):
            parser.error("This two-outcome example excludes soccer. A regulation result can include a draw.")
        if not args.api_key:
            parser.error("Set PARLAY_API_KEY for an account request or use --example")
        try:
            rows = find_h2h_arbs(ParlayAPI(api_key=args.api_key), args.sport, args.min_edge)
        except (ParlayAPIError, ValueError) as error:
            print(f"Request failed: {error}", file=sys.stderr)
            return 1
    if not rows:
        print("No eligible two-book pair met the threshold in these records.")
        return 0
    for row in rows[:args.top]:
        first, second, difference = stake_split(row["price_a"], row["price_b"], args.bankroll)
        print(f"{row['matchup']} ({row['event_id']})")
        print(f"  {row['team_a']} {row['price_a']:+g} at {row['book_a']}, modeled amount {first:.2f}")
        print(f"  {row['team_b']} {row['price_b']:+g} at {row['book_b']}, modeled amount {second:.2f}")
        print(f"  Implied total {row['implied_total']:.2f}% | Gap below 100% {row['edge_pct']:.2f} percentage points")
        print(f"  Modeled net {difference:+.2f} on {args.bankroll:.2f}, before fees")
    print("Assumes both quotes are accepted on identical settlement terms and exactly one side wins.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
