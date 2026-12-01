"""Check one locally saved two-provider NBA moneyline comparison."""

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path


SPORT = "basketball_nba"
QUERY = {"regions": "us", "markets": "h2h", "oddsFormat": "american"}
CLOCK = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)")


class PacketError(ValueError):
    """A structural error whose message contains no capture values."""


def timestamp(value):
    if isinstance(value, str) and CLOCK.fullmatch(value):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            pass
    return None


def object_with(value, required):
    if not isinstance(value, dict) or set(value) != set(required):
        raise PacketError("Check the packet fields against example.json.")
    return value


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def select(rows, field, value, label):
    if not isinstance(rows, list):
        raise PacketError(f"Missing or malformed {label} list.")
    if any(not isinstance(row, dict) or not nonempty(row.get(field)) for row in rows):
        raise PacketError(f"Missing or malformed identifier in {label} list.")
    matches = [row for row in rows if row[field] == value]
    if len(matches) != 1:
        raise PacketError(f"Expected one matching {label}, found {len(matches)}.")
    return matches[0]


def clock_state(record):
    if record.get("last_update") is None:
        return "missing"
    return "present" if timestamp(record["last_update"]) else "invalid"


def inspect_capture(side, capture, scope):
    object_with(capture, ("event_id", "request", "status", "body"))
    request = object_with(capture["request"], ("method", "path", "query"))
    event_id, status = capture["event_id"], capture["status"]
    if not nonempty(event_id) or type(status) is not int or not 100 <= status <= 599:
        raise PacketError("Each capture needs its event ID and an integer HTTP status.")
    result = {"http_status": status, "issues": []}
    versions = ("v4",) if side == "previous" else ("v1", "v4")
    if request["method"] != "GET":
        result["issues"].append("Request method differs from GET.")
    if request["path"] not in [f"/{v}/sports/{SPORT}/odds" for v in versions]:
        result["issues"].append("Request path differs from the supported NBA odds route.")
    if request["query"] != QUERY:
        result["issues"].append("Request filters differ from the US American-moneyline example.")
    if status != 200:
        result["issues"].append("Capture did not return HTTP 200.")
    if result["issues"]:
        return result

    try:
        event = select(capture["body"], "id", event_id, "event")
        if event.get("sport_key") != SPORT or any(
            event.get(key) != scope[key] for key in ("home_team", "away_team")
        ) or timestamp(event.get("commence_time")) != timestamp(scope["commence_time"]):
            raise PacketError("Selected event differs in sport, teams or scheduled start.")
        book = select(event.get("bookmakers"), "key", scope["book"], "bookmaker")
        market = select(book.get("markets"), "key", "h2h", "market")
        result["book_clock"] = clock_state(book)
        result["market_clock"] = clock_state(market)
        outcomes = market.get("outcomes")
        if not isinstance(outcomes, list) or len(outcomes) != 2:
            raise PacketError("Expected two moneyline outcomes.")
        prices = {}
        for team in ("home_team", "away_team"):
            outcome = select(outcomes, "name", scope[team], "outcome")
            price = outcome.get("price")
            if type(price) is float and price.is_integer():
                price = int(price)
            if type(price) is not int or abs(price) < 100:
                raise PacketError("Expected a whole American price of magnitude at least 100.")
            prices[team] = price
        result["american_prices"] = prices
        if scope["require_market_clock"] and result["market_clock"] != "present":
            raise PacketError("A valid market timestamp is required for this comparison.")
    except PacketError as exc:
        result["issues"].append(str(exc))
    return result


def compare(packet):
    object_with(packet, ("scope", "previous", "candidate"))
    scope = object_with(packet["scope"], (
        "home_team", "away_team", "commence_time", "book", "require_market_clock",
    ))
    if not all(nonempty(scope[k]) for k in ("home_team", "away_team", "book")):
        raise PacketError("Set both team names and a bookmaker key.")
    if scope["home_team"] == scope["away_team"] or not timestamp(scope["commence_time"]):
        raise PacketError("Set distinct teams and a scheduled start with a timezone.")
    if type(scope["require_market_clock"]) is not bool:
        raise PacketError("Set require_market_clock to true or false.")
    report = {side: inspect_capture(side, packet[side], scope) for side in ("previous", "candidate")}
    report["comparable"] = all(not capture["issues"] for capture in report.values())
    if report["comparable"]:
        report["event_ids_equal_in_sample"] = packet["previous"]["event_id"] == packet["candidate"]["event_id"]
    return report


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise PacketError("Duplicate JSON field.")
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path, help="local JSON packet with keys and headers removed")
    args = parser.parse_args()
    try:
        packet = json.loads(args.packet.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
        report = compare(packet)
    except PacketError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, UnicodeError, ValueError, RecursionError):
        print("Could not read a valid UTF-8 JSON packet.", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["comparable"] else 1


if __name__ == "__main__":
    sys.exit(main())
