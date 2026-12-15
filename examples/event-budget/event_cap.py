"""Apply a ParlayAPI daily event plan to one local Python job. Python 3.9+."""

import argparse
from contextlib import closing
import csv
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import tempfile


HEADER = (
    "active_day,games,billable_markets,regions,max_passes,credits_per_pass,"
    "daily_credit_limit,estimated_balance_after_day,credits_set_aside"
)
DEMO = HEADER + "\n" + "".join(
    f"{day},8,4,2,2,64,128,{1000 - 128 * day},104\n" for day in range(1, 8)
)


class StopPass(Exception):
    """Stop this job. Do not fall back to an unguarded request."""


def _today():
    return datetime.now(timezone.utc).date().toordinal()


def _read_plan(path):
    with Path(path).open("r", encoding="utf-8-sig", newline="") as src:
        rows = csv.reader(src, strict=True)
        if next(rows, []) != HEADER.split(","):
            raise ValueError("Choose the single-event daily limits CSV.")
        plan = None
        for day, row in enumerate(rows, 1):
            if (day > 31 or len(row) != 9 or
                    any(not x.isascii() or not x.isdigit() or len(x) > 8 for x in row)):
                raise ValueError("Check the daily limits CSV.")
            n, games, markets, regions, passes, cost, daily, left, reserve = map(int, row)
            balance = left + n * daily
            current = (games, markets, regions, passes, balance, reserve)
            if (n != day or not 1 <= games <= 1000 or not 1 <= markets <= 100
                    or not 1 <= regions <= 50 or not 1 <= passes <= 10000
                    or cost != games * markets * regions or daily != cost * passes
                    or balance > 10_000_000 or left < reserve
                    or (plan is not None and current != plan)):
                raise ValueError("Inconsistent daily limits. Export a fresh plan.")
            plan = current
    if plan is None:
        raise ValueError("No active days in the plan.")
    return games, markets, regions, passes, day


def _open(path):
    # Never silently start a new allowance if the file is missing.
    uri = Path(path).resolve().as_uri() + "?mode=rw"
    return sqlite3.connect(uri, uri=True, timeout=3, isolation_level=None)


def start(plan_csv, ledger):
    """Start day one today, once. Refuse to overwrite an existing ledger."""
    games, markets, regions, passes, days = _read_plan(plan_csv)
    Path(ledger).touch(mode=0o600, exist_ok=False)
    with closing(_open(ledger)) as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE plan (start, days, games, markets, regions, cap)")
        db.execute("CREATE TABLE used (day INTEGER PRIMARY KEY, passes INTEGER)")
        db.execute("INSERT INTO plan VALUES (?, ?, ?, ?, ?, ?)",
                   (_today(), days, games, markets, regions, passes))
        db.commit()


def _state(db):
    (plan,) = db.execute("SELECT * FROM plan").fetchall()
    first, days, games, markets, regions, cap = plan
    day = _today() - first + 1
    latest, = db.execute("SELECT COALESCE(MAX(day),0) FROM used").fetchone()
    if not 1 <= day <= days or day < latest:
        raise StopPass("Outside the plan dates or the UTC clock moved backwards.")
    row = db.execute("SELECT passes FROM used WHERE day=?", (day,)).fetchone()
    remaining = cap - (row[0] if row else 0)
    if not 0 <= remaining <= cap:
        raise StopPass("Invalid ledger count.")
    return day, remaining, (games, markets, regions)


def status(ledger):
    """Return UTC plan day, unreserved passes and estimated cost per pass."""
    with closing(_open(ledger)) as db:
        db.execute("BEGIN")
        day, left, (games, markets, regions) = _state(db)
        return day, left, games * markets * regions


def _labels(items):
    if not isinstance(items, (list, tuple)) or not items:
        raise ValueError("Use a nonempty list of identifiers.")
    labels = tuple(items)
    if (any(not isinstance(x, str) or not x.strip() or "," in x or x.strip() != x
            for x in labels) or len(set(labels)) != len(labels)):
        raise ValueError("Use distinct identifiers, one per entry.")
    return labels


def run_pass(ledger, events, markets, regions, fetch_one):
    """Reserve a full pass before sending anything. Failures still use the slot."""
    if not callable(fetch_one):
        raise TypeError("Provide a single-attempt function.")
    events, markets, regions = map(_labels, (events, markets, regions))
    with closing(_open(ledger)) as db:
        db.execute("BEGIN IMMEDIATE")
        day, left, shape = _state(db)
        if (len(events), len(markets), len(regions)) != shape:
            raise StopPass("This request shape differs from the daily plan.")
        if not left:
            raise StopPass("Daily limit reached. Check your actual balance before the next UTC day.")
        db.execute("INSERT OR IGNORE INTO used VALUES (?, 0)", (day,))
        db.execute("UPDATE used SET passes=passes+1 WHERE day=?", (day,))
        first, = db.execute("SELECT start FROM plan").fetchone()
        db.commit()

    results = []
    for event in events:
        if _today() != first + day - 1:
            raise StopPass("UTC day changed during this pass. Check your usage.")
        results.append(fetch_one(event, markets, regions))
    return results


def demo():
    with tempfile.TemporaryDirectory() as folder:
        plan, ledger = Path(folder) / "demo.csv", Path(folder) / "demo.db"
        plan.write_text(DEMO, encoding="utf-8")
        start(plan, ledger)
        calls = []
        events = [f"game-{i}" for i in range(8)]
        for attempt in range(1, 4):
            try:
                run_pass(ledger, events, ["a", "b", "c", "d"], ["x", "y"],
                         lambda event, *_: calls.append(event))
                print(f"Pass {attempt} used 8 simulated calls. Passes left today = {status(ledger)[1]}.")
            except StopPass as exc:
                print(f"Pass {attempt} stopped. {exc}")
        print(f"{len(calls)} simulated calls, {len(calls) * 8} estimated credits, 0 API requests.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("demo")
    setup = commands.add_parser("start")
    setup.add_argument("csv")
    setup.add_argument("ledger")
    commands.add_parser("status").add_argument("ledger")
    args = cli.parse_args()
    if args.command == "demo":
        demo()
    else:
        try:
            if args.command == "start":
                start(args.csv, args.ledger)
            day, remaining, cost = status(args.ledger)
            print(f"UTC day {day}. Passes left = {remaining}. Estimated cost per pass = {cost}.")
        except (StopPass, OSError, csv.Error, ValueError, sqlite3.Error) as error:
            cli.exit(1, f"Stopped. {error}\n")
