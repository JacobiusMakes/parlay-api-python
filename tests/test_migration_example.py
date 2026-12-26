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


def run_trial(tmp_path, payload=None):
    args = [sys.executable, "-B", str(EXAMPLE / "trial.py")]
    if payload is None:
        args.append("--example")
    else:
        f = tmp_path / "local-trial.json"
        f.write_text(payload if isinstance(payload, str) else json.dumps(payload), encoding="utf-8")
        args += ["--input", str(f)]
    return subprocess.run(args, cwd=tmp_path, text=True, capture_output=True, check=False)


@pytest.fixture
def trial_data(tmp_path):
    made = run_trial(tmp_path)
    assert made.returncode == 0 and not made.stderr
    return json.loads(made.stdout)


def score(tmp_path, trial_data):
    result = run_trial(tmp_path, trial_data)
    assert result.returncode == 0 and not result.stderr
    return json.loads(result.stdout)


def test_trial_includes_misses_and_cost(tmp_path, trial_data):
    r = score(tmp_path, trial_data)
    assert r["scheduled_checks"] == 5 and r["monthly_checks"] == 10800
    assert r["previous"]["counts"] == {"usable": 2, "market_too_old": 3}
    assert r["candidate"]["counts"] == {"usable": 4, "http_error": 1}
    assert r["previous"]["projected_usd_per_1000_usable_checks"] == "4.63"
    assert r["candidate"]["projected_usd_per_1000_usable_checks"] == "3.47"
    assert r["paired_checks"] == {"both": 2, "neither": 1, "candidate_only": 2, "previous_only": 0}


def test_trial_late_update_and_age_limit(tmp_path, trial_data):
    trial_data["checks"] = 1
    rows = trial_data["candidate"]["responses"]
    rows.reverse()
    rows[-1]["received_at"] = "2026-11-16T19:55:00.000001-05:00"
    assert score(tmp_path, trial_data)["candidate"]["counts"] == {"no_response_yet": 1}
    rows[-1]["received_at"] = "2026-11-16T19:55:00-05:00"
    market = rows[-1]["capture"]["body"][0]["bookmakers"][0]["markets"][0]
    market["last_update"] = "2026-11-17T00:54:00Z"
    assert score(tmp_path, trial_data)["candidate"]["counts"] == {"usable": 1}
    market["last_update"] = "2026-11-17T00:53:59.999999Z"
    assert score(tmp_path, trial_data)["candidate"]["counts"] == {"market_too_old": 1}
    market["last_update"] = "2026-11-17T00:55:00.000001Z"
    assert score(tmp_path, trial_data)["candidate"]["counts"] == {"market_clock_after_receipt": 1}


def test_trial_no_fallback_and_no_usable_rows(tmp_path, trial_data):
    trial_data["previous"]["responses"] = []
    trial_data["max_age_seconds"] = 900
    r = score(tmp_path, trial_data)
    assert r["previous"]["projected_usd_per_1000_usable_checks"] is None
    assert r["previous"]["counts"] == {"no_response_yet": 5}
    assert r["candidate"]["by_deadline"][2] == "http_error"
    assert r["paired_checks"]["neither"] == 1
    trial_data["candidate"]["monthly_fee_usd_cents"] = 0
    assert score(tmp_path, trial_data)["candidate"]["projected_usd_per_1000_usable_checks"] == "0.00"


@pytest.mark.parametrize("fault", ["book", "sport", "clock", "outcome", "filters"])
def test_trial_failed_check_keeps_deadline(tmp_path, trial_data, fault):
    capture = trial_data["candidate"]["responses"][0]["capture"]
    event = capture["body"][0]
    book = event["bookmakers"][0]
    if fault == "book":
        book["key"] = "different"
    if fault == "sport":
        event["sport_key"] = "icehockey_nhl"
    if fault == "clock":
        del book["markets"][0]["last_update"]
    if fault == "outcome":
        book["markets"][0]["outcomes"].pop()
    if fault == "filters":
        capture["request"]["query"]["markets"] = "spreads"
    r = score(tmp_path, trial_data)
    assert r["candidate"]["by_deadline"][0] == "failed_capture_checks"
    assert r["paired_checks"]["previous_only"] == 1
    assert sum(r["paired_checks"].values()) == 5


