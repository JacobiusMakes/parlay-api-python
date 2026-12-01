"""Replay a fictional two-connection trace for one moneyline, entirely offline."""
import json
from pathlib import Path


SPORT = "basketball_nba"
SELECTION = {
    "event_id": "fictional-north-south",
    "bookmaker": "example_book",
    "kind": "game",
    "market_key": "h2h",
    "period_key": None,
    "home_team": "North Owls",
    "away_team": "South Foxes",
}


class SelectedMoneyline:
    """A local observation on one connection. The connection number is client state."""

    def __init__(self):
        self.latest_connection = 0
        self.active_connection = None
        self.quote = None
        self.row_clock = 0

    def observe(self, entry):
        connection = entry["connection"]
        action = entry["action"]
        if action == "open" and connection > self.latest_connection:
            self.latest_connection = self.active_connection = connection
            self.quote = None
            self.row_clock = 0
            return "Waiting for a matching observation"
        if connection != self.active_connection or action == "open":
            return "Ignored callback from inactive connection"
        if action in ("disconnect", "cancel"):
            self.active_connection = None
            self.quote = None
            return "Connection closed"
        if action != "frame":
            raise ValueError("Unrecognized local action")
        frame = entry["frame"]
        if frame.get("type") == "heartbeat":
            return "Heartbeat"
        if frame.get("type") not in ("initial_state", "odds_update"):
            return "Ignored other frame"
        if frame.get("sport_key") != SPORT or not isinstance(frame.get("data"), list):
            return "Ignored out-of-scope or malformed frame"
        changes = []
        for row in frame["data"]:
            if not isinstance(row, dict) or row.get("sport_key", SPORT) != SPORT:
                continue
            if any(row.get(field) != value for field, value in SELECTION.items()):
                continue
            updated = row.get("last_update")
            if type(updated) is not int or updated <= 0:
                continue
            if updated < self.row_clock:
                changes.append("Ignored an older observation")
                continue
            if row.get("available") is False or row.get("action") == "remove":
                self.row_clock = updated
                self.quote = None
                changes.append("Selection unavailable")
                continue
            home, away = row.get("home_ml"), row.get("away_ml")
            if any(type(price) is not int or abs(price) < 100 for price in (home, away)):
                continue
            new_quote = (home, away, updated)
            if new_quote == self.quote:
                changes.append("Ignored duplicate")
            elif updated == self.row_clock:
                self.quote = None
                changes.append("No unambiguous price at this timestamp")
            else:
                self.row_clock = updated
                self.quote = new_quote
                changes.append("Observed price")
        return ", ".join(changes) or "No matching price observed in this frame"


def main():
    session = json.loads(Path(__file__).with_name("session.json").read_text())
    selection = SelectedMoneyline()
    for index, entry in enumerate(session, 1):
        result = selection.observe(entry)
        shown = "no observation on this connection"
        if selection.quote is not None:
            home, away, updated = selection.quote
            shown = f"home {home:+d}, away {away:+d}, row clock {updated} ms"
        print(f"{index:2d}. {result} | {shown}")


if __name__ == "__main__":
    main()
