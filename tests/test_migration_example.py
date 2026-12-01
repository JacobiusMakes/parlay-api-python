import json
import subprocess
import sys
from pathlib import Path

import pytest


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "odds-migration"


@pytest.fixture
def packet():
    return json.loads((EXAMPLE / "example.json").read_text())


def run_cli(tmp_path, packet):
    filename = tmp_path / "packet.json"
    filename.write_text(json.dumps(packet) if isinstance(packet, dict) else packet)
    return subprocess.run(
        [sys.executable, str(EXAMPLE / "compare.py"), str(filename)],
        cwd=tmp_path, text=True, capture_output=True, check=False,
    )


def test_explicit_crosswalk_and_equivalent_times(tmp_path, packet):
    event = packet["candidate"]["body"][0]
    event["commence_time"] = "2026-11-16T20:00:00-05:00"
    outcomes = event["bookmakers"][0]["markets"][0]["outcomes"]
    outcomes.reverse()
    outcomes[0]["price"] = 110.0
    result = run_cli(tmp_path, packet)
    assert result.returncode == 0
    report = json.loads(result.stdout)
    assert report["comparable"] and not report["event_ids_equal_in_sample"]
    assert report["previous"]["american_prices"] == {"home_team": -120, "away_team": 105}
    assert report["candidate"]["american_prices"] == {"home_team": -125, "away_team": 110}


@pytest.mark.parametrize(("status", "body", "message"), [
    (403, {"error": "local-private-error"}, "HTTP 200"),
    (429, None, "HTTP 200"),
    (200, [], "matching event, found 0"),
    (200, {"events": []}, "event list"),
])
def test_error_and_empty_are_distinct(tmp_path, packet, status, body, message):
    packet["candidate"].update(status=status, body=body)
    result = run_cli(tmp_path, packet)
    assert result.returncode == 1 and "local-private-error" not in result.stdout
    side = json.loads(result.stdout)["candidate"]
    assert side["http_status"] == status and message in side["issues"][0]


@pytest.mark.parametrize(("target", "key", "value", "message"), [
    ("request", "method", "POST", "method"),
    ("request", "path", "/v1/try/basketball_nba/odds", "path"),
    ("request", "query", {"regions": "us", "apiKey": "local-private-key"}, "filters"),
    ("capture", "event_id", "different-id", "matching event"),
    ("event", "away_team", "Other Team", "teams"),
    ("event", "sport_key", "baseball_mlb", "sport"),
    ("event", "commence_time", "2026-11-17T01:00:00", "scheduled start"),
    ("event", "bookmakers", [], "bookmaker"),
    ("book", "markets", [], "market"),
    ("market", "outcomes", [], "two moneyline"),
    ("outcome", "name", "Valley Comets", "outcome"),
    ("outcome", "price", True, "American price"),
    ("outcome", "price", 1.85, "American price"),
    ("market", "last_update", "2026-11-16T15:20:36+01:75", "market timestamp"),
])
def test_scope_mismatch(tmp_path, packet, target, key, value, message):
    capture = packet["candidate"]
    event = capture["body"][0]
    book = event["bookmakers"][0]
    market = book["markets"][0]
    nodes = {"request": capture["request"], "capture": capture, "event": event,
             "book": book, "market": market, "outcome": market["outcomes"][0]}
    nodes[target][key] = value
    result = run_cli(tmp_path, packet)
    assert result.returncode == 1 and "local-private-key" not in result.stdout
    report = json.loads(result.stdout)
    assert message in report["candidate"]["issues"][0]
    assert "event_ids_equal_in_sample" not in report and not report["comparable"]


@pytest.mark.parametrize("target", ["event", "book", "market"])
def test_ambiguous_selection(tmp_path, packet, target):
    events = packet["candidate"]["body"]
    books = events[0]["bookmakers"]
    markets = books[0]["markets"]
    rows = {"event": events, "book": books, "market": markets}[target]
    rows.append(rows[0])
    result = run_cli(tmp_path, packet)
    assert result.returncode == 1 and "found 2" in result.stdout


def test_optional_market_clock_stays_missing(tmp_path, packet):
    packet["scope"]["require_market_clock"] = False
    del packet["candidate"]["body"][0]["bookmakers"][0]["markets"][0]["last_update"]
    result = run_cli(tmp_path, packet)
    assert result.returncode == 0
    side = json.loads(result.stdout)["candidate"]
    assert side["book_clock"] == "present" and side["market_clock"] == "missing"


@pytest.mark.parametrize("bad_input", ['{"previous":1,"previous":2}', "{}", "[]", "garbled"])
def test_malformed_packet(tmp_path, bad_input):
    result = run_cli(tmp_path, bad_input)
    assert result.returncode == 2 and result.stderr and not result.stdout
