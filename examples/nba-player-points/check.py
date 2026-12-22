"""Budget NBA player points locally. --coverage makes one diagnostic request."""
import argparse
import http.client
import json
import os
import re
import sys
from urllib.parse import urlencode

ROUTE = "/v1/sports/basketball_nba/props/coverage?markets=player_points&limit=50"


# Full monthly allowances from /pricing, checked 2026-12-22. No account lookup.
TIERS = (("Free", 1_000), ("Starter", 20_000), ("Pro", 100_000),
         ("Business", 1_000_000), ("Enterprise", 5_000_000), ("Scale", 50_000_000))


def show_plan(credits, days, pages, checked):
    previous = None
    for name, allowance in TIERS:
        if credits <= allowance:
            break
        previous = (name, allowance)
    else:
        print("Above the listed monthly allowances. Review volume at https://parlay-api.com/pricing")
        return
    print(f"Smallest full monthly allowance: {name} ({allowance:,} credits). "
          f"{allowance - credits:,} left before other usage or retries.")
    if previous:
        lower, cap = previous
        max_daily = cap // (days * pages * 3)
        print(f"{lower} fits up to {max_daily:,} complete checks per day at this page count for {days} days.")
    print("Check a real quote before choosing. Review plan terms at https://parlay-api.com/pricing")
    if checked:
        print("Already have a key? Check your usage at https://parlay-api.com/dashboard")
    if checked and not previous:
        return
    tier = name.lower()
    params = {"tier": tier, "billing_interval": "month"} if previous else {}
    params.update(utm_source="python_sdk", utm_medium="example",
                  utm_campaign="nba_points_budget",
                  utm_content=("coverage_" if checked else "offline_") + tier)
    label = f"Review {name} monthly signup" if previous else "Get a free key"
    print(label + ": https://parlay-api.com/signup?" + urlencode(params))


def inspect(key, requested=None, player=None):
    if not key or not key.isascii() or not key.isprintable() or " " in key:
        raise ValueError("Set a nonblank PARLAY_API_KEY in your environment.")
    filters = {}
    if requested:
        filters["bookmakers"] = requested
    if player is not None:
        if (not player.strip() or not player.isprintable() or len(player) > 80
                or key in player or any(c in player for c in "%_\\")):
            raise ValueError("Use a partial player name without wildcards or omit --player.")
        filters["player"] = player
    route = ROUTE + ("&" + urlencode(filters) if filters else "")
    conn = http.client.HTTPSConnection("parlay-api.com", timeout=12)
    try:
        conn.request("GET", route, headers={"X-API-Key": key, "Accept": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"HTTP {response.status}. Coverage unknown. Stopped without a retry.")
        raw = response.read(1_000_001)
    finally:
        conn.close()
    if len(raw) > 1_000_000 or (response.length is not None and response.length > 0):
        raise ValueError("Incomplete or oversized response. Coverage unknown.")
    try:
        body = json.loads(raw)
    except (ValueError, RecursionError):
        raise ValueError("Expected a JSON coverage report.") from None
    if (not isinstance(body, dict) or body.get("sport_key") != "basketball_nba"
            or not isinstance(body.get("sources"), list)):
        raise ValueError("Unexpected coverage report.")
    books = {}
    for row in body["sources"]:
        if not isinstance(row, dict):
            raise ValueError("Unexpected source row.")
        book, count = row.get("bookmaker"), row.get("api_visible_rows")
        if (not isinstance(book, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,150}", book)
                or book in books or type(count) is not int or count < 0):
            raise ValueError("Invalid or duplicate source row.")
        if requested and book != requested:
            raise ValueError("The response did not match the requested book.")
        books[book] = count
    if sum(books.values()) > 50:
        raise ValueError("Visible rows exceed the requested limit.")
    return books


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--checks", type=int, default=2, help="Checks each day")
    parser.add_argument("--pages", type=int, default=1, help="Pages per check")
    parser.add_argument("--days", type=int, default=30, help="Active days in the month")
    parser.add_argument("--coverage", action="store_true", help="Make one zero-credit coverage call")
    parser.add_argument("--book", choices=("fanduel", "draftkings"), help="Limit coverage to one book")
    parser.add_argument("--player", help="Limit coverage to a partial player name")
    options = parser.parse_args(args)
    if not options.coverage and (options.book or options.player is not None):
        parser.error("Use --coverage for book or player filters.")
    if not (1 <= options.days <= 31 and 1 <= options.checks <= 86400 and 1 <= options.pages <= 10000):
        parser.error("Use 1-31 days, 1-86400 checks per day and 1-10000 pages per check.")
    pages = options.checks * options.days * options.pages
    print(f"Plan only: {pages:,} props page(s) at 3 credits each = {3 * pages:,} credits.")
    if not options.coverage:
        show_plan(3 * pages, options.days, options.pages, False)
        print("Offline. No requests made.")
        return 0
    try:
        books = inspect(os.environ.get("PARLAY_API_KEY"), options.book, options.player)
    except (http.client.HTTPException, OSError, UnicodeError):
        print("Could not read the response. Coverage unknown. No retry.", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print("NBA player points | recent row counts | limit 50")
    if not books:
        print("No sources in this response. Check the filters and event timing.")
    for book, count in sorted(books.items()):
        print(f"{book}: {count}")
    print("Counts can be cached or limited. Verify a specific player and price separately.")
    if any(books.values()):
        show_plan(3 * pages, options.days, options.pages, True)
    else:
        print("No visible rows reported. Check the filters before spending credits.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
