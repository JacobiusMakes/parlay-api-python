"""Compare prices for the same player prop in one returned page.

    python examples/ev_scanner.py --example
    python examples/ev_scanner.py basketball_nba player_points --baseline bet365

The first command runs two fictional basketball games offline. The second uses
PARLAY_API_KEY for a metered props request. Choose a reference book with both
sides priced. A difference from its no-vig estimate depends on that reference,
quote timing and settlement rules. This calculation does not verify availability.

NBA points example and budget:
https://github.com/JacobiusMakes/parlay-api-python/tree/main/examples/nba-player-points#read-an-empty-scan
"""
from __future__ import annotations

import argparse
import math
import os
import sys
from http.client import HTTPException
from urllib.error import HTTPError
from collections import defaultdict
from dataclasses import dataclass

from parlay_api import ParlayAPI, ParlayAPIError

DEFAULT_BASELINES = ["novig", "prophetx", "bet365"]


@dataclass(frozen=True)
class Selection:
    event: str
    player: str
    market: str
    period: str
    line: float


@dataclass(frozen=True)
class Edge(Selection):
    book: str
    side: str
    book_price: int
    book_implied: float
    fair_prob: float
    edge_pct: float
    baseline_book: str
    baseline_price: int


def text(value):
    return value.strip() if isinstance(value, str) else ""


def number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def price(value):
    value = number(value)
    if value is not None and value.is_integer() and abs(value) >= 100:
        return int(value)
    return None


def selection_for(row, sport, market):
    if not isinstance(row, dict) or row.get("sport_key", sport) != sport:
        return None
    event = text(row.get("canonical_event_id"))
    player = text(row.get("player") or row.get("player_name"))
    period = text(row.get("period"))
    line = number(row.get("line"))
    if not event or not player or row.get("market_key") != market or line is None:
        return None
    if period.casefold() in {"", "unknown", "unspecified", "ambiguous"}:
        return None
    return Selection(event, player, market, period, line)


@dataclass
class ScanResult:
    edges: list[Edge]
    rows: int
    references: int
    comparisons: int


def scan_rows(rows, sport, market, baselines, edge_threshold_pct):
    if not isinstance(rows, list):
        raise ValueError("Expected a flat array of player prop rows.")
    # Multiple price pairs for the same book and selection are ambiguous.
    groups = defaultdict(lambda: defaultdict(set))
    for row in rows:
        selection = selection_for(row, sport, market)
        if selection is None:
            continue
        book = text(row.get("bookmaker") or row.get("source"))
        if not book or row.get("is_dfs_flat_payout") or row.get("dfs_normalized"):
            continue
        pair = (price(row.get("over_price")), price(row.get("under_price")))
        groups[selection][book].add(pair)

    edges = []
    references = comparisons = 0
    for selection, quotes in groups.items():
        books = {book: next(iter(pairs)) for book, pairs in quotes.items() if len(pairs) == 1}
        reference = next((b for b in baselines if b in books and None not in books[b]), None)
        if reference is None:
            continue
        references += 1
        estimate = ParlayAPI.devig(*books[reference])
        for book, pair in books.items():
            if book == reference:
                continue
            for side, quoted, fair in zip(("Over", "Under"), pair, estimate):
                if quoted is None:
                    continue
                comparisons += 1
                implied = ParlayAPI.american_to_implied(quoted)
                difference = (fair - implied) * 100
                if difference >= edge_threshold_pct:
                    edges.append(Edge(
                        event=selection.event, player=selection.player, market=selection.market,
                        period=selection.period, line=selection.line, book=book, side=side,
                        book_price=quoted, book_implied=implied, fair_prob=fair,
                        edge_pct=difference, baseline_book=reference,
                        baseline_price=books[reference][0 if side == "Over" else 1],
                    ))
    edges.sort(key=lambda edge: -edge.edge_pct)
    return ScanResult(edges, len(rows), references, comparisons)


def scan_page(api, sport, market, baselines, edge_threshold_pct):
    rows = api.props(sport, markets=[market], odds_format="american")
    return scan_rows(rows, sport, market, baselines, edge_threshold_pct)


def compare_rows(rows, sport, market, baselines, edge_threshold_pct):
    return scan_rows(rows, sport, market, baselines, edge_threshold_pct).edges


def find_edges(api, sport, market, baselines, edge_threshold_pct):
    return scan_page(api, sport, market, baselines, edge_threshold_pct).edges


def summary(scan, threshold):
    if not scan.rows:
        return "No rows returned on this page. Check coverage for the requested market."
    if not scan.references:
        return "No eligible two-sided reference on this page. Check the baseline books and both prices."
    if not scan.comparisons:
        return "No price from another book matched the same game, player, market, period and line on this page."
    unit = "price" if scan.comparisons == 1 else "prices"
    return (f"Compared {scan.comparisons} {unit} on this page, counting each side separately. "
            f"Of those, {len(scan.edges) or 'none'} reached {threshold:g} pp.")


