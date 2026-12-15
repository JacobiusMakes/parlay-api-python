"""Budget NBA player points locally. --coverage makes one diagnostic request."""
import argparse
import http.client
import json
import os
import re
import sys

ROUTE = "/v1/sports/basketball_nba/props/coverage?markets=player_points&limit=50"


def inspect(key):
    if not key or not key.isascii() or not key.isprintable() or " " in key:
        raise ValueError("Set a nonblank PARLAY_API_KEY in your environment.")
    conn = http.client.HTTPSConnection("parlay-api.com", timeout=12)
    try:
        conn.request("GET", ROUTE, headers={"X-API-Key": key, "Accept": "application/json"})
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
        books[book] = count
    return books


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checks", type=int, default=2, help="Checks each day")
    parser.add_argument("--pages", type=int, default=1, help="Pages per check")
    parser.add_argument("--days", type=int, default=30, help="Active days in the month")
    parser.add_argument("--coverage", action="store_true", help="Make one zero-credit coverage call")
    options = parser.parse_args(args)
    if not (1 <= options.days <= 31 and 1 <= options.checks <= 86400 and 1 <= options.pages <= 10000):
        parser.error("Use 1-31 days, 1-86400 checks per day and 1-10000 pages per check.")
    pages = options.checks * options.days * options.pages
    print(f"Plan only: {pages:,} props page(s) at 3 credits each = {3 * pages:,} credits.")
    if 3 * pages > 1000:
        print("Above 1,000 credits. Check your allowance before scheduling.")
    if not options.coverage:
        print("Offline. No requests made.")
        return 0
    try:
        books = inspect(os.environ.get("PARLAY_API_KEY"))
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
