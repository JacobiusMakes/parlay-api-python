"""Read a supplied final score by event ID, retaining zero and matching teams by name."""

import argparse
import json
import sys
from pathlib import Path


def goal_count(value):
    """Accept the nonnegative whole numbers used in football scores."""
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and value.isascii() and value.isdigit():
        return int(value)
    raise ValueError("A team score is missing or is not a nonnegative whole number.")


def final_score(events, event_id):
    if not isinstance(events, list):
        raise ValueError("Expected the list of events returned by scores().")
    if not isinstance(event_id, str) or not event_id.strip():
        raise ValueError("Supply the exact event ID from the response.")
    matches = [event for event in events if isinstance(event, dict) and event.get("id") == event_id]
    if len(matches) != 1:
        raise ValueError(f"Expected one event with the supplied ID, found {len(matches)}.")
    event = matches[0]
    if event.get("completed") is not True:
        raise ValueError("The event has no confirmed final status.")
    home, away = event.get("home_team"), event.get("away_team")
    if not all(isinstance(name, str) and name.strip() for name in (home, away)) or home == away:
        raise ValueError("Expected two distinct team names on the event.")
    scores = event.get("scores")
    if not isinstance(scores, list) or len(scores) != 2:
        raise ValueError("Expected one final score for each of the two teams.")
    by_team = {}
    for row in scores:
        if not isinstance(row, dict):
            raise ValueError("Expected a named score for both teams.")
        name = row.get("name")
        if name not in (home, away) or name in by_team:
            raise ValueError("The score rows do not identify the two event teams exactly once.")
        by_team[name] = goal_count(row.get("score"))
    return {
        "event_id": event_id,
        "home_team": home,
        "home_score": by_team[home],
        "away_team": away,
        "away_score": by_team[away],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="Saved scores() response in JSON format")
    parser.add_argument("event_id", help="Exact ID of one event in that response")
    args = parser.parse_args()
    try:
        with args.file.open(encoding="utf-8-sig") as source:
            result = final_score(json.load(source), args.event_id)
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
