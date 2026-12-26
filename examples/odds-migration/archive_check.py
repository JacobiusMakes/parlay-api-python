"""Check the time window on a single NBA historical moneyline response.

Default: offline replay. --request 1, 5 or 21: ONE private request that many
days ago. Budget 10 credits. Only timing and usage diagnostics are displayed.
"""
import argparse
from datetime import datetime, timedelta, timezone
from http.client import HTTPException
import json
import os
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

STAMP = "%Y-%m-%dT%H:%M:%SZ"


def utc(text):
    when = datetime.strptime(text, STAMP).replace(tzinfo=timezone.utc)
    if when.strftime(STAMP) != text:
        raise ValueError("Expected a whole-second UTC timestamp")
    return when


def fixture():
    return "2026-12-20T19:30:00Z", {
        "X-Historical-Granularity": "hourly",
        "X-Historical-Snapshot": "2026-12-20T18:00:00Z",
        "X-Historical-Snapshot-End": "2026-12-20T19:00:00Z",
        "X-Requests-Last": "10",
    }


def inspect_page(cutoff, headers, events):
    """Check the response window only. Individual quotes require separate checks."""
    fields = {}
    for key, value in headers.items():
        name = key.lower()
        if not name.startswith(("x-historical-", "x-archive-", "x-requests-", "x-markets-")):
            continue
        if name in fields or not isinstance(value, str):
            return {"status": "unknown", "credits": None}
        fields[name] = value.strip()
    last = fields.get("x-requests-last", "")
    cost = int(last) if len(last) <= 9 and last.isascii() and last.isdecimal() else None

    def result(status, **extra):
        return {"requested": cutoff, "status": status, "credits": cost, **extra}

    granularity = fields.get("x-historical-granularity")
    ignored = fields.get("x-historical-time-ignored", "false").lower()
    if ignored not in ("false", "true"):
        return result("unknown")
    if granularity == "game-day" or "x-historical-date" in fields or ignored == "true":
        return result("game_day")
    if granularity != "hourly":
        return result("unknown")
    if (fields.get("x-archive-truncated", "false").lower() != "false"
            or fields.get("x-markets-unservable") or fields.get("x-markets-served-elsewhere")):
        return result("partial")
    try:
        start = utc(fields["x-historical-snapshot"])
        end = utc(fields["x-historical-snapshot-end"])
        decision = utc(cutoff)
    except (KeyError, ValueError, TypeError):
        return result("bad_clock")
    if end - start != timedelta(hours=1):
        return result("bad_clock")
    if end > decision:
        return result("future")
    # Example model policy: even a valid older bucket can be too old to use.
    if decision - end > timedelta(hours=1):
        return result("too_old", end=end.strftime(STAMP))
    if not isinstance(events, list) or any(not isinstance(row, dict) for row in events):
        return result("bad_body")
    return result("hourly" if events else "empty", start=start.strftime(STAMP),
                  end=end.strftime(STAMP), event_count=len(events))


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(cutoff, key):
    query = urlencode({"date": cutoff, "markets": "h2h", "oddsFormat": "american"})
    req = Request("https://parlay-api.com/v1/historical/sports/basketball_nba/odds?" + query)
    req.add_unredirected_header("X-API-Key", key)
    with build_opener(NoRedirect()).open(req, timeout=30) as response:
        if response.status != 200:
            raise ValueError("Expected HTTP 200")
        return inspect_page(cutoff, response.headers, json.load(response))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--request", type=int, choices=(1, 5, 21), help="days ago, one metered call")
    args = parser.parse_args(argv)
    if args.request is None:
        print("Offline replay with fictional headers and one fictional event. No request sent.")
        when, hourly = fixture()
        for headers in (hourly, {"X-Historical-Time-Ignored": "true",
                                 "X-Historical-Granularity": "game-day"},
                        {**hourly, "X-Historical-Snapshot": "2026-12-20T17:00:00Z",
                         "X-Historical-Snapshot-End": "2026-12-20T18:00:00Z"}):
            print(json.dumps(inspect_page(when, headers, [{"id": "demo"}])))
        return 0
    key = os.environ.get("PARLAY_API_KEY", "").strip()
    if not key:
        print("Set PARLAY_API_KEY privately. No request sent.", file=sys.stderr)
        return 2
    when = (datetime.now(timezone.utc) - timedelta(days=args.request)).strftime(STAMP)
    print("One NBA moneyline request. Budget 10 credits.", flush=True)
    try:
        report = fetch(when, key)
    except HTTPError as exc:
        exc.close()
        print(f"HTTP {exc.code}. Check plan limits and usage. No retry.", file=sys.stderr)
        return 1
    except (HTTPException, OSError, ValueError):
        print("Could not verify the response. Check usage before retrying.", file=sys.stderr)
        return 1
    print(json.dumps(report))
    return 0 if report["status"] == "hourly" else 1


if __name__ == "__main__":
    sys.exit(main())