def example_rows():
    reference = dict(sport_key="basketball_nba", canonical_event_id="game-friday",
                     player="Jules Reed", market_key="player_points", period="FULL",
                     line=19.5, bookmaker="demo_reference", over_price=-110, under_price=-110)
    friday = dict(reference, bookmaker="demo_book", over_price=120, under_price=-140)
    sunday = dict(friday, canonical_event_id="game-sunday", over_price=150, under_price=-180)
    return [reference, friday, sunday]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("sport", nargs="?", help="e.g. basketball_nba")
    parser.add_argument("market", nargs="?", help="e.g. player_points")
    parser.add_argument("--example", action="store_true", help="run the fictional two-game example offline")
    parser.add_argument("--edge", type=float, default=3.0, help="minimum difference in percentage points")
    parser.add_argument("--top", type=int, default=20, help="maximum results to display")
    parser.add_argument("--baseline", nargs="+", help="reference books in preference order")
    parser.add_argument("--api-key", help="key for a metered request (prefer the PARLAY_API_KEY environment variable)")
    args = parser.parse_args(argv)
    if args.top < 1 or not math.isfinite(args.edge) or args.edge < 0:
        parser.error("--top must be positive and --edge must be finite and nonnegative")
    api = None
    if args.example:
        if args.sport or args.market or args.api_key or args.baseline:
            parser.error("--example supplies its own sport, market and books")
        print("Fictional NBA player points. Jules Reed has the same 19.5 line in two games.")
        print("Friday: the reference is -110/-110. The other book offers Over +120.")
        print("Sunday: Over +150 belongs to a different event and has no Sunday reference.")
        scan = scan_rows(example_rows(), "basketball_nba", "player_points", ["demo_reference"], args.edge)
    else:
        if not args.sport or not args.market:
            parser.error("choose --example or supply a sport and market")
        key = (args.api_key or os.environ.get("PARLAY_API_KEY") or "").strip()
        if not key:
            parser.error("set PARLAY_API_KEY for a metered request, or use --example")
        try:
            api = ParlayAPI(api_key=key)
            scan = scan_page(api, args.sport, args.market,
                             args.baseline or DEFAULT_BASELINES, args.edge)
        except (ParlayAPIError, AttributeError, ValueError, TimeoutError, HTTPException) as error:
            # PyPI 0.3.3 can raise AttributeError while decoding a nested 403.
            # These examples are standalone downloads. Never print the response or key.
            response = error.__context__
            status = response.code if isinstance(response, HTTPError) else None
            if isinstance(error, AttributeError) and status != 403:
                raise
            if status is not None:
                response.close()
            help_text = {
                401: "HTTP 401. Check PARLAY_API_KEY in your private environment.",
                402: "HTTP 402. Check payment status at https://parlay-api.com/dashboard/billing",
                403: "HTTP 403. Check credits and access at https://parlay-api.com/dashboard "
                     "before retrying. See https://github.com/JacobiusMakes/parlay-api-python/tree/main/examples/first-response",
                429: "HTTP 429. Pause and follow Retry-After when available.",
            }.get(status, "Request failed. Check the request and usage before retrying.")
            if isinstance(error, TimeoutError) or isinstance(getattr(response, "reason", None), TimeoutError):
                help_text = "Request timeout. Check usage before sending another request."
            print(help_text, file=sys.stderr)
            return 1

    print(summary(scan, args.edge))
    for edge in scan.edges[:args.top]:
        print(f"{edge.event} | {edge.player} | {edge.market} | {edge.period} | {edge.side} {edge.line:g}")
        print(f"  {edge.book} {edge.book_price:+d} implies {100 * edge.book_implied:.2f}%. "
              f"{edge.baseline_book} no-vig estimate {100 * edge.fair_prob:.2f}%. "
              f"Difference {edge.edge_pct:+.2f} pp.")
    if api is not None:
        quota = api.last_quota
        remaining = quota.requests_remaining if quota else None
        used = quota.requests_used if quota else None
        last = quota.requests_last if quota else None
        print(f"Credits remaining: {remaining if remaining is not None else 'unknown'} | "
              f"Last request: {last if last is not None else 'unknown'} | "
              f"Used: {used if used is not None else 'unknown'}")
    if not scan.edges and (args.example or (args.sport, args.market) == ("basketball_nba", "player_points")):
        print("NBA points walkthrough: https://github.com/JacobiusMakes/parlay-api-python/"
              "tree/main/examples/nba-player-points#read-an-empty-scan")
    return 0


if __name__ == "__main__":
    sys.exit(main())