@pytest.mark.parametrize("key,value", [
    ("first_decision", "2026-11-17T00:56:00Z"),
    ("first_decision", "2026-11-17T00:55:00"),
    ("checks", True), ("checks", 0), ("monthly_checks", 0), ("interval_seconds", -1),
    ("max_age_seconds", 60.5),
])
def test_trial_bad_schedule(tmp_path, trial_data, key, value):
    trial_data[key] = value
    result = run_trial(tmp_path, trial_data)
    assert result.returncode == 2 and not result.stdout


def test_trial_ambiguous_inputs_and_privacy(tmp_path, trial_data):
    rows = trial_data["previous"]["responses"]
    rows[-1]["received_at"] = "2026-11-16T19:54:55-05:00"
    assert run_trial(tmp_path, trial_data).returncode == 2
    rows.pop()
    trial_data["previous"]["monthly_fee_usd_cents"] = -1
    assert run_trial(tmp_path, trial_data).returncode == 2
    trial_data["previous"]["monthly_fee_usd_cents"] = 123
    text = json.dumps(trial_data)
    for bad in ['{"checks":7,' + text[1:], '{"Authorization":"private-example",' + text[1:],
                text.replace('"checks": 5', '"checks": NaN')]:
        result = run_trial(tmp_path, bad)
        assert result.returncode == 2 and not result.stdout
        assert "private-example" not in result.stderr and "Traceback" not in result.stderr


OPTIC = EXAMPLE / "opticodds"


def run_pair(*paths):
    return subprocess.run([sys.executable, str(OPTIC / "check.py"), *paths],
                          text=True, capture_output=True, timeout=10)


def test_opposite_orders_are_joined_by_side():
    result = run_pair()
    assert result.returncode == 0 and not result.stderr
    home, away = json.loads(result.stdout)
    assert (home["team"], home["optic_price"], home["parlay_price"]) == ("home", -120, -125)
    assert (away["team"], away["optic_price"], away["parlay_price"]) == ("away", 105, 110)
    assert home["optic_selection_utc"].endswith("00:56:07.250000+00:00")
    assert home["parlay_market_utc"] == away["parlay_market_utc"] == "2026-11-17T00:56:12+00:00"


@pytest.mark.parametrize("change", [
    lambda a, b: a.update(id="unknown"),
    lambda a, b: b.update(sport_key="baseball_mlb"),
    lambda a, b: b.update(home_team="private-example"),
    lambda a, b: a.update(start_date="2026-11-18T01:00:00Z"),
    lambda a, b: a["odds"][0].update(sportsbook="other"),
    lambda a, b: a["odds"][1].update(market_id="spread"),
    lambda a, b: a["odds"][1].update(selection=a["odds"][0]["selection"]),
    lambda a, b: a["odds"][1].update(price=True),
    lambda a, b: a["odds"][0].update(timestamp=1724865905598),
    lambda a, b: a["odds"][1].update(points=3),
    lambda a, b: b["bookmakers"].append(b["bookmakers"][0]),
    lambda a, b: b["bookmakers"][0]["markets"][0].pop("last_update"),
    lambda a, b: b["bookmakers"][0]["markets"][0].update(last_update="2026-11-17T00:59:56"),
    lambda a, b: b["bookmakers"][0]["markets"][0]["outcomes"].pop(),
    lambda a, b: b["bookmakers"][0]["markets"][0]["outcomes"][1].update(price=1.9),
])
def test_reject_incomplete_or_ambiguous_pair(tmp_path, change):
    packet = json.loads((OPTIC / "demo.json").read_text())
    change(packet["opticodds"]["data"][0], packet["parlayapi"][0])
    local = tmp_path / "sample.json"
    local.write_text(json.dumps(packet))
    result = run_pair(local)
    assert result.returncode == 2 and not result.stdout
    assert "Cannot match" in result.stderr and "private-example" not in result.stderr


