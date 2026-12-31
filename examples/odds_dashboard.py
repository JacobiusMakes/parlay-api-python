#!/usr/bin/env python3
"""NBA moneylines by sportsbook, as a web page on your own computer.

Standard library only. The key stays in this process and goes to the API in a header. While the
page is open the default is one check a minute. Budget one credit per check.
    python3 odds_dashboard.py --minutes 15 --estimate 6 30  # offline, 6 hours on 30 days
    # Set PARLAY_API_KEY privately before starting the server.
    python3 odds_dashboard.py        # then open http://127.0.0.1:8000

For your own use. Public display of odds needs a separate agreement: https://parlay-api.com/terms
Not betting advice. 21+.
"""
import argparse
import html
import http.client
import json
import os
import sys
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

URL = "https://parlay-api.com/v1/sports/basketball_nba/odds?regions=us&markets=h2h&oddsFormat=american"
cache = {"at": None, "events": None, "note": "", "empty_balance": False, "status": None}


def fetch(key):
    request = urllib.request.Request(URL, headers={"User-Agent": "parlayapi-dashboard-example"})
    request.add_unredirected_header("X-API-Key", key)  # never sent on to another address
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response), response.headers


def access_note(error):
    """Read only enough to classify a 403. Never display the response or its links."""
    fallback = "Check request access and your account balance before retrying."
    try:
        body = json.loads(error.read(16384))
    except (ValueError, OSError, RecursionError, http.client.HTTPException):
        return fallback
    if not isinstance(body, dict):
        return fallback
    detail = body.get("detail")
    reasons = [body] + ([detail] if isinstance(detail, dict) else [])
    if any(item.get("payment_failed") is True or item.get("reason") == "payment_overdue"
           or item.get("error") in ("BILLING_PAST_DUE_SOFT_CAP", "BILLING_PAST_DUE_SUSPENDED")
           for item in reasons):
        return "Review billing for your existing account before retrying."
    if reasons[-1].get("error") in ("INSUFFICIENT_CREDITS", "CREDIT_LIMIT_REACHED", "OUT_OF_USAGE_CREDITS"):
        return "Check your allowance. Wait until you have enough credits or review your plan."
    return fallback


def refresh(key, seconds=60):
    # This local server reads a single credential at startup. Other tabs
    # must not resubmit it after rejection, even when the interval expires.
    if cache["status"] == 401:
        return
    now = time.monotonic()
    if cache["at"] is not None and now - cache["at"] < seconds:
        return
    # Share the wait across tabs, even on a failed call. Clear the previous prices before fetching.
    cache.update(at=now, events=None, empty_balance=False, status=None)
    try:
        events, headers = fetch(key)
        if not isinstance(events, list):
            raise ValueError("Expected a list of games")
    except urllib.error.HTTPError as error:
        cache["status"] = error.code
        with error:
            message = {
                401: ("The server reads its key at startup. Stop it with Ctrl+C, set PARLAY_API_KEY "
                      "privately to your valid key and restart with the same --minutes setting. "
                      "Then reopen this page. Reloading alone cannot change the key."),
                402: "Review billing for your existing account before retrying.",
                429: "Wait for the rate limit to reset and the check interval to pass before retrying.",
            }.get(error.code, "Check service status before retrying.")
            if error.code == 403:
                message = access_note(error)
        cache["note"] = f"The API answered HTTP {error.code}. " + message
    except (OSError, ValueError, http.client.HTTPException):
        cache["note"] = "Could not read the board. Check usage before trying again."
    else:
        left = headers.get("x-requests-remaining", "?")
        cache["empty_balance"] = left == "0"
        cache["events"] = events
        cache["note"] = (f"Fetched {time.strftime('%H:%M:%S')}. Credits used: "
                         f"{headers.get('x-requests-last', '?')}, left: {left}.")


def render(events, note, seconds=60, empty_balance=False, status=None):
    rows = []
    for game in events or []:
        for book in game.get("bookmakers", []):
            for market in book.get("markets", []):
                prices = ", ".join(f"{o['name']} {o['price']}" for o in market.get("outcomes", []))
                cells = (f"{game.get('away_team')} at {game.get('home_team')}",
                         game.get("commence_time"), book.get("title"), prices,
                         book.get("last_update"))  # when read, not when changed
                rows.append("<tr>" + "".join(f"<td>{html.escape(str(c or ''))}</td>" for c in cells)
                            + "</tr>")
    if events == []:
        note = "No NBA games listed right now. " + note
    paused = events is None or empty_balance
    reload_tag = "" if paused else f"<meta http-equiv=refresh content={seconds}>"
    if paused:
        note += " Automatic checks paused."
    if empty_balance:
        note += " Check your balance before requesting another board."
    links = '<a href="https://parlay-api.com/dashboard" target="_blank" rel="noopener">Account and keys</a>'
    if status != 401:
        links += ' · <a href="https://parlay-api.com/dashboard/billing" target="_blank" rel="noopener">Manage billing</a>'
    if events is not None:
        links += ' · <a href="https://parlay-api.com/pricing" target="_blank" rel="noopener">Compare plans</a>'
    return (f"<!doctype html><meta charset=utf-8>{reload_tag}"
            '<meta name="referrer" content="no-referrer">'
            f"<title>NBA odds</title><p>{html.escape(note)}</p>"
            f"<p>Check interval: {seconds // 60} min. Budget up to {3600 // seconds} credits per hour. "
            f"{links}</p>"
            "<table><tr><th>Game<th>Starts (UTC)<th>Book<th>Moneyline<th>Read at (UTC)</tr>"
            + "".join(rows) + "</table>").encode()


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/":
            return self.send_error(404)
        refresh(self.server.key, self.server.seconds)
        page = render(cache["events"], cache["note"], self.server.seconds,
                      cache["empty_balance"], cache["status"])
        self.send_response(200)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)


def main():
    parser = argparse.ArgumentParser(description="View NBA moneylines locally or budget the requests offline.")
    parser.add_argument("--minutes", type=int, choices=(1, 5, 15, 30, 60), default=1,
                        help="minutes between checks while open (default 1)")
    parser.add_argument("--estimate", type=int, nargs=2, metavar=("HOURS", "DAYS"),
                        help="estimate usage for one session per day, then exit without making a request")
    args = parser.parse_args()
    if args.estimate:
        hours, days = args.estimate
        if not (1 <= hours <= 24 and 1 <= days <= 31):
            parser.error("Use 1 to 24 hours and 1 to 31 days.")
        calls = hours * (60 // args.minutes) * days
        print(f"{calls:,} checks at one credit each. Budget {calls:,} credits for NBA moneylines.")
        print("One running dashboard, closed at the end of each session. Add other usage separately.")
        print("Compare monthly allowances at https://parlay-api.com/pricing")
        return 0
    key = (os.environ.get("PARLAY_API_KEY") or os.environ.get("PARLAYAPI_KEY") or "").strip()
    if not key:
        print("Set PARLAY_API_KEY privately before starting. Existing account: "
              "https://parlay-api.com/dashboard. New account: https://parlay-api.com/signup",
              file=sys.stderr)
        return 2
    server = HTTPServer(("127.0.0.1", 8000), Page)
    server.key = key
    server.seconds = args.minutes * 60
    print("Open http://127.0.0.1:8000 (Ctrl+C stops)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
