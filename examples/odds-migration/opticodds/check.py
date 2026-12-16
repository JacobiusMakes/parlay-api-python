"""Compare two saved, scoped NBA moneylines offline. Requires Python 3.9+."""

import json
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def clock(s):
    if not isinstance(s, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
        r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", s
    ):
        raise ValueError("Use a timestamp with a time zone.")
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


def rows(items):
    require(isinstance(items, list) and all(isinstance(x, dict) for x in items),
            "Check the list of records.")
    return items


def one(items, field, target):
    matches = [x for x in rows(items) if x[field] == target]
    require(len(matches) == 1, "Missing or duplicate match.")
    return matches[0]


def price(row):
    p = row["price"]
    require(type(p) in (int, float) and math.isfinite(p) and abs(p) >= 100,
            "Expected an American price.")
    return p


def compare(packet):
    mapping = packet["mapping"]
    fields = {"optic_fixture", "parlay_event", "optic_book", "parlay_book"}
    require(set(mapping) == fields and all(isinstance(s, str) and s.strip()
                                            for s in mapping.values()), "Check IDs.")
    a = one(packet["opticodds"]["data"], "id", mapping["optic_fixture"])
    b = one(packet["parlayapi"], "id", mapping["parlay_event"])
    require(a["league"]["id"] == "nba" and b["sport_key"] == "basketball_nba",
            "Expected NBA.")
    start = clock(a["start_date"])
    require(start == clock(b["commence_time"]), "Check the scheduled start.")
    teams = (b["home_team"], b["away_team"])
    require(all(isinstance(t, str) and t.strip() for t in teams)
            and teams[0] != teams[1]
            and teams == (a["home_team_display"], a["away_team_display"]),
            "Check the home and away teams.")
    lines = [line for line in rows(a["odds"])
             if line["sportsbook"] == mapping["optic_book"]
             and line["market_id"] == "moneyline" and line["is_main"] is True]
    book = one(b["bookmakers"], "key", mapping["parlay_book"])
    market = one(book["markets"], "key", "h2h")
    updated = clock(market["last_update"])
    sides = rows(market["outcomes"])
    require(len(lines) == len(sides) == 2, "Expected two outcomes per feed.")
    report = []
    for role, team in zip(("home", "away"), teams):
        line = one(lines, "selection", team)
        require(line.get("points") is None and line.get("selection_line") is None
                and line.get("player_id") is None, "Check the market.")
        side = one(sides, "name", team)
        require(side.get("point") is None, "Check the outcome.")
        seconds = line["timestamp"]
        require(type(seconds) in (int, float) and math.isfinite(seconds) and seconds > 0,
                "Expected Unix seconds.")
        quoted = datetime.fromtimestamp(seconds, timezone.utc)
        require(quoted < start and updated < start, "Use pregame examples.")
        report.append({"team": role, "optic_price": price(line),
                       "optic_selection_utc": quoted.isoformat(),
                       "parlay_price": price(side), "parlay_market_utc": updated.isoformat()})
    return report


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate JSON key.")
    return obj


if __name__ == "__main__":
    if len(sys.argv) > 2:
        sys.exit("Usage: python3 check.py [local-packet.json]")
    source = Path(sys.argv[1]) if len(sys.argv) == 2 else Path(__file__).with_name("demo.json")
    try:
        result = compare(json.loads(source.read_text(encoding="utf-8"), object_pairs_hook=unique))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, OverflowError):
        print("Cannot match both sides. Check the saved file, IDs, teams, market, prices and times.",
              file=sys.stderr)
        sys.exit(2)
    print(json.dumps(result, indent=2))