@pytest.fixture
def archive():
    import importlib.util
    spec = importlib.util.spec_from_file_location("archive_check", EXAMPLE / "archive_check.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script


def test_offline_archive_replay_ignores_environment_key(archive, monkeypatch, capsys):
    monkeypatch.setenv("PARLAY_API_KEY", "fixture")
    monkeypatch.setattr(archive, "fetch", lambda *_: pytest.fail("sent request"))
    assert archive.main([]) == 0
    output = capsys.readouterr().out
    assert "hourly" in output and "game_day" in output and "too_old" in output
    assert "fixture" not in output


def test_archive_clock_precedes_decision(archive):
    t, headers = archive.fixture()
    assert archive.inspect_page(t, headers, [{}])["status"] == "hourly"
    assert archive.inspect_page(t, headers, [])["status"] == "empty"
    assert archive.inspect_page(t, headers, [None])["status"] == "bad_body"
    assert archive.inspect_page(t, {}, [{}])["status"] == "unknown"
    for key, value, reason in (
        ("X-Historical-Granularity", "game-day", "game_day"),
        ("X-Historical-Granularity", "15min", "unknown"),
        ("X-Historical-Date", "2026-12-20", "game_day"),
        ("X-Historical-Time-Ignored", "true", "game_day"),
        ("X-Historical-Time-Ignored", "?", "unknown"),
        ("X-Archive-Truncated", "true", "partial"),
        ("X-Markets-Unservable", "h2h", "partial"),
        ("X-Historical-Snapshot-End", "2026-12-20T20:00:00Z", "bad_clock"),
        ("X-Historical-Snapshot-End", "2026-12-20T19:00:00", "bad_clock"),
        ("X-Historical-Snapshot", "2026-12-20T18:59:59Z", "bad_clock"),
        ("X-Historical-Snapshot", "2026-02-30T18:00:00Z", "bad_clock"),
    ):
        assert archive.inspect_page(t, {**headers, key: value}, [{}])["status"] == reason
    assert archive.inspect_page(t, {**headers, "x-historical-granularity": "hourly"}, [{}])["status"] == "unknown"
    assert archive.inspect_page("2026-12-20T20:00:01Z", headers, [{}])["status"] == "too_old"
    assert archive.inspect_page("2026-12-20T18:59:59Z", headers, [{}])["status"] == "future"
    assert archive.inspect_page("2026-12-20T19:00:00Z", headers, [{}])["status"] == "hourly"


def test_archive_one_request_no_credential_in_output(archive, monkeypatch, capsys):
    import io
    from urllib.parse import parse_qs, urlsplit
    sent = []

    class Fake:
        def open(self, request, timeout):
            sent.append(request)
            response = io.BytesIO(b'[{"id":"fictional-private-row"}]')
            response.status = 200
            response.headers = {"X-Historical-Granularity": "game-day", "X-Requests-Last": "10"}
            return response

    monkeypatch.setattr(archive, "build_opener", lambda handler: Fake())
    monkeypatch.setenv("PARLAY_API_KEY", "fixture-key")
    assert archive.main(["--request", "5"]) == 1
    assert len(sent) == 1
    url = urlsplit(sent[0].full_url)
    assert url.netloc == "parlay-api.com" and url.path == "/v1/historical/sports/basketball_nba/odds"
    params = parse_qs(url.query)
    assert params["markets"] == ["h2h"] and params["date"][0].endswith("Z")
    assert "fixture-key" not in sent[0].full_url
    assert sent[0].unredirected_hdrs["X-api-key"] == "fixture-key"
    output = capsys.readouterr().out
    assert "game_day" in output and '"credits": 10' in output
    assert "fixture-key" not in output and "fictional-private-row" not in output


def test_no_unintended_request(archive, monkeypatch, capsys):
    monkeypatch.setenv("PARLAY_API_KEY", "   ")
    monkeypatch.setenv("PARLAYAPI_KEY", "old")
    monkeypatch.setattr(archive, "fetch", lambda *_: pytest.fail("sent request"))
    assert archive.main(["--request", "1"]) == 2
    with pytest.raises(SystemExit):
        archive.main(["--request", "0"])
    with pytest.raises(SystemExit):
        archive.main(["--req", "1"])


def test_archive_refusal_safe_and_no_retry(archive, monkeypatch, capsys):
    from urllib.error import HTTPError
    import io
    sent = []

    def denied(*args):
        sent.append(1)
        raise HTTPError("private", 403, "secret", {}, io.BytesIO(b'{"secret":"hidden"}'))

    monkeypatch.setattr(archive, "fetch", denied)
    monkeypatch.setenv("PARLAY_API_KEY", "fixture")
    assert archive.main(["--request", "21"]) == 1
    result = capsys.readouterr()
    assert "403" in result.err and len(sent) == 1
    for word in ["private", "secret", "hidden", "fixture"]:
        assert word not in result.out + result.err


def test_backup_demo_runs_without_a_file(tmp_path, trial_data):
    result = subprocess.run(
        [sys.executable, "-B", str(EXAMPLE / "trial.py"), "--demo"],
        cwd=tmp_path, text=True, capture_output=True, check=False,
    )
    assert result.returncode == 0 and not result.stderr
    assert not list(tmp_path.iterdir())
    report = json.loads(result.stdout)
    assert report == score(tmp_path, trial_data)
    assert report["candidate_as_backup"] == {
        "additional_usable_checks": 2,
        "usable_with_either": 4,
        "still_missing": 1,
        "projected_usd_per_1000_additional_checks": "6.94",
    }


def test_backup_excludes_overlap_even_with_cheaper_feed(tmp_path, trial_data):
    trial_data["max_age_seconds"] = 120
    trial_data["candidate"]["monthly_fee_usd_cents"] = 1
    report = score(tmp_path, trial_data)
    assert report["candidate"]["usable_checks"] == 4
    assert report["candidate_as_backup"]["additional_usable_checks"] == 0
    assert report["candidate_as_backup"]["projected_usd_per_1000_additional_checks"] is None


def test_backup_counts_complementary_deadlines(tmp_path, trial_data):
    # The incumbent covers a deadline the other feed misses.
    rows = trial_data["previous"]["responses"]
    rows[1]["received_at"] = "2026-11-17T00:57:00Z"
    rows[1]["capture"]["body"][0]["bookmakers"][0]["markets"][0]["last_update"] = rows[1]["received_at"]
    report = score(tmp_path, trial_data)
    assert report["paired_checks"]["previous_only"] == 1
    assert report["candidate_as_backup"]["usable_with_either"] == 5
    assert report["candidate_as_backup"]["still_missing"] == 0


@pytest.mark.parametrize("fee,monthly,expected", [(0, 1, "0.00"), (1, 1000, "0.03")])
def test_backup_uses_exact_fraction_then_rounds(tmp_path, trial_data, fee, monthly, expected):
    trial_data["monthly_checks"] = monthly
    trial_data["candidate"]["monthly_fee_usd_cents"] = fee
    assert score(tmp_path, trial_data)["candidate_as_backup"]["projected_usd_per_1000_additional_checks"] == expected


@pytest.mark.parametrize("empty,additional,combined", [
    (["previous"], 4, 4), (["candidate"], 0, 2), (["previous", "candidate"], 0, 0)
])
def test_backup_missing_data(tmp_path, trial_data, empty, additional, combined):
    for side in empty:
        trial_data[side]["responses"] = []
    backup = score(tmp_path, trial_data)["candidate_as_backup"]
    assert backup["additional_usable_checks"] == additional
    assert backup["usable_with_either"] == combined
    assert backup["still_missing"] == 5 - combined
    assert (backup["projected_usd_per_1000_additional_checks"] is None) == (additional == 0)
