"""Compare two saved pregame NBA feeds at the same scheduled deadlines."""

import argparse
import json
import sys
from collections import Counter
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import compare as one


SIDES = ("previous", "candidate")


def integer(n, floor, ceiling):
    if type(n) is not int or not floor <= n <= ceiling:
        raise one.PacketError("Expected a whole number within the documented limits.")
    return n


def moment(raw):
    value = one.timestamp(raw)
    if value is None:
        raise one.PacketError("Expected a timestamp with an explicit timezone.")
    return value


def sample():
    """Use the existing fictional fixture with synthetic arrival times and fees."""
    model = json.loads(
        Path(__file__).with_name("example.json").read_text(encoding="utf-8")
    )
    start = moment("2026-11-17T00:55:00Z")

    def row(side, second, denied=False):
        received = start + timedelta(seconds=second)
        capture = dict(model[side])
        if denied:
            capture.update(status=403, body=None)
        else:
            capture["body"] = json.loads(json.dumps(capture["body"]))
            book = capture["body"][0]["bookmakers"][0]
            stamp = (received - timedelta(seconds=10)).isoformat()
            book["last_update"] = stamp
            book["markets"][0]["last_update"] = stamp
        return {"received_at": received.isoformat(), "capture": capture}

    return {
        "scope": model["scope"],
        "first_decision": start.isoformat(),
        "checks": 5,
        "interval_seconds": 60,
        "max_age_seconds": 60,
        "monthly_checks": 10800,
        "previous": {
            "monthly_fee_usd_cents": 2000,
            "responses": [row("previous", i) for i in (-5, 150)],
        },
        "candidate": {
            "monthly_fee_usd_cents": 3000,
            "responses": [
                row("candidate", i, denied=(i == 110)) for i in (0, 60, 110, 180, 240)
            ],
        },
    }


def prepare(row, side, scope):
    one.object_with(row, ("received_at", "capture"))
    received = moment(row["received_at"])
    capture = row["capture"]
    info = one.inspect_capture(side, capture, scope)
    if info["http_status"] != 200:
        return received, "http_error", None
    if info["issues"]:
        return received, "failed_capture_checks", None
    event = one.select(capture["body"], "id", capture["event_id"], "event")
    book = one.select(event["bookmakers"], "key", scope["book"], "bookmaker")
    market = one.select(book["markets"], "key", "h2h", "market")
    updated = moment(market["last_update"])
    if updated > received:
        return received, "market_clock_after_receipt", None
    return received, "usable", updated


def cost_per_thousand(fee_cents, scheduled, usable, monthly):
    if not usable:
        return None
    # Convert cents to dollars and scale to 1,000 checks before rounding.
    estimate = Decimal(fee_cents * 10 * scheduled) / Decimal(monthly * usable)
    return str(estimate.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def evaluate(side, feed, scope, deadlines, age, monthly):
    one.object_with(feed, ("monthly_fee_usd_cents", "responses"))
    fee = integer(feed["monthly_fee_usd_cents"], 0, 10**10)
    rows = feed["responses"]
    if not isinstance(rows, list):
        raise one.PacketError("Expected a response array.")
    events = sorted((prepare(row, side, scope) for row in rows), key=lambda r: r[0])
    if any(a[0] == b[0] for a, b in zip(events, events[1:])):
        raise one.PacketError("Two responses from one feed have the same receipt time.")
    i = 0
    reasons = []
    for when in deadlines:
        while i < len(events) and events[i][0] <= when:
            i += 1
        if not i:
            reasons.append("no_response_yet")
            continue
        _, reason, updated = events[i - 1]
        if reason == "usable" and when - updated > age:
            reason = "market_too_old"
        reasons.append(reason)
    good = reasons.count("usable")
    cost = cost_per_thousand(fee, len(deadlines), good, monthly)
    return {
        "counts": dict(Counter(reasons)),
        "usable_checks": good,
        "monthly_fee_usd_cents": fee,
        "projected_usd_per_1000_usable_checks": cost,
        "by_deadline": reasons,
    }


def trial(data):
    one.object_with(
        data,
        (
            "scope",
            "first_decision",
            "checks",
            "interval_seconds",
            "max_age_seconds",
            "monthly_checks",
            *SIDES,
        ),
    )
    scope = one.object_with(
        data["scope"],
        ("home_team", "away_team", "commence_time", "book", "require_market_clock"),
    )
    if not all(one.nonempty(scope[k]) for k in ("home_team", "away_team", "book")):
        raise one.PacketError("Both teams and a bookmaker are required.")
    if (
        scope["home_team"] == scope["away_team"]
        or scope["require_market_clock"] is not True
    ):
        raise one.PacketError("Use distinct teams and require the market clock.")
    first = moment(data["first_decision"])
    interval = timedelta(seconds=integer(data["interval_seconds"], 1, 86400))
    age = timedelta(seconds=integer(data["max_age_seconds"], 0, 86400))
    checks = integer(data["checks"], 1, 100000)
    monthly = integer(data["monthly_checks"], 1, 10**9)
    deadlines = [first + i * interval for i in range(checks)]
    if deadlines[-1] >= moment(scope["commence_time"]):
        raise one.PacketError("Keep every deadline before scheduled start.")
    result = {"scheduled_checks": checks, "monthly_checks": monthly}
    for side in SIDES:
        result[side] = evaluate(side, data[side], scope, deadlines, age, monthly)
    pairs = zip(*(result[k]["by_deadline"] for k in SIDES))
    labels = {
        (True, True): "both",
        (True, False): "previous_only",
        (False, True): "candidate_only",
        (False, False): "neither",
    }
    counts = Counter(labels[a == "usable", b == "usable"] for a, b in pairs)
    result["paired_checks"] = {k: counts[k] for k in labels.values()}
    extra = counts["candidate_only"]
    result["candidate_as_backup"] = {
        "additional_usable_checks": extra,
        "usable_with_either": checks - counts["neither"],
        "still_missing": counts["neither"],
        "projected_usd_per_1000_additional_checks": cost_per_thousand(
            result["candidate"]["monthly_fee_usd_cents"], checks, extra, monthly
        ),
    }
    return result


def reject_number(_):
    raise one.PacketError("Use finite JSON numbers.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--demo", action="store_true", help="score the fictional trial without a file"
    )
    source.add_argument(
        "--example", action="store_true", help="print editable fictional trial JSON"
    )
    source.add_argument(
        "--input", type=Path, help="local trial JSON without secrets or headers"
    )
    args = parser.parse_args()
    try:
        if args.demo:
            result = trial(sample())
        elif args.example:
            result = sample()
        else:
            data = json.loads(
                args.input.read_text(encoding="utf-8"),
                object_pairs_hook=one.unique_keys,
                parse_constant=reject_number,
            )
            result = trial(data)
    except (OSError, ValueError, OverflowError, RecursionError):
        print(
            "Cannot score trial. Check the file, schema, limits and clock order.",
            file=sys.stderr,
        )
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
