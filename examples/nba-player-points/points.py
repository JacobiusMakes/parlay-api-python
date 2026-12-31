"""Check one NBA player-points page or compare two locally. Only 'save --spend-3' uses the API."""
import argparse
from collections import Counter
from datetime import date, datetime
import http.client
import json
import math
import os
import re
from pathlib import Path
import sys
from urllib.parse import urlencode

BOOKS = ("fanduel", "draftkings")
LIMIT = 2_000_000
IDENTITY = ("canonical_event_id", "game_date", "home_team", "away_team",
            "bookmaker", "player", "market_key", "period")


def text(value):
    return isinstance(value, str) and value.isprintable() and bool(value.strip())


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def reject_invalid(_):
    raise ValueError


def decode(raw, book=None):
    if len(raw) > LIMIT:
        raise ValueError
    page = json.loads(raw, object_pairs_hook=unique, parse_constant=reject_invalid)
    if not isinstance(page, list) or (book and len(page) > 50):
        raise ValueError
    for row in page:
        if (not isinstance(row, dict) or row.get("sport_key") != "basketball_nba"
                or row.get("market_key") != "player_points"
                or row.get("bookmaker") not in BOOKS
                or (book and row["bookmaker"] != book)
                or not all(text(row.get(k)) for k in IDENTITY)
                or "over_price" not in row or "under_price" not in row):
            raise ValueError
        day = row["game_date"]
        if date.fromisoformat(day).isoformat() != day:
            raise ValueError
    return page


def read(path):
    with path.open("rb") as f:
        return decode(f.read(LIMIT + 1))


def reported_time(value):
    # Validate offset minutes before fromisoformat can silently normalize them.
    match = re.fullmatch(
        r"([0-9]{4}-[0-9]{2}-[0-9]{2}T(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9])"
        r"(?:\.([0-9]{1,6}))?(Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", value,
    )
    if not match:
        raise ValueError
    base, fraction, zone = match.groups()
    # Python 3.9 requires three or six fractional digits and a numeric offset.
    suffix = "+00:00" if zone == "Z" else zone
    return datetime.fromisoformat(base + "." + (fraction or "").ljust(6, "0") + suffix)


def quotes(rows):
    """Discard ambiguous rungs before checking price availability."""
    counts = Counter()
    by_side = {}
    for row in rows:
        line = row.get("line")
        if (row["period"] != "FULL" or type(line) not in (int, float)
                or not 0 <= line <= 999 or line * 2 != int(line * 2)):
            continue
        rung = tuple(row[k] for k in IDENTITY) + (line,)
        counts[rung] += 1
        if (row.get("is_dfs_flat_payout") or row.get("dfs_normalized")
                or row.get("suspended") or row.get("is_suspended")
                or not text(row.get("last_update"))
                or "T" not in row["last_update"]):
            continue
        try:
            clock = reported_time(row["last_update"])
        except ValueError:
            continue
        if clock.tzinfo is None:
            continue
        for side in ("over", "under"):
            price = row[side + "_price"]
            if (type(price) not in (int, float) or not 100 <= abs(price) <= 10**8
                    or not math.isfinite(price) or price != int(price)):
                continue
            sid = row.get(side + "_sid")
            if sid is not None and not text(sid):
                continue
            by_side[rung, side] = (int(price), clock, sid)
    return {k: v for k, v in by_side.items() if counts[k[0]] == 1}


def inspect_page_prices(rows, player):
    """Use the same usable sides as compare, without opening a connection."""
    if player is not None and not text(player):
        sys.exit("Supply part of the player's name or omit --player.")
    selected = 0
    for (rung, side), (price, clock, _) in sorted(quotes(rows).items()):
        event, day, home, away, book, name, _, _, line = rung
        if player and player.strip().casefold() not in name.casefold():
            continue
        selected += 1
        print(f"{day} | {away} at {home} ({event}) | {book} | "
              f"{name} {side} {line:g} points | {price:+d} | updated {clock.isoformat()}")
    if not selected:
        print("No matching usable full-game prices on this page.")
        print("Check the player, filters and coverage before spending more credits.")
        return
    print(f"Usable sides shown: {selected}. A single page cannot show a price change.")
    print("Keep this file. Check tipoff and credits before another request.")


def compare(first, second):
    a, b = quotes(first), quotes(second)
    changes = []
    same = 0
    for rung, side in sorted(a.keys() & b.keys()):
        old, t1, id1 = a[rung, side]
        new, t2, id2 = b[rung, side]
        if id1 != id2 or t2 < t1:
            continue
        # +100 and -100 both pay one unit of profit per unit staked.
        if old == new or abs(old) == abs(new) == 100:
            same += 1
            continue
        if t2 == t1:
            continue
        event, day, home, away, book, player, _, _, line = rung
        changes.append(f"{day} | {away} at {home} ({event}) | {book} | "
                       f"{player} {side} {line:g} points | {old:+d} to {new:+d}")
    return changes, same


def balance(raw):
    if isinstance(raw, str) and re.fullmatch(r"[0-9]{1,10}", raw):
        return int(raw)
    return None


def show_budget(credits):
    print(f"Budget for {credits} credits at 3 per page (choose either option)")
    print(f"Single pages left: {credits // 3} | New two-page pairs: {credits // 6}")
    if credits < 3:
        print("Short of one follow-up. Check your usage before requesting another page.")


