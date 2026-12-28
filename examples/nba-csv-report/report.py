"""Render an offline HTML report from the ParlayAPI Python starter's NBA CSV."""

import argparse
import csv
import datetime as dt
import itertools
import re
import sys
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from html import escape
from pathlib import Path

REQUIRED = {
    "event_id", "sport_key", "home_team", "away_team", "bookmaker_key",
    "market_key", "market_last_update", "outcome_name", "point", "price",
}


def load_rows(file):
    reader = csv.DictReader(file, strict=True)
    fields = reader.fieldnames or []
    if not REQUIRED.issubset(fields) or len(fields) != len(set(fields)):
        raise ValueError("Use the Python starter CSV with all required columns.")
    events = {}
    groups = defaultdict(list)
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise ValueError("A CSV row has the wrong number of fields.")
        event, book = row["event_id"], row["bookmaker_key"]
        teams = row["home_team"], row["away_team"]
        if row["sport_key"] != "basketball_nba" or row["market_key"] != "h2h" or row["point"]:
            raise ValueError("Use an NBA h2h export with no point or line.")
        if not all(value.strip() for value in (event, book, *teams)) or teams[0] == teams[1]:
            raise ValueError("An event, bookmaker or team identity is missing or ambiguous.")
        if events.setdefault(event, teams) != teams:
            raise ValueError("The same event ID has inconsistent teams.")
        groups[event, book].append(row)
    return events, groups


def american_price(row):
    raw = row["price"].strip()
    if not re.fullmatch(r"[+-]?[0-9]+(?:\.[0-9]+)?", raw):
        return None
    try:
        price = Decimal(raw)
    except InvalidOperation:
        return None
    if not price.is_finite() or price.copy_abs() < 100:
        return None
    return raw if raw[0] in "+-" else "+" + raw


def clock_label(rows):
    values = [row["market_last_update"] for row in rows]
    if not all(values):
        return "Market time missing"
    for value in values:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})", value):
            return "Market time missing an offset or unreadable"
        try:
            # Validate the calendar fields on Python 3.9, retaining all supplied fraction digits in the export.
            whole_second = re.sub(r"\.[0-9]+(?=Z|[+-])", "", value)
            dt.datetime.fromisoformat(whole_second.replace("Z", "+00:00"))
        except ValueError:
            return "Market time unreadable"
    if len(set(values)) != 1:
        return "Market time fields differ"
    return values[0]


def ambiguous(rows, teams):
    names = [row["outcome_name"] for row in rows]
    return len(set(names)) != len(names) or not set(names).issubset(teams)


def describe(rows, teams):
    by_team = defaultdict(list)
    for row in rows:
        by_team[row["outcome_name"]].append(row)
    if ambiguous(rows, teams):
        return ["—", "—"], "Ambiguous outcomes"
    prices = [american_price(by_team[team][0]) if by_team[team] else None for team in teams]
    status = "Both prices" if all(prices) else "Missing or invalid price"
    return [price or "—" for price in prices], status


STYLE = """
*{box-sizing:border-box}body{margin:0;background:#fbfaf5;color:#162d37;font:16px/1.5 system-ui,sans-serif}
main{max-width:58rem;margin:auto;padding:2.5rem 1rem}h1{font-size:clamp(2rem,6vw,3.6rem);line-height:1.05;margin:0 0 .7rem}
h2{margin-bottom:.25rem;line-height:1.2}p{max-width:68ch}section{margin-top:2rem;border-top:3px solid #286251}
table{width:100%;border-collapse:collapse;background:white}caption,p.id{text-align:left;color:#43565b}
caption{padding:0 0 .6rem}th,td{text-align:left;vertical-align:top;border-bottom:1px solid #c8d4ce;padding:.65rem;overflow-wrap:anywhere}
.id{font: .86rem ui-monospace,monospace;overflow-wrap:anywhere}thead{background:#e3eee7}th[scope=row]{font-family:ui-monospace,monospace}
.check{border-left:4px solid #286251;background:#e3eee7;padding:1rem;margin:1.5rem 0}
.check p{margin:.3rem 0}.check strong{font-size:1.2rem}
aside{margin-top:1.8rem;border-top:1px solid #c8d4ce}
.plans{display:flex;gap:1rem;flex-wrap:wrap}.plans p{flex:1 1 16rem;padding:1rem;background:white;margin:0}
a{color:#105345;text-underline-offset:.16em}.plans a{display:inline-block;margin-top:.45rem;font-weight:650}
@media(max-width:580px){main{padding:1.2rem .75rem}th,td{padding:.35rem;font-size:.85rem}.market{display:block}}
"""


