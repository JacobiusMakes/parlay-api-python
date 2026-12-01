from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app import SAMPLE, load_snapshot, make_app, summarize
from parlay_api import CreditLimitExceededError, InvalidAPIKeyError, RateLimitedError


def test_offline_example_works_with_no_upstream_or_key(monkeypatch):
    monkeypatch.setenv("PARLAY_API_KEY", "dummy-private-value")
    with patch("app.ParlayAPI", side_effect=AssertionError("unexpected SDK call")):
        client = TestClient(make_app(load_snapshot(False)), base_url="http://localhost")
        first = client.get("/coverage")
        assert first.status_code == 200
        assert first.json()["mode"] == "fictional"
        assert first.json()["distinct_games"] == 3
        assert first.headers["cache-control"] == "no-store"
        assert client.get("/coverage").json() == first.json()
        assert "dummy-private-value" not in first.text
        assert client.get("/coverage", headers={"Host": "other.example"}).status_code == 400


def test_account_reads_once_and_excludes_other_fields(monkeypatch):
    monkeypatch.setenv("PARLAY_API_KEY", "dummy-key")
    with patch("app.ParlayAPI") as sdk:
        sdk.return_value.odds_coverage.return_value = dict(
            SAMPLE, total_games_covered=0, sources_count=0, private_note="unpublished"
        )
        client = TestClient(make_app(load_snapshot(True)), base_url="http://localhost")
        for _ in range(3):
            response = client.get("/coverage")
            assert response.json()["mode"] == "account"
            assert response.json()["distinct_games"] == 0
            assert "unpublished" not in response.text
            assert "dummy-key" not in response.text
        sdk.assert_called_once_with(api_key="dummy-key", timeout=10)
        sdk.return_value.odds_coverage.assert_called_once_with(
            "basketball_nba", regions="us", markets="h2h", fresh_within_seconds=900
        )


@pytest.mark.parametrize("error", [CreditLimitExceededError, RateLimitedError])
def test_denial_stops_after_one_attempt(monkeypatch, error):
    monkeypatch.setenv("PARLAY_API_KEY", "dummy-key")
    with patch("app.ParlayAPI") as sdk:
        sdk.return_value.odds_coverage.side_effect = error("upstream detail")
        with pytest.raises(error):
            load_snapshot(True)
        sdk.return_value.odds_coverage.assert_called_once()


@pytest.mark.parametrize("change", [
    {"total_games_covered": True}, {"sources_count": -2},
    {"sport_key": "soccer_epl"}, {"regions": ["uk"]}, {"markets": ["totals"]},
    {"serves": "both"}, {"fresh_within_seconds": 60}, {"as_of": "2026-01-14"},
])
def test_wrong_scope_counts_and_clocks_fail(change):
    with pytest.raises(ValueError):
        summarize(dict(SAMPLE, **change), "account")


def test_missing_key_stays_offline(monkeypatch):
    monkeypatch.delenv("PARLAY_API_KEY", raising=False)
    with patch("app.ParlayAPI", side_effect=AssertionError("unexpected SDK call")):
        with pytest.raises(InvalidAPIKeyError, match="server-side key"):
            load_snapshot(True)
