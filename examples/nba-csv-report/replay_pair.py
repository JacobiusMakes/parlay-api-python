"""Convert two selected NBA moneyline prices and one recorded receipt to a local replay CSV."""

import argparse
import csv
import datetime as dt
from hashlib import sha256
import io
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

from report import ambiguous, american_price, load_rows


COLUMNS = ("event_id", "book", "market", "period", "selection", "updated_utc",
           "received_utc", "state", "decimal_price")
CLOCK = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                   r"(?:\.([0-9]+))?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])")


def utc_ms(text):
    match = CLOCK.fullmatch(text)
    if not match or text.endswith("-00:00"):
        raise ValueError("Use a recorded timestamp with a known UTC offset.")
    fraction = match.group(1) or ""
    if fraction[3:].strip("0"):
        raise ValueError("This replay needs timestamps representable in whole milliseconds.")
    if fraction:
        # Python 3.9 accepts three or six fractional digits.
        text = text[:20] + fraction[:3].ljust(3, "0") + text[20 + len(fraction):]
    instant = dt.datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(dt.timezone.utc)
    return instant.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def replay_pair(source, *, event, team, books, received_at):
    if len(books) != 2 or books[0] == books[1]:
        raise ValueError("Choose two different bookmaker keys.")
    receipt = utc_ms(received_at)
    events, groups = load_rows(source)
    if event not in events or team not in events[event]:
        raise ValueError("Choose an event ID and team present in this NBA export.")
    result = []
    for book in books:
        rows = groups.get((event, book), [])
        if ambiguous(rows, events[event]):
            raise ValueError(f"{book}: duplicate or unexpected outcomes for the selected game.")
        matched = [r for r in rows if r["outcome_name"] == team]
        if len(matched) != 1:
            raise ValueError(f"{book}: expected one selected team price, found {len(matched)}.")
        row = matched[0]
        price_text = american_price(row)
        if price_text is None or not row["market_last_update"]:
            raise ValueError(f"{book}: a valid American price and market update time are required.")
        updated = utc_ms(row["market_last_update"])
        if updated > receipt:
            raise ValueError(f"{book}: the market update falls after your recorded receipt.")
        price = Decimal(price_text)
        decimal = 1 + (price / 100 if price > 0 else 100 / abs(price))
        if not 1 < float(decimal) < float("inf"):
            raise ValueError(f"{book}: decimal price cannot be represented by the R reader.")
        # The public preview does not specify the period or settlement rule.
        result.append((event, book, "h2h", "nba_preview_unspecified", team, updated,
                       receipt, "quoted", str(decimal)))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", type=Path)
    parser.add_argument("--event", required=True)
    parser.add_argument("--team", required=True)
    parser.add_argument("--books", required=True, nargs=2, metavar=("BOOK_A", "BOOK_B"))
    clock = parser.add_mutually_exclusive_group(required=True)
    clock.add_argument("--received-at", help="When your collector had this snapshot.")
    clock.add_argument("--receipt", type=Path, help="Local capture.py receipt for the same CSV.")
    args = parser.parse_args()
    try:
        raw = args.csv_file.read_bytes()
        received = args.received_at
        if args.receipt:
            receipt = json.loads(args.receipt.read_text(encoding="utf-8"))
            if (not isinstance(receipt, dict) or receipt.get("format") != "parlay-nba-preview-receipt-v1"
                    or receipt.get("csv_sha256") != sha256(raw).hexdigest()
                    or not isinstance(receipt.get("received_utc"), str)):
                raise ValueError("Use the recorder receipt that matches these CSV bytes.")
            received = receipt["received_utc"]
        with io.StringIO(raw.decode("utf-8-sig"), newline="") as source:
            rows = replay_pair(source, event=args.event, team=args.team, books=args.books, received_at=received)
    except (ValueError, OverflowError, ArithmeticError, OSError, csv.Error) as exc:
        parser.exit(1, f"Cannot export the selected pair: {exc}\n")
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(COLUMNS)
    writer.writerows(rows)


if __name__ == "__main__":
    main()
