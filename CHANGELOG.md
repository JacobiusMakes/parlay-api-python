# Changelog

If the [PyPI 0.3.3](https://pypi.org/project/parlay-api/0.3.3/) demo only exports a CSV header, run `python -m parlay_api --sport icehockey_nhl` to check a different sport without upgrading. [Why the default matters](https://jacobiusmakes.github.io/parlayapi-notebooks/first-response-recovery/#csv) · [Compare schedules in your language](https://jacobiusmakes.github.io/parlayapi-notebooks/first-odds/).

Using the [0.3.3 package on PyPI](https://pypi.org/project/parlay-api/0.3.3/)? [Run its price converters in Jupyter](https://jupyter.org/try-jupyter/lab/index.html?fromURL=https%3A%2F%2Fraw.githubusercontent.com%2FJacobiusMakes%2Fparlay-api-python%2Fmain%2Fexamples%2Fprice-pair.ipynb) with two fictional basketball quotes. Change the away price from +110 to −110 to see why the modeled surplus disappears. The notebook needs no account or API key.

**If a request stops at `AttributeError` on PyPI 0.3.3**, a nested HTTP 403 can trigger this
while the client reads the refusal. [Check the installed version and next steps](examples/first-response/).
The standalone examples linked from PyPI now report the failure without printing server messages.
These are example changes only.

## 0.3.7 - 2026-12-27

- After a usable public CSV, the terminal offers a free signup link back to the same
  sport and moneyline request. No link is opened by the CLI. The CSV stays unchanged.
- Only an authenticated HTTP 403 with a recognized credit code directs users to billing.
  Top-level and nested error codes are supported. A rate limit still calls for a pause.
- The command-line starter says in plain words when credits or a request limit run out,
  and when a board has no games. Server text is still not printed.
- The `ev` help no longer says that results are compared with Pinnacle, which is not served
  live: each row names its baseline book. The `futures` help and type now say that it
  returns a list.
- `python -m parlay_api` and `examples/odds_workspace.py` ask for `basketball_nba` when
  `--sport` is omitted, with or without `--full`. 0.3.6 asks for `baseball_mlb`. Pass
  `--sport baseball_mlb` to keep the old board.
- `ParlayAPI()` with no argument reads `PARLAY_API_KEY`, then `PARLAYAPI_KEY`. A key passed
  as `api_key` still wins. If you have both variables set to different keys, the
  client now uses `PARLAY_API_KEY`.

## 0.3.6 - 2026-12-05

- Preserve fractional-second quote clocks on Python 3.9. For example, `14:04:00.12Z` retains both digits in the CSV. Empty and invalid clock fields still produce empty cells.
- Report timestamps with invalid offset minutes, such as `+01:60`, through the existing timestamp diagnostic.
- Link the packaged quickstart to the same runnable examples readers can open on GitHub.

## 0.3.5 - 2026-12-01

- Handle nested service errors on authenticated requests. Monthly credit exhaustion
  raises `CreditLimitExceededError` and a historical lookback denial raises
  `TierGatedError`. The client reads the service message and closes the HTTP response.
- Add a [six-case first-response guide](examples/first-response/) and an
  [optional FastAPI coverage starter](examples/fastapi-coverage/).

## 0.3.4 - 2026-11-30

- Add an opt-in, keyless `--find-example` command. It checks up to three distinct public boards and advances only after a successful empty response. Existing single-sport and authenticated commands retain their request behavior.
- Add a single-sport first-run command and explain how to read an empty CSV.

## 0.3.3 - 2026-09-05

- Bundle the existing standalone odds workspace starter in the installed package.
  Run `python -m parlay_api` for one no-key US moneyline demo request, or explicitly
  use `--full` with your own `PARLAY_API_KEY` for an account request.
- Keep `examples/odds_workspace.py` as the single implementation and working
  standalone download. No new dependency, polling loop, retry or key storage.
- Lead the README with the first response and own-key transition. Replace broad
  coverage, comparison and profit claims with response limits and current links.
- Preserve source timestamps, duplicate-group exclusions, CSV escaping and
  response validation in both entry points. Add installed-package parity checks.


## 0.3.2 (2026-08-25)

### Changed

- README: corrected source count to "45+ sportsbooks & sources"
  (the "22 sources" figure was stale).
- README: pricing table replaced with a link to
  [parlay-api.com/pricing](https://parlay-api.com/pricing) so listed
  prices can't drift out of date. Free tier (1,000 credits/month, no
  card) and Business+ WebSocket availability stated inline.
- Package classifier: Development Status 4 - Beta upgraded to
  5 - Production/Stable.
- Repo synced with the code published to PyPI as 0.3.0/0.3.1 (those
  releases were published without a matching repo push; see below).

## 0.3.0 / 0.3.1 (published to PyPI without a repo push)

### Added

- Keyless client: `ParlayAPI()` now works without an API key for
  keyless endpoints (sports, status, live board), with fallback to
  the `PARLAYAPI_KEY` environment variable. Keyed calls raise
  `InvalidAPIKeyError` at call time.
- POST support in the request layer (`method`, `json_body`).
- Value-hunting methods: `middles()`, `verdict()`,
  `parlay_verdict()`, `best_bets()`, `set_bettable_books()`,
  `bettable_books()`.

## 0.2.0 (2026-05-04)

Major method coverage expansion. v0.1.0 shipped with 9 endpoint methods;
v0.2.0 brings the SDK to 23 endpoint methods (+ 9 math/devig helpers).

### Added

- `bookmakers(all=False)`: bookmaker registry with status (active /
  merged / decommissioned / not_yet_integrated).
- `participants(sport_key)`: teams or players that have appeared in
  events for a sport.
- `live(sport_key, regions, markets, bookmakers, odds_format)`: in-play
  events only.
- `compare(sport_key, markets, odds_format)`: side-by-side line
  comparison across all books per event with best-line highlight.
- `arbitrage(sport_key, min_profit)`: pre-computed cross-book
  arbitrage opportunities.
- `ev(sport_key, min_edge)`: pre-computed +EV opportunities vs no-vig
  consensus.
- `consensus(sport_key, markets, odds_format)`: no-vig consensus fair
  odds across all books.
- `closing_lines(sport_key)`: most recent closing prices for completed
  events.
- `historical_closing_odds(sport_key, markets, ...)`: historical
  closing lines for both game-line markets and player props. Mix
  `markets="h2h,player_strikeouts"` freely; game lines route to
  historical_odds, props to prop_closing_lines.
- `line_movement(sport_key, event_id, market_key, ...)`: time-series
  price history for one market.
- `prop_coverage(sport_key)`: which bookmakers cover which prop
  market types per sport.
- `historical_coverage()`: archive stats including per-sport coverage
  map.
- `prediction_markets(sport_key)`: Kalshi + Polymarket prices
  normalized to the same schema as sportsbook responses.
- `exchange_markets(sport_key)`: Novig + ProphetX exchange prices
  including lay sides.
- `inplay_arbs()`: cross-source in-play arbitrage firehose.
- `stats()`: live API throughput stats (public, no auth).
- `health()`: liveness probe (public, no auth).

### Changed

- `pyproject.toml` description rewritten to reflect the wider scope
  (props, prediction markets, exchanges, historical archive).

### Migration from 0.1.0

No breaking changes. Existing code keeps working. New methods are
additive.

## 0.1.0 (2026-04-26)

Initial release. Shipped:

- `sports`, `odds`, `events`, `scores`, `historical_odds`, `props`,
  `prop_markets`, `futures`, `usage` REST methods.
- `websocket_url` helper.
- Devig math helpers: `american_to_implied`, `american_to_decimal`,
  `decimal_to_american`, `implied_to_american`, `devig` (multiplicative,
  additive, power), `edge`.
- Error class hierarchy: `ParlayAPIError`, `InvalidAPIKeyError`,
  `CreditLimitExceededError`, `RateLimitedError`, `TierGatedError`.
- `Quota` dataclass for tracking `x-requests-*` headers.
