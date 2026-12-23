"""Load one saved closing-lines CSV into a new SQLite database."""
import argparse
import csv
import os
from pathlib import Path
import re
import sqlite3
import sys
from contextlib import closing
from tempfile import TemporaryDirectory
from typing import Optional

REQUIRED = {
    "game_date", "sport_key", "home_team", "away_team", "source",
    "player_name", "market_key", "line", "over_price", "under_price", "snapshot_time",
}


def load_export(
    source: Path, destination: Path, *,
    expected_rows: Optional[int] = None, limit: Optional[int] = None,
) -> int:
    if expected_rows is not None and expected_rows < 0:
        raise ValueError("Expected rows cannot be negative.")
    if limit is not None and not 1 <= limit <= 500_000:
        raise ValueError("The CSV request limit must be between 1 and 500,000.")
    if destination.exists():
        raise FileExistsError(destination)
    with source.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, strict=True)
        columns = next(rows, [])
        if not REQUIRED.issubset(columns):
            raise ValueError("Missing export columns: " + ", ".join(sorted(REQUIRED - set(columns))))
        if any(not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", name) for name in columns):
            raise ValueError("Expected a plain field name for each CSV column.")
        if len({name.casefold() for name in columns}) != len(columns):
            raise ValueError("The CSV contains duplicate column names.")

        definitions = ", ".join(f'"{name}" TEXT NOT NULL' for name in columns)
        placeholders = ", ".join("?" for _ in columns)
        with TemporaryDirectory(dir=destination.parent) as tmp:
            new_db = Path(tmp) / "snapshot.sqlite"
            new_db.touch(mode=0o600, exist_ok=False)
            with closing(sqlite3.connect(new_db)) as db, db:
                db.execute(f"CREATE TABLE closing_lines ({definitions})")
                insert = f"INSERT INTO closing_lines VALUES ({placeholders})"
                count = 0
                for row in rows:
                    if len(row) != len(columns):
                        raise ValueError(f"Wrong number of fields at CSV line {rows.line_num}.")
                    db.execute(insert, row)
                    count += 1
                    if limit is not None and count > limit:
                        raise ValueError("More records than the supplied request limit.")
                if expected_rows is not None and count != expected_rows:
                    raise ValueError(
                        f"Expected {expected_rows} rows, found {count}. "
                        "Check the file and response headers before importing."
                    )
            # Publish the completed file only if the destination is still free.
            os.link(new_db, destination)
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, help="Existing local closing-lines export")
    parser.add_argument("database", type=Path, help="New SQLite file on a filesystem supporting hard links")
    parser.add_argument("--expected-rows", type=int, help="X-Row-Count from this CSV response")
    parser.add_argument("--limit", type=int, help="Row limit used for this request")
    parser.add_argument("--export-credits", type=int, help="X-Export-Credits from the response")
    parser.add_argument("--monthly-exports", type=int, help="Number of similar exports per month")
    args = parser.parse_args()
    if args.export_credits is not None or args.monthly_exports is not None:
        if (args.export_credits is None or args.export_credits < 1
                or args.monthly_exports is None or args.monthly_exports < 1):
            parser.error("Supply both --export-credits and --monthly-exports as positive integers.")
    try:
        count = load_export(
            args.csv, args.database, expected_rows=args.expected_rows, limit=args.limit,
        )
    except FileExistsError:
        print("Choose a new database path. That destination already exists.", file=sys.stderr)
        return 1
    except (OSError, UnicodeError, ValueError, csv.Error, sqlite3.Error) as error:
        print(f"Import failed: {error}", file=sys.stderr)
        return 1
    print(f"Imported {count} rows into {args.database}")
    if count == args.limit:
        print("Request limit reached. More rows may exist for this date and filter.")
    if args.export_credits is not None:
        print(f"If all {args.monthly_exports:,} exports cost {args.export_credits:,} each, "
              f"budget {args.monthly_exports * args.export_credits:,} credits this month.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
