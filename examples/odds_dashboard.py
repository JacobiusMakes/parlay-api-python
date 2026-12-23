#!/usr/bin/env python3
"""NBA moneylines by sportsbook, as a web page on your own computer.

Standard library only. The key stays in this process and goes to the API in a header. While the
page is open it asks at most once a minute, 1 credit each time, so up to 60 credits an hour.
    export PARLAY_API_KEY=your_key   # free at https://parlay-api.com/signup
    python3 odds_dashboard.py        # then open http://127.0.0.1:8000

For your own use. Public display of odds needs a separate agreement: https://parlay-api.com/terms
Not betting advice. 21+.
"""
import html
import json
import os
import sys
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

URL = "https://parlay-api.com/v1/sports/basketball_nba/odds?regions=us&markets=h2h&oddsFormat=american"
cache = {"at": 0.0, "events": None, "note": ""}


def fetch(key):
    request = urllib.request.Request(URL, headers={"User-Agent": "parlayapi-dashboard-example"})
    request.add_unredirected_header("X-API-Key", key)  # never sent on to another address
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response), response.headers


def refresh(key):
    if time.time() - cache["at"] < 60:
        return
    cache["at"] = time.time()  # set first, so a failed request also waits a minute
    try:
        events, headers = fetch(key)
    except urllib.error.HTTPError as error:
        cache["note"] = f"The API answered {error.code}: {error.read(300).decode('utf-8', 'replace')}"
    except (OSError, ValueError) as error:
        cache["note"] = f"The request failed: {error}"
    else:
        cache["events"] = events
        cache["note"] = (f"Fetched {time.strftime('%H:%M:%S')}. Credits used: "
                         f"{headers.get('x-requests-last', '?')}, left: "
                         f"{headers.get('x-requests-remaining', '?')}.")


def render(events, note):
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
    return ("<!doctype html><meta charset=utf-8><meta http-equiv=refresh content=60>"
            f"<title>NBA odds</title><p>{html.escape(note)}</p>"
            "<table><tr><th>Game<th>Starts (UTC)<th>Book<th>Moneyline<th>Read at (UTC)</tr>"
            + "".join(rows) + "</table>").encode()


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/":
            return self.send_error(404)
        refresh(self.server.key)
        page = render(cache["events"], cache["note"])
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)


def main():
    key = (os.environ.get("PARLAY_API_KEY") or os.environ.get("PARLAYAPI_KEY") or "").strip()
    if not key:
        print("Set PARLAY_API_KEY first. Free key: https://parlay-api.com/signup", file=sys.stderr)
        return 2
    server = HTTPServer(("127.0.0.1", 8000), Page)
    server.key = key
    print("Open http://127.0.0.1:8000 (Ctrl+C stops)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
