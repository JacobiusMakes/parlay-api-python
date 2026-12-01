"""Serve a single private coverage snapshot on the loopback interface."""

import argparse
import os
from datetime import datetime

import uvicorn
from fastapi import FastAPI, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware

from parlay_api import (
    CreditLimitExceededError,
    InvalidAPIKeyError,
    ParlayAPI,
    ParlayAPIError,
    RateLimitedError,
    TierGatedError,
)

SPORT = "basketball_nba"
SAMPLE = {
    "sport_key": SPORT,
    "regions": ["us"],
    "markets": ["h2h"],
    "serves": "pregame",
    "fresh_within_seconds": 900,
    "as_of": "2026-01-14T12:00:00+00:00",
    "sources_count": 2,
    "total_games_covered": 3,
}


def summarize(report, mode):
    for field in ("sport_key", "regions", "markets", "serves", "fresh_within_seconds"):
        if report[field] != SAMPLE[field]:
            raise ValueError("Unexpected coverage scope")
    fields = ("sources_count", "total_games_covered")
    if any(type(report[k]) is not int or report[k] < 0 for k in fields):
        raise ValueError("Expected nonnegative coverage counts")
    observed = datetime.fromisoformat(report["as_of"].replace("Z", "+00:00"))
    if observed.tzinfo is None:
        raise ValueError("Missing observation timezone")
    return {
        "mode": mode,
        "sport_key": SPORT,
        "regions": ["us"],
        "market": "h2h",
        "scope": "pregame",
        "fresh_within_seconds": 900,
        "observed_at": observed.isoformat(),
        "sources_with_games": report["sources_count"],
        "distinct_games": report["total_games_covered"],
    }


def make_app(snapshot):
    app = FastAPI(title="Private NBA coverage snapshot", docs_url=None, redoc_url=None,
                  openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.get("/coverage")
    def coverage(response: Response):
        response.headers["Cache-Control"] = "no-store"
        return snapshot

    return app


def load_snapshot(use_account):
    if not use_account:
        return summarize(SAMPLE, "fictional")
    key = os.environ.get("PARLAY_API_KEY", "").strip()
    if not key:
        raise InvalidAPIKeyError("Account mode needs a server-side key")
    report = ParlayAPI(api_key=key, timeout=10).odds_coverage(
        SPORT, regions="us", markets="h2h", fresh_within_seconds=900
    )
    return summarize(report, "account")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", action="store_true", help="make one private coverage request")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Choose a port from 1 to 65535.")
    try:
        snapshot = load_snapshot(args.account)
    except InvalidAPIKeyError:
        parser.exit(1, "Check the private PARLAY_API_KEY in the server environment.\n")
    except TierGatedError:
        parser.exit(1, "The account was denied access. Check the route and plan.\n")
    except CreditLimitExceededError:
        parser.exit(1, "The account reached a usage limit. Check its allowance.\n")
    except RateLimitedError:
        parser.exit(1, "The service rate-limited this request. Wait before starting again.\n")
    except (ParlayAPIError, OSError):
        parser.exit(1, "The coverage request failed. Check service availability.\n")
    except (ValueError, KeyError, TypeError, AttributeError):
        parser.exit(1, "The coverage response had an unexpected scope, clock or count.\n")
    uvicorn.run(make_app(snapshot), host="127.0.0.1", port=args.port, access_log=False)