# These links are fixed. No input values or local paths leave the file.
def schedule():
    signup = "https://parlay-api.com/signup?"
    tags = "utm_source=github&utm_medium=python_tutorial&utm_campaign=nba_csv_report&utm_content="
    free = escape(signup + tags + "board_four_hours")
    starter = escape(signup + "tier=starter&billing_interval=month&" + tags + "board_six_hours")
    return f"""<aside aria-labelledby="schedule"><h2 id="schedule">What would a month of NBA checks cost?</h2>
<p>Reading this file uses no credits. For an account project, one US moneyline board
covers the games returned in that request. Count one credit per check, even if the board is empty.</p>
<p>Check every five minutes on 20 nights in one month. Start at the first minute
and stop before the window ends.</p>
<div class="plans">
<p><strong>4 hours a night</strong><br>48 checks × 20 nights = 960 credits<br>
Free includes 1,000 monthly credits.<br>
<a rel="noreferrer" href="{free}">Start free</a></p>
<p><strong>6 hours a night</strong><br>72 checks × 20 nights = 1,440 credits<br>
Starter includes 20,000 monthly credits.<br>
<a rel="noreferrer" href="{starter}">Choose Starter · $5 a month</a></p>
</div>
<p>Allow for other calls, retries and additional markets or regions.
<a rel="noreferrer" href="https://parlay-api.com/cost">Estimate a different schedule</a>
or <a rel="noreferrer" href="https://parlay-api.com/dashboard/billing">review your current plan</a>.</p></aside>"""


def render(file, example=False, received_utc=None):
    events, groups = load_rows(file)
    parts = ['<!doctype html><html lang="en"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             '<title>NBA moneyline CSV report</title><style>' + STYLE + '</style></head><body><main>',
             '<h1>NBA moneyline report</h1>',
             '<p>American prices from the supplied CSV, grouped by event and bookmaker. The clock comes from the market’s update field.</p>']
    if received_utc is not None:
        parts.append(f'<p>Local collector received this response by <time>{escape(received_utc)}</time>.</p>')
    if example:
        parts.append('<p><strong>Fictional example.</strong> The teams, bookmakers and prices below are for rehearsal.</p>')
    complete = defaultdict(int)
    for (event, _), rows in groups.items():
        _, status = describe(rows, events[event])
        if status == "Both prices":
            complete[event] += 1
    comparable = sum(count >= 2 for count in complete.values())
    if events:
        noun = "game" if len(events) == 1 else "games"
        parts.append(f'<div class="check"><strong>{comparable} of {len(events)} {noun} with two or more complete books</strong>'
                     '<p>Each book key needs a price for both teams in the same event. '
                     'This count checks price pairs only. Check the clocks and settlement rules separately.</p></div>')
        if comparable and not example:
            parts.append('<p><a href="#schedule">Compare four and six hours of checks a night</a></p>')
    for event, keys in itertools.groupby(sorted(groups), key=lambda key: key[0]):
        home, away = events[event]
        keys = list(keys)
        count = complete[event]
        parts += [f'<section><h2>{escape(away)} at {escape(home)}</h2><p class="id">Event {escape(event)}</p>',
                  f'<table><caption>One bookmaker per row · Both team prices at {count} of {len(keys)} book keys</caption><thead><tr><th scope="col">Book</th>',
                  f'<th scope="col">{escape(away)}</th><th scope="col">{escape(home)}</th>',
                  '<th scope="col">Price check and market time</th></tr></thead><tbody>']
        for key in keys:
            rows = groups[key]
            prices, status = describe(rows, (away, home))
            parts.append(f'<tr><th scope="row">{escape(key[1])}</th><td>{escape(prices[0])}</td>'
                         f'<td>{escape(prices[1])}</td><td>{status}<br>{escape(clock_label(rows))}</td></tr>')
        parts.append('</tbody></table></section>')
    if not groups:
        parts.append('<p><strong>No rows in this CSV.</strong> Check the starter’s exit status and diagnostics before interpreting the export.</p>')
    parts.append('<p>This report covers the supplied rows. An omitted selection, book or event leaves its status unknown. The market clock alone cannot establish delivery time.</p>')
    if comparable and not example:
        parts.append(schedule())
    parts.append('</main></body></html>')
    return "\n".join(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source_group = parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument("csv_file", type=Path, nargs="?")
    source_group.add_argument("--example", action="store_true", help="Render the bundled fictional fixture.")
    args = parser.parse_args()
    try:
        input_path = Path(__file__).with_name("fictional.csv") if args.example else args.csv_file
        with input_path.open(encoding="utf-8-sig", newline="") as source:
            page = render(source, example=args.example)
    except (OSError, UnicodeError, csv.Error, ValueError) as exc:
        parser.exit(1, f"Could not generate the report: {exc}\n")
    sys.stdout.write(page + "\n")


if __name__ == "__main__":
    main()