def save(path, book, player):
    key = os.environ.get("PARLAY_API_KEY", "")
    if not text(key) or not key.isascii() or " " in key:
        sys.exit("Set PARLAY_API_KEY privately before making a request.")
    params = dict(markets="player_points", bookmakers=book, limit=50,
                  includeSids="true", oddsFormat="american", grouped="false")
    if player is not None:
        if (not text(player) or key in player or len(player) > 80
                or any(c in player for c in "%_\\")):
            sys.exit("Use a partial player name without wildcards or omit --player.")
        params["player"] = player
    route = "/v1/sports/basketball_nba/props?" + urlencode(params)
    # Reserve a new, private output before spending any credits.
    with open(path, "xb", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
        conn = http.client.HTTPSConnection("parlay-api.com", timeout=12)
        try:
            conn.request("GET", route, headers={"X-API-Key": key, "Accept": "application/json"})
            response = conn.getresponse()
            if response.status != 200:
                sys.exit(f"HTTP {response.status}. Stop and check usage before any retry.")
            declared = response.getheader("content-length")
            raw = response.read(LIMIT + 1)
            if declared is not None and (not declared.isdecimal() or int(declared) != len(raw)):
                raise ValueError
            if response.length or response.getheader("x-result-degraded"):
                raise ValueError
            if response.getheader("x-ignored-parameters"):
                sys.exit("Filter warning. Discard the empty file and check usage before retrying.")
            rows = decode(raw, book)
            f.write(raw)
            remaining = balance(response.getheader("x-requests-remaining"))
            stale = response.getheader("x-parlay-stale-age-seconds") is not None
            cost = response.getheader("x-requests-last")
            more = response.getheader("x-result-has-more") == "true"
            partial = response.getheader("x-result-truncated") == "true"
        finally:
            conn.close()
    print(f"Saved {len(rows)} rows. Remaining credits: "
          + (str(remaining) if remaining is not None else "unknown"))
    if more or partial:
        print("Partial page. No further requests made.")
    if stale:
        print("Server flagged a stale page. Check the update times before using these prices.")
    if cost != "3" or remaining is None:
        print("Check current cost and balance on your dashboard before another request.")
    if not rows:
        print("No rows on this page. Check the filters and coverage before spending more.")
    elif not quotes(rows):
        print("No usable full-game prices. Inspect the file before spending more.")
    elif not (more or partial or stale) and cost == "3" and remaining is not None:
        show_budget(remaining)


def demo():
    row = dict(sport_key="basketball_nba", canonical_event_id="sample", game_date="2026-12-18",
               home_team="Stars", away_team="Moons", player="Ari Vale", bookmaker="fanduel",
               market_key="player_points", period="FULL", last_update="2026-12-17T15:00:00Z",
               line=22.5, over_price=-105, under_price=-115, over_sid="example-A")
    later = dict(row, last_update="2026-12-18T16:00:00Z", over_price=-120)
    return [row], [later, dict(later, line=23.5, over_sid="example-B", over_price=110)]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = p.add_subparsers(dest="cmd", required=True)
    example = commands.add_parser("demo", help="Fictional example, no key or credits", allow_abbrev=False)
    example.add_argument("--remaining", help="Estimate pages offline using a sample credit balance")
    inspect_page = commands.add_parser("inspect", help="Read one saved page offline", allow_abbrev=False)
    source = inspect_page.add_mutually_exclusive_group(required=True)
    source.add_argument("file", nargs="?", type=Path)
    source.add_argument("--example", action="store_true", help="Use the fictional first page")
    inspect_page.add_argument("--player", help="Show partial name matches from this file")
    c = commands.add_parser("compare", help="Compare two saved JSON arrays offline")
    c.add_argument("earlier", type=Path)
    c.add_argument("later", type=Path)
    s = commands.add_parser("save", help="Request one 3-credit page", allow_abbrev=False)
    s.add_argument("file", type=Path)
    s.add_argument("--book", choices=BOOKS, required=True)
    s.add_argument("--player", help="Optional partial player name")
    s.add_argument("--spend-3", action="store_true", required=True,
                   help="Allow one page costing 3 credits, even if empty")
    args = p.parse_args(argv)
    try:
        if args.cmd == "save":
            save(args.file, args.book, args.player)
            return
        if args.cmd == "inspect":
            if args.example:
                print("Fictional first page.")
                rows = demo()[0]
            else:
                rows = read(args.file)
            inspect_page_prices(rows, args.player)
            return
        if args.cmd == "demo":
            print("Fictional NBA example. The extra 23.5 line is a different selection.")
            if args.remaining is not None:
                credits = balance(args.remaining)
                if credits is None:
                    p.error("Use a whole credit balance of up to ten digits.")
                show_budget(credits)
            earlier, later = demo()
        else:
            earlier, later = read(args.earlier), read(args.later)
        changes, same = compare(earlier, later)
        for change in changes:
            print(change)
        print(f"Comparable sides: {len(changes)+same}. Different prices: {len(changes)}. "
              f"Same prices: {same}.")
        if not changes and not same:
            print("No comparable prices. Movement is unknown.")
            print("Check for a different line, a missing side or an older timestamp.")
        print("Only matching full-game sides on these pages are compared.")
    except FileExistsError:
        sys.exit("Choose a new filename. Nothing was requested or overwritten.")
    except (ValueError, OSError, OverflowError, RecursionError, http.client.HTTPException):
        if args.cmd == "save":
            sys.exit("Capture failed. Discard any partial file and check usage before retrying.")
        if args.cmd == "inspect":
            sys.exit("Check the file. Expected one ungrouped NBA player points JSON array.")
        sys.exit("Check both files. Expected two ungrouped NBA points JSON arrays.")


if __name__ == "__main__":
    main()
