# parlay-api

Python SDK for ParlayAPI: sports odds and player props (including PrizePicks, Underdog, DraftKings and FanDuel) from about 30 sportsbooks, exchanges and fantasy apps, as plain lists and dicts.

Free 1,000 credits a month, no card. Starter is $5 a month for 20,000 credits ([all plans](https://parlay-api.com/pricing)).

Install it in a virtual environment (Python 3.9+; on Windows use `py -m venv .venv`, then `.venv\Scripts\activate`) and
make one public NBA request without a key:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install https://github.com/JacobiusMakes/parlay-api-python/releases/download/v0.3.7/parlay_api-0.3.7-py3-none-any.whl
python -m parlay_api --sport basketball_nba > odds.csv
```

**Only column names after installing from PyPI?** Version 0.3.3 starts with MLB. Run the NBA command above in your existing environment or [choose NHL or Premier League and estimate monthly credits in your language](https://jacobiusmakes.github.io/parlayapi-notebooks/first-odds/).

**Updating an existing job?** Version 0.3.7 defaults to NBA, including with
`--full`. Pass `--sport baseball_mlb` to keep MLB. If both key variables are
set, the Python client now prefers `PARLAY_API_KEY` over `PARLAYAPI_KEY`.
Check which account your job will use [before switching](https://github.com/JacobiusMakes/parlay-api-python/releases/tag/v0.3.7).

Convert American odds to decimal and remove the margin from a complete market. Try one request without a key.

[NHL odds in Python](examples/nhl.en-CA.md) · [LNH en Python](examples/nhl.fr-CA.md) · [Cuotas de fútbol en Python](examples/football-1x2.es.md) · [Odds de futebol em Python](examples/football-1x2.pt-BR.md)

## How much will my NBA model use?

Check every five minutes for four hours on 20 nights and you have **960 checks**.

- **Moneylines only** at DraftKings and FanDuel use 960 credits. [Start free with 1,000 credits](https://parlay-api.com/signup?utm_source=python_sdk&utm_medium=readme&utm_campaign=nba_first_checks&utm_content=moneyline).
- **Add one player points page** from PrizePicks and Underdog every check and the estimate rises to 3,840 credits. [Choose Starter at $5/month for 20,000 credits](https://parlay-api.com/signup?tier=starter&billing_interval=month&utm_source=python_sdk&utm_medium=readme&utm_campaign=nba_first_checks&utm_content=both).

[Estimate a different schedule](https://parlay-api.com/cost) or [review your existing plan](https://parlay-api.com/dashboard/billing).
Allow for extra pages, retries and other calls. No polling starts here.

**Check one request.** Set `PARLAY_API_KEY` in your private environment or IDE secret settings.
Keep the value out of code and shell history. Run this in Python for one US moneyline
board (budget 1 credit). To request one player points page instead, change
`market` to `"player_points"` (budget 3 credits).

```python
import os
from parlay_api import (ParlayAPI, ParlayAPIError, InvalidAPIKeyError,
                        CreditLimitExceededError, RateLimitedError)

market = "moneyline"
key = os.environ.get("PARLAY_API_KEY", "").strip()
if not key or any(c.isspace() for c in key):
    raise SystemExit("Set PARLAY_API_KEY to one key for the intended account.")

client = ParlayAPI(api_key=key)
try:
    if market == "moneyline":
        label = "Game rows"
        rows = client.odds("basketball_nba", regions="us", markets="h2h",
                           bookmakers=["draftkings", "fanduel"])
    elif market == "player_points":
        label = "Prop rows"
        rows = client.props("basketball_nba", markets=[market],
                            bookmakers=["prizepicks", "underdog"])
    else:
        raise SystemExit("Choose moneyline or player_points.")
except InvalidAPIKeyError:
    raise SystemExit("Check PARLAY_API_KEY before trying again.")
except CreditLimitExceededError:
    raise SystemExit("Wait for the reset or review https://parlay-api.com/dashboard/billing")
except RateLimitedError:
    raise SystemExit("Rate limited. Wait before trying again.")
except (ParlayAPIError, OSError, ValueError):
    raise SystemExit("Request failed. Check the key, plan access and usage before retrying.")

if not isinstance(rows, list):
    raise SystemExit("Unexpected response. Check usage before retrying.")
quota = client.last_quota
print(f"{label}: {len(rows)}")
cost = quota.requests_last
print("Credits charged:", cost if cost is not None else "unknown")
if cost is not None:
    print("Credits for 960 calls at this cost:", 960 * cost)
print("Remaining:", quota.requests_remaining if quota.requests_remaining is not None else "unknown")
```

A successful empty list can still cost credits. Row counts alone cannot confirm
that both books quoted the same event or that a fantasy line has a cash price.
[Practice matching two books on a public sample](#does-your-game-have-two-usable-quotes).

Already have a feed? [Test what a second feed adds](https://github.com/JacobiusMakes/parlay-api-python/tree/main/examples/odds-migration#is-a-second-odds-feed-worth-paying-for)
when your first one misses a deadline. The NBA replay runs offline.

Using an AI assistant instead? The [MCP server](https://github.com/JacobiusMakes/parlay-api-mcp#claude-code) connects to Claude Code with one command.

Not included: live Pinnacle odds (a delayed pregame feed only), in-play bet365 or Caesars, Kalshi game prices for NBA, NFL, NHL or college games, and bet placement.

## Build an odds dashboard

[Running Streamlit on a Raspberry Pi?](examples/streamlit-match-window.md) Price a 30-second Serie A refresh over match evenings or a full month, then check what each cache miss actually cost.

[Download the one-file NBA dashboard](https://raw.githubusercontent.com/JacobiusMakes/parlay-api-python/main/examples/odds_dashboard.py).
It runs on your computer with Python 3.9+ and the standard library. Before adding a key, try
two refresh schedules for six hours a night over 30 days. Save the file above or use
`curl -fLO https://raw.githubusercontent.com/JacobiusMakes/parlay-api-python/main/examples/odds_dashboard.py`.
Both estimates work offline.

```sh
python3 odds_dashboard.py --minutes 15 --estimate 6 30
python3 odds_dashboard.py --minutes 1 --estimate 6 30
```

| Time between checks | Checks per night | Monthly credit budget | Smallest plan for this example |
| --- | ---: | ---: | --- |
| 15 minutes | 24 | 720 | [Free, 1,000 credits](https://parlay-api.com/signup?utm_source=python_sdk&utm_medium=example&utm_campaign=nba_dashboard_pacing&utm_content=quarter_hour) |
| 1 minute | 360 | 10,800 | [Starter, $5 monthly for 20,000 credits](https://parlay-api.com/signup?tier=starter&billing_interval=month&utm_source=python_sdk&utm_medium=example&utm_campaign=nba_dashboard_pacing&utm_content=minute) |

One request covers the US NBA moneyline board across books. Budget one credit per check.
The example assumes one running copy, closed at the end of each session. Count other
requests, restarts and longer sessions against the same allowance. [Check current plans](https://parlay-api.com/pricing).

Set `PARLAY_API_KEY` privately and run `python3 odds_dashboard.py --minutes 15`. Open
http://127.0.0.1:8000 and check credits used and remaining above the table. Without
`--minutes` the default is one minute. Close all tabs to stop automatic checks.

**Changed your key?** The dashboard reads it only at startup. On HTTP 401 the example
clears the board and stops sending that key, even if you reload. Stop the server with
Ctrl+C, check the key status in your [existing account](https://parlay-api.com/dashboard),
and set `PARLAY_API_KEY` privately to your saved valid key. Check for an old
`PARLAYAPI_KEY` fallback if you use both names. Restart with the same interval and
reopen the page. Rotating a key replaces it for other clients too.

If the board reports an account payment issue, [review billing](https://parlay-api.com/dashboard/billing)
privately. For a credit refusal or a zero balance, wait for sufficient credits or
review your plan. Other 403 responses can reflect access restrictions. After a 429,
wait for the rate limit and local check interval to pass before trying again.

For personal use. Public display of odds needs a separate agreement ([Terms](https://parlay-api.com/terms)).

For PrizePicks, Underdog and Sleeper player lines, see the two pick'em programs in the next section:
[pickem_gap.py](examples/pickem_gap.py) and [pickem_sides.py](examples/pickem_sides.py).

## Is there a PrizePicks or Underdog API?

We know of no public developer API from PrizePicks or Underdog. ParlayAPI is an independent
service, not run or endorsed by either app, that returns their player lines and Sleeper's from one
route, `/v1/sports/{sport}/props`. Each example uses Python’s standard library.

### Compare app lines and sportsbook prices in one request

If PrizePicks lists 20.5 points and Underdog lists 21.5, how many sportsbooks
price both sides at 20.5? Check the gap and the sportsbook prices on one
NBA player points page. Running the two separate programs costs six credits
per check. The combined command budgets three and uses the same response
for both views.

Download the standalone script and estimate the month first. The estimate runs
offline even if you have a key.

```sh
curl -fSLO https://raw.githubusercontent.com/JacobiusMakes/parlay-api-python/main/examples/pickem_sides.py
python3 pickem_sides.py --with-gaps --estimate 240
```

For two hours on each of 20 nights, starting at the beginning of the window
and stopping before the end, one page per check works out to:

- Every ten minutes, 240 checks × 3 = 720 credits. [Start free with 1,000 credits](https://parlay-api.com/signup?utm_source=python_sdk&utm_medium=readme&utm_campaign=pickem_one_page&utm_content=ten_minutes).
- Every five minutes, 480 checks × 3 = 1,440 credits. [Choose Starter at $5/month for 20,000 credits](https://parlay-api.com/signup?tier=starter&billing_interval=month&utm_source=python_sdk&utm_medium=readme&utm_campaign=pickem_one_page&utm_content=five_minutes).

[Check a different schedule](https://parlay-api.com/cost) or [review your existing plan](https://parlay-api.com/dashboard/billing).
Other requests and retries count too. No timer starts.

For **one account request**, set `PARLAY_API_KEY` privately and run:

```sh
python3 pickem_sides.py --with-gaps
```

The first list shows app lines at least half a point apart for the same game,
player and stat. The next compares sportsbook prices at each app line.
A missing match on this page leaves coverage unknown. A combined page can
fill up sooner because it includes more sources. If the script warns about
incomplete data, narrow the market filter or use the app-only
[pickem_gap.py](examples/pickem_gap.py) instead. Neither command fetches another page automatically.

Here are a few sample rows with fictional players and prices.

```
Alex Sample              player_points    prizepicks 20.5, underdog 21.5  [2030-01-01 Away Club at Home Club]
Alex Sample              player_points    prizepicks  20.5  books: over 54% (2)  [2030-01-01 Away Club at Home Club]
Blair Example            player_points    sleeper     14.5  books' main line 15.5 (2)  [2030-01-01 Away Club at Home Club]
```

Both scripts default to NBA points. Use `--sport` and `--markets` to change that. Games that have started are
left out, and known spellings of one stat (such as `player_pass_yds` and `player_passing_yards`)
are joined. Rows missing a game ID, player or stat are skipped. Where an app row shows +100,
-100 and 50 percent, that is a placeholder and not a price. The sportsbook percent has the margin
removed and is not a forecast. Players are matched by exact name, so some are missed. API data use
is governed by the [Terms](https://parlay-api.com/terms). Not betting advice. 21+.

## Examples and guides

Python 3.9+ SDK for [ParlayAPI](https://parlay-api.com). The default install has
no runtime dependencies and includes a one-request odds-to-CSV starter.

**Modeling ten NBA games?** Fetch US pregame spreads once per check, then loop over
the returned games in Python. For four hours a night over 20 nights in a month,
[checking every five minutes](https://parlay-api.com/playground?sport=basketball_nba&markets=spreads&interval=5&hours=4&days=20&live=0&utm_source=python_sdk&utm_medium=readme&utm_campaign=python_board_budget&utm_content=spreads_5m#project)
uses **960 credits** and fits Free. [Checking every minute](https://parlay-api.com/playground?sport=basketball_nba&markets=spreads&interval=1&hours=4&days=20&live=0&utm_source=python_sdk&utm_medium=readme&utm_campaign=python_board_budget&utm_content=spreads_1m#plan)
uses **4,800** and fits Starter. These estimates exclude retries and other usage.
You can inspect the code without a key. Running it makes one keyed request.
Already have a key? [Export the NBA spreads once](#continue-with-your-own-account).

**Two credits left and the next NBA call fails?** [Check how many full requests still fit](https://github.com/JacobiusMakes/parlay-api-python/tree/main/examples/first-response#how-many-nba-checks-are-left) using the balance from a successful Python response. A three-market request can stop with credits still on the key.

**Modeling NBA player props?** [Check recent player points row counts by sportsbook](examples/nba-player-points/)
with your key for zero credits, or [budget six hours of checks](examples/nba-player-points/#how-many-nba-props-checks-fit-in-a-month).
With a saved response, [find a line, price and update time](examples/nba-player-points/#check-one-saved-page-before-another-request)
or [compare two player prices offline](examples/nba-player-points/#compare-two-nba-player-points-prices).
Before another request, [see how many snapshots your remaining credits cover](https://github.com/JacobiusMakes/parlay-api-python/tree/main/examples/nba-player-points#can-i-afford-the-second-snapshot).

**Backtesting historical player props?** [Check a saved CSV before training](https://github.com/JacobiusMakes/parlay-api-python/tree/main/examples/historical-export#did-all-the-player-prop-rows-arrive).
Try a file that ends on a complete row but comes up one record short, then compare
a daily collection schedule with a two-week backfill. The exercise runs offline.

## Test NBA odds in Python without an API key

Run this in Python 3.9+ before installing the SDK or creating an account.
ParlayAPI’s free [NBA odds endpoint](https://parlay-api.com/v1/try/basketball_nba/odds)
returns up to five games with US moneylines in American odds. The first game’s
scheduled start may have passed. This example finds the **earliest future start
in the sample** and prints that matchup’s moneyline (`h2h`) prices and market
times by sportsbook. If every reported start has passed, the same response
can still tell you [how many pregame checks you would have needed](#how-many-requests-would-this-slate-take).
The example makes one public request and never starts polling.

```python
import json
from datetime import datetime, timedelta, timezone
from urllib.request import urlopen

url = "https://parlay-api.com/v1/try/basketball_nba/odds"
with urlopen(url, timeout=10) as response:
    board = json.load(response)

games = board["events"]
if board["sport_key"] != "basketball_nba" or not isinstance(games, list):
    raise ValueError("Expected an NBA events list")
count = board["events_returned"]
if type(count) is not int or count != len(games):
    raise ValueError("Event count mismatch")

now = datetime.now(timezone.utc)
next_start = None
starts = []
for game in games:
    if not isinstance(game, dict) or game.get("sport_key") != "basketball_nba":
        raise ValueError("Expected an NBA game")
    if game.get("commence_time_reported") is not True:
        continue
    stamp = game.get("commence_time")
    if not isinstance(stamp, str):
        raise ValueError("Missing scheduled start")
    # %z requires a time zone, such as Z (UTC) or -05:00.
    fmt = "%Y-%m-%dT%H:%M:%S.%f%z" if "." in stamp else "%Y-%m-%dT%H:%M:%S%z"
    start = datetime.strptime(stamp, fmt).astimezone(timezone.utc)
    starts.append(start)
    if start > now and (next_start is None or start < next_start):
        next_start, matchup = start, game

print("Games in this sample", len(games))
if next_start is not None:
    print(matchup["away_team"], "at", matchup["home_team"], matchup["commence_time"])
    for book in matchup["bookmakers"]:
        for market in book["markets"]:
            if market["key"] == "h2h":
                print(book["key"], market.get("last_update") or "time unknown")
                for side in market["outcomes"]:
                    print(" ", side["name"], side["price"])
elif games:
    print("No future start reported in this sample.")
    if starts:
        # One check on each UTC minute in [start - 1 hour, start).
        checks = set()
        for start in starts:
            end = start.replace(second=0, microsecond=0)
            if end < start:
                end += timedelta(minutes=1)
            checks.update(end - timedelta(minutes=i) for i in range(1, 61))
        print("Reported starts", len(starts))
        print("Separate minute checks", 60 * len(starts))
        print("Shared NBA board checks", len(checks))
        print("Credits for 20 repeats at one credit per check", 20 * len(checks))
```

Compare the times beside two sportsbooks. They can differ even in one response.
A market time describes that market’s last update and cannot tell you whether
a price is still available.

A zero count describes only this response. Network and HTTP errors stop the script.
For HTTP 429, wait for the shared limit to reset before trying again.

[Start an NBA moneyline project with a free account](https://parlay-api.com/signup?next=%2Fplayground%3Fsport%3Dbasketball_nba%26markets%3Dh2h%23project&utm_source=python_sdk&utm_medium=readme&utm_campaign=python_no_key&utm_content=nba_market_times)
when you need to choose your own filters. Check your plan and credit cost before sending a keyed request.

### How many requests would this slate take?

A late-night run on December 22, 2026 at 03:56 UTC returned five games and no
future start. The reported starts were 00:10, 00:11, 00:40, 03:10 and
03:30 UTC. The code above skips past prices. It can still use those times
to price a schedule for a similar night.

Suppose you check once a minute for the hour before each scheduled start.
Five separate loops would check **300 times**. One sport-wide request can
serve all the games you follow at the same minute. The first three windows
overlap into 90 minutes and the last two into 80, so **170 checks** cover
the schedule. The gap between groups costs nothing if you pause polling.

For one US NBA moneyline market, budget one credit per billable league call.
Twenty repeats of that schedule would use **3,400 credits** before retries.
[Price a rounded three-hour schedule on 20 nights](https://parlay-api.com/playground?sport=basketball_nba&markets=h2h&interval=1&hours=3&days=20&live=0&utm_source=python_sdk&utm_medium=readme&utm_campaign=nba_slate_windows&utm_content=three_hours#plan)
to allow ten extra minutes per night. That example uses **3,600 credits**
and fits Starter. Switch to five minutes for **720 credits** within Free
if your other usage fits. A slower check can miss a price change.

The estimate uses only reported starts in the sample. A missing start,
a game outside the sample or a reschedule can change your workload.
A scheduled start doesn't confirm game status or price availability.
The estimate assumes you can reuse one response across your own checks.
It doesn't reconstruct earlier prices or guarantee a book will quote a game.

Updating a scoreboard? One US NBA moneyline request per minute for six hours a night
over 30 nights adds up to 10,800 requests. [Replay a two-minute price move at that cost](https://jacobiusmakes.github.io/parlayapi-collections/odds-api-cost/?via=python_scoreboard#schedule-v1/nba/1/6/30/1/h2h).
Change the interval to five minutes and compare a 6:00 start with 6:03. Both schedules
use 2,160 monthly credits in this example. Only one catches the higher price.
The interactive replay uses fictional prices and needs JavaScript. This counts one league request per refresh.

[Would your app catch an eight-second price move?](https://jacobiusmakes.github.io/parlayapi-collections/odds-stream-timing/#polling) Compare REST polling and odds streaming with a fictional NBA moneyline.

Checking one event at a time? [Put a daily limit on your Python loop](examples/event-budget/) before you repeat it.

Evaluating an [OpticOdds alternative for NBA odds](examples/odds-migration/opticodds/)? Run two saved responses through the Python checker. It catches a home/away mix-up before you compare prices or choose a plan.

## Does your game have two usable quotes?

[Check DraftKings and FanDuel in your browser](https://jacobiusmakes.github.io/parlayapi-collections/two-books/). Choose **Check the NBA sample** for one public request. In one five-game response, only three games listed both books. An inner join on game ID would have hidden the other two.

Compare the away and home prices and the two market timestamps. A missing book only tells you about this response. The preview returns up to five games and can change on the next request.

<details>
<summary>Find the missing books in Python using the same response</summary>

Choose **Save this sample as board.json**. Run this code in the folder containing the file. It uses Python's standard library and makes no network requests.

```python
import json
from pathlib import Path

board = json.loads(Path("board.json").read_text(encoding="utf-8"))
games = board["events"]
if board["sport_key"] != "basketball_nba" or not isinstance(games, list):
    raise ValueError("Choose the NBA sample and save it again.")

print(f"{len(games)} games in this response")
for game in games:
    books = {book["key"] for book in game["bookmakers"]}
    missing = {"draftkings", "fanduel"} - books
    status = "missing " + ", ".join(sorted(missing)) if missing else "both listed"
    print(game["id"], game["away_team"], "at", game["home_team"], status)
```

This checks bookmaker keys only. A listed book can still lack a team price or market timestamp. Match by game ID when comparing files. The browser puts complete comparisons first, while the download keeps the original order.

</details>

Need to check a specific game? [Get a free key and start an NBA moneyline project](https://parlay-api.com/signup?next=%2Fplayground%3Fsport%3Dbasketball_nba%26markets%3Dh2h%23project&utm_source=python_sdk&utm_medium=readme&utm_campaign=python_two_books&utm_content=fixture_nba_project). Review [access and request costs](https://parlay-api.com/pricing) before a keyed request. The CSV example below works without an account.

## Does a two-book price gap survive rounding?

Try a fictional NBA arbitrage check from the repository root. Both teams are +110 at different books. There's one extra cent to place.

```sh
python examples/arb_finder.py --example --bankroll 100.01
```

Two amounts of 50.01 would spend 100.02. Instead the example splits **50.00 / 50.01**. If the first team wins, the gross return is 105.00. If the second wins, it's 105.02 after dropping fractions of a cent. The lower net is **4.99** before fees. [Change a price in the notebook](https://github.com/JacobiusMakes/parlay-api-python/blob/main/examples/price-pair.ipynb) and see what happens to the gap.

For one account request, set `PARLAY_API_KEY` privately and run `python examples/arb_finder.py basketball_nba --bankroll 100.01`. The example fetches one US moneyline board and compares the books in Python. It doesn't check simultaneous availability, limits, fees or settlement rules. Both sides must have identical terms and exactly one winner. An empty result can also mean there were no eligible pairs.

**What would repeated checks cost?** One US moneyline request [costs one credit](https://parlay-api.com/limits) regardless of how many pairs you compare locally. For three hours on 24 nights in a month, excluding retries and other calls:

- Every five minutes · 36 checks a night × 24 = **864 credits**. [Free includes 1,000 credits](https://parlay-api.com/signup?utm_source=python_sdk&utm_medium=readme&utm_campaign=two_book_cents&utm_content=five_minutes).
- Every minute · 180 checks a night × 24 = **4,320 credits**. [Starter includes 20,000 credits for $5 a month](https://parlay-api.com/signup?tier=starter&billing_interval=month&utm_source=python_sdk&utm_medium=readme&utm_campaign=two_book_cents&utm_content=one_minute).

The script runs once. Polling more often can still miss changes between checks. [Compare plans](https://parlay-api.com/pricing) or [review your current account](https://parlay-api.com/dashboard/billing).

## Get your first CSV without a key

To try the comparison before installing Python, [open the basketball quickstart in Colab](https://colab.research.google.com/github/JacobiusMakes/parlayapi-notebooks/blob/main/01-quickstart.ipynb) and choose **Run all**. Two fictional bookmakers quote the Comets and Owls. The notebook shows which book offers the higher payout for each team. The default exercise makes no API calls.

En español, [prueba el ejemplo de cuotas de la NBA en Colab](https://colab.research.google.com/github/JacobiusMakes/parlayapi-notebooks/blob/main/primera-consulta-nba.ipynb) para convertir dos precios ficticios en una tabla de pandas. Si trabajas con fútbol, [evalúa un pronóstico 1X2 en los 380 partidos de La Liga 2024/25](https://jacobiusmakes.github.io/parlayapi-notebooks/es/laliga-1x2/).

Install the 0.3.7 wheel for Python 3.9 or later, then make one public NBA request.
The CSV keeps the source's fractional-second precision in the bookmaker and market
update columns. Missing or invalid clocks leave the corresponding cell empty.

```bash
python -m pip install https://github.com/JacobiusMakes/parlay-api-python/releases/download/v0.3.7/parlay_api-0.3.7-py3-none-any.whl
python -m parlay_api --sport basketball_nba > odds.csv
```

Open `odds.csv` and look for an event, bookmaker, outcome and price. A header
alone means there were no usable rows in this response. You can also
[inspect the NBA demo in your browser](https://parlay-api.com/v1/try/basketball_nba/odds).

[How many games have two books with both team prices?](https://github.com/JacobiusMakes/parlay-api-python/tree/main/examples/nba-csv-report). Open your NBA CSV in [report kit 1.3](https://github.com/JacobiusMakes/parlay-api-python/releases/download/nba-csv-report-v1.3/nba-csv-report.zip). See missing sides and market times, then compare four hours of checks a night with six. The kit includes a fictional report you can open immediately. [Record the receipt time with your next NBA preview](https://github.com/JacobiusMakes/parlay-api-python/blob/main/examples/nba-csv-report/README.md#record-a-board-for-a-deadline-replay) to compare two books at a deadline. The downloadable recorder also saves an HTML report and keeps earlier captures.

For a DataFrame, [watch the five-minute Python walkthrough](https://www.youtube.com/watch?v=y-OUqORA8wo)
or [open the notebook and transcript](https://jacobiusmakes.github.io/parlayapi-notebooks/first-request/).
The lesson starts with two fictional outcomes and shows how to keep each
returned price with its event, bookmaker and observation time when available.

To try the available boards in sequence, use the sample finder:

```bash
python -m parlay_api --find-example > odds.csv
```

It checks NBA, MLB and NHL in order and moves on only when the previous
board returned zero events. It stops on a nonempty board or an error, including
a rate limit. Diagnostics go to stderr and the CSV goes to stdout. With no
arguments the 0.3.7 CLI makes one NBA request. Both demo modes ignore any API
key in the environment. When the CSV has usable prices, the link in the terminal
opens free signup with the selected sport and moneyline market. It carries no
prices or credentials. The program never opens the link or schedules another run.

When your example has the fields you need, [create an account for your own API key](https://parlay-api.com/signup?utm_source=python_sdk&utm_medium=quickstart&utm_campaign=first_csv). Already signed up? [Switch from demo moneylines to NBA spreads](#continue-with-your-own-account).

The demo returns at most the first five US moneyline events, with a shared limit
of 60 requests per hour per IP. Supported demo sports are `baseball_mlb`,
`basketball_nba`, `americanfootball_nfl`, `icehockey_nhl`, `soccer_epl` and
`mma_mixed_martial_arts`. The demo has no market, bookmaker or live filter.
Availability varies by sport, event and source; a sample does not establish full
coverage. An empty response produces a CSV header and a diagnostic.

CSV preserves source prices and source timestamps. Ambiguous duplicate groups
and invalid outcomes are excluded with diagnostics on stderr. Missing timestamps
stay empty; timestamps are not freshness guarantees. The starter makes no
rankings or profit claims, and has no automatic retries, polling or key storage.

If your first request fails, [prepare a private support report](https://github.com/JacobiusMakes/parlay-api-python/tree/main/examples/support-report) from the HTTP status, route and optional request ID. The example runs offline.

### Serve a private FastAPI snapshot

[Run the FastAPI coverage starter](https://github.com/JacobiusMakes/parlay-api-python/tree/main/examples/fastapi-coverage) to read game and
source counts from a local endpoint. Start with fictional NBA data, then use
your server-side key for a single coverage snapshot. Refreshing the local
endpoint reuses that snapshot.

## Check which Python package is installed

The distribution name for pip is `parlay-api`. In Python, import `parlay_api`.
Use the same interpreter for installation and for the command below:

```bash
python -c "from importlib.metadata import version; print(version('parlay-api'))"
python -m parlay_api --help
```

The wheel linked above reports `0.3.7`. Compare that value with the version
in your environment and the [current PyPI listing](https://pypi.org/project/parlay-api/).
Both verification commands run locally. If a deadline matters to your report,
keep the time you received the response alongside the source clock.

## Backtest forecasts against the 2024 NBA Finals

Boston lost Game 4 by 38. How much better would a forecast look if you let the model revise it the next morning? [Read the worked example](https://github.com/JacobiusMakes/parlay-api-python/blob/main/examples/finals-forecast.ipynb) or [change a forecast in browser Python](https://jupyter.org/try-jupyter/lab/index.html?fromURL=https%3A%2F%2Fraw.githubusercontent.com%2FJacobiusMakes%2Fparlay-api-python%2Fmain%2Fexamples%2Ffinals-forecast.ipynb). The notebook uses official final scores and fictional probabilities. It runs without an API key.

## NFL receiving yards projections and game totals

A receiver projected for 68 yards finishes with 53. Meanwhile, the game's total moved from 44.5 to 47. Did forecasts miss by more when the total moved at least two points?

[Run the six-game Python notebook](https://github.com/JacobiusMakes/parlay-api-python/blob/main/examples/nfl-projection-error.ipynb) or [edit the cutoff in Colab](https://colab.research.google.com/github/JacobiusMakes/parlay-api-python/blob/main/examples/nfl-projection-error.ipynb). Compare signed and absolute errors for rising, falling and unchanged totals. The example uses fictional games and runs without a key.

Collecting once a day? Compare two consecutive days before kickoff. If you have only one snapshot per game, use the forecast-only cell to score your projections with just a game ID, forecast and final yardage.

**Was 46.5 really flat?** [Move the two-minute jump in Colab](https://colab.research.google.com/github/JacobiusMakes/parlay-api-python/blob/main/examples/nfl-projection-error.ipynb#scrollTo=nfl-window-replay).
A check every 15 minutes misses the trip to 49 and back. A minute-by-minute first hour catches it at minute 36 and misses it at minute 96.

For four eight-hour Sundays, budget one US NFL totals request per check:

- Every 15 minutes uses 128 credits. Check every minute for the first hour instead, then every 15 minutes, and the total is 352 credits. [Free includes 1,000 monthly credits](https://parlay-api.com/signup?utm_source=python_sdk&utm_medium=readme&utm_campaign=nfl_window_replay&utm_content=first_hour).
- Every minute for all eight hours uses 1,920 credits. [Starter includes 20,000 credits for $5 a month](https://parlay-api.com/signup?tier=starter&billing_interval=month&utm_source=python_sdk&utm_medium=readme&utm_campaign=nfl_window_replay&utm_content=full_window).

Allow for retries and other calls. [Compare plans](https://parlay-api.com/pricing) or [review existing usage](https://parlay-api.com/dashboard/billing).

## Compare an existing odds integration

Moving from The Odds API? Start with the market your code consumes.

[Run the local migration check](https://github.com/JacobiusMakes/parlay-api-python/tree/main/examples/odds-migration) against two saved NBA
moneyline responses. It checks the request filters, event identity, bookmaker,
outcome prices and timestamps your application requires. The fictional example
runs with Python alone. Try an empty board or an HTTP 403 to see which check fails.

For full-game spreads and totals, [try a five-point finish](https://jacobiusmakes.github.io/parlayapi-collections/same-line/).
Both fictional feeds quote 1.91. Austin covers -4.5 and misses -5.5.
The browser checker reads two NBA response arrays with decimal prices.
The Python example above reads a single packet with American moneylines.

**Which feed costs less per usable quote?** [Replay five deadlines in Python](https://github.com/JacobiusMakes/parlay-api-python/tree/main/examples/odds-migration#compare-cost-at-five-deadlines).
In this fictional example a $20 feed costs more per usable check than a $30 feed.
Change the age limit from 60 to 120 seconds and the result reverses. No key needed.

### Did the archive honor your cutoff?

Your NBA model makes a decision at 19:30 UTC. The archive returns HTTP 200.
Can the backtest use those rows? Check the response headers before importing a price.

[Download the standalone Python check](https://raw.githubusercontent.com/JacobiusMakes/parlay-api-python/main/examples/odds-migration/archive_check.py)
and run it in the download folder with Python 3.9 or later. The default replay
uses fictional data and sends nothing, even if you have a key.

```sh
python3 archive_check.py
```

- **hourly** — The 18:00–19:00 UTC window ended 30 minutes before the decision.
- **game_day** — The server ignored the time. A closing price could include later news.
- **too_old** — The window ended at 18:00. This example sets a one-hour age limit.

Only the first response passes this timing check. This example treats any
other snapshot interval as unknown. You still need to match
the event, book, market and outcome and check the price itself. A retrospective
snapshot cannot prove the quote reached your app before the decision.

**How far back do you need to look?** A single historical NBA moneyline request
has a 10-credit budget at each depth. The plan also limits how far back you can ask.

- Yesterday fits [Free, 48 hours](https://parlay-api.com/signup?utm_source=python_sdk&utm_medium=readme&utm_campaign=nba_archive_cutoff&utm_content=day_1).
- Five days ago fits [Starter, 7 days at $5/month](https://parlay-api.com/signup?tier=starter&billing_interval=month&utm_source=python_sdk&utm_medium=readme&utm_campaign=nba_archive_cutoff&utm_content=day_5).
- Three weeks ago fits [Pro, 30 days at $20/month](https://parlay-api.com/signup?tier=pro&billing_interval=month&utm_source=python_sdk&utm_medium=readme&utm_campaign=nba_archive_cutoff&utm_content=day_21).

[Check archive coverage](https://parlay-api.com/historical-coverage) and
[plan limits](https://parlay-api.com/pricing). A date range can have gaps.
If you have a key, [check your usage](https://parlay-api.com/dashboard/billing)
and configure `PARLAY_API_KEY` privately. For **one metered check**, run
`python3 archive_check.py --request 1`. Replace 1 with 5 or 21 to change the days
back. The script calls the v1 historical odds route once and prints timing,
event count when available and the reported charge. A missing charge is unknown.
Even a response you discard can cost credits. The command exits unsuccessfully
on an empty board or a failed check and never retries.

## Plan a request schedule before polling

**Eight games can use 1,024 credits in 16 passes** at four billable markets
and two regions per game. [Run a daily limit in Python](examples/event-budget/)
to see a seven-day plan stop a third pass before it sends anything. The
offline example remembers how many passes you used across restarts.

Use the free [API workload planner](https://parlay-api.com/tools/api-workload?utm_source=github&utm_medium=sdk_readme&utm_campaign=parlay-api-python)
to write down your active window, refresh interval, separately polled sports,
requests per refresh and active days. Include every required endpoint and page.
The planner needs no account or key and does not make API requests.

Leave credit cost unknown until you verify the unit cost for your exact request
shape in the current documentation. The estimate uses your assumptions; it does
not establish live coverage, entitlement or the freshness of returned records.

For several request shapes with different or unknown unit costs, use the
[offline request-budget kit](https://github.com/JacobiusMakes/parlayapi-notebooks/tree/main/labs/request-budget).
It includes a CSV template, exact JSON export and a self-contained notebook.
Unpriced work keeps the total credit estimate unknown.

### REST polling or an odds stream?

Suppose the home moneyline stays at −115 except for eight seconds at +105.
Check once every 15 seconds. Starting four seconds later changes what you see,
even though both schedules make four calls. Try this fictional minute in plain Python.

```python
def price_at(second):
    return 105 if 19 <= second < 27 else -115

for start in (0, 4):
    print([(t, price_at(t)) for t in range(start, 60, 15)])
```

| First check | Check times in seconds | Home prices |
| --- | --- | --- |
| 0 s | 0, 15, 30, 45 | −115, −115, −115, −115 |
| 4 s | 4, 19, 34, 49 | −115, +105, −115, −115 |

[Move the checks on a timeline](https://jacobiusmakes.github.io/parlayapi-collections/odds-stream-timing/#polling)
and try five-second checks. They use three times as many calls in this minute.
These are ideal snapshots. Actual results depend on publication and delivery.

If you need updates between checks, compare the
[free WebSocket replay](https://github.com/JacobiusMakes/parlay-api-python/tree/main/examples/websocket-replay)
with the [Python SSE timer](https://jacobiusmakes.github.io/parlayapi-collections/odds-stream-timing/#run).
Both have offline examples. Actual odds streaming requires
[Business or higher](https://jacobiusmakes.github.io/parlayapi-collections/odds-stream-timing/#access).
Test the market and book you need before choosing a plan.

[Why did my odds WebSocket close?](https://github.com/JacobiusMakes/parlay-api-python/tree/main/examples/websocket-replay#why-did-my-odds-websocket-close)
Run the offline close-code example, then compare the cost of a five-minute
scoreboard, a 15-second scoreboard and an odds stream.

## Continue with your own account

The demo gives you moneylines. For a first account request, try **pregame NBA
spreads**. This example requests one market in one US region, once. Budget one
credit even if the response has no prices. Check [current plan limits](https://parlay-api.com/pricing)
before running it.

[Create an account for the NBA export](https://parlay-api.com/signup?utm_source=python_sdk&utm_medium=readme&utm_campaign=nba_first_export&utm_content=account_spreads)
or use your existing key. Keep this tab open. Save your key privately when it
appears, then return here. With the [Python starter installed](#get-your-first-csv-without-a-key),
paste this whole block into an interactive Bash or Zsh terminal in a private folder.
Paste your key only at the `ParlayAPI key (hidden):` prompt, never at a shell prompt.
Press Enter once. The key stays invisible as you type.

```bash
(
  set +x
  umask 077
  set -C
  if [[ ! -t 0 ]] || ! command -v python >/dev/null; then
    echo "Open a terminal with Python installed as python." >&2
    exit 1
  fi
  if [[ -e nba-spreads.csv || -L nba-spreads.csv ]]; then
    echo "Keep your existing CSV. Choose another folder." >&2
    exit 1
  fi
  printf "ParlayAPI key (hidden): " >&2
  IFS= read -rs key || exit 1
  printf "\n" >&2
  if [[ -z "$key" || "$key" == *[[:space:]]* ]]; then
    echo "Enter one key without spaces." >&2
    exit 1
  fi
  board=$(PARLAY_API_KEY="$key" python -m parlay_api --full \
    --sport basketball_nba --markets spreads --no-include-live) || exit 1
  printf '%s\n' "$board" > nba-spreads.csv
)
```

After a successful export, open `nba-spreads.csv` locally. Match two rows by
`event_id` and `bookmaker_key`.
For example, a team at −3.5 should have an opponent at +3.5. Read the price
beside each team separately. The prompt leaves your shell’s saved key unchanged.
The command checks for an existing file before requesting odds.

A header alone means the starter found no usable rows. Check its diagnostic
before spending another credit. If the request failed, [look up the status](https://github.com/JacobiusMakes/parlay-api-python/tree/main/examples/first-response)
and check usage before trying again. A timeout can still consume credits.

Without `--full` the starter uses the demo even if a key is set. Omitting
`--sport` selects NBA in the repository version and the 0.3.7 wheel. The 0.3.6
wheel defaults to MLB. Full mode defaults to `include_live=true` and accepts
`h2h`, `spreads` and `totals` for the same six sports as the demo. Additional
markets can increase the cost.

Use the [Odds workspace](https://parlay-api.com/playground#project) to configure
a request and estimate refresh credits. Current plans, allowances and rate
limits are at [parlay-api.com/pricing](https://parlay-api.com/pricing). Choose
capacity for your intended requests and refresh schedule; this starter does not
start a scheduled job.

## Use the Python client in your project

The library remains available for application code. Pass your key explicitly:

```python
import os
from parlay_api import ParlayAPI

key = os.environ.get("PARLAY_API_KEY", "").strip()
if not key:
    raise SystemExit("Set PARLAY_API_KEY to the key for this account.")
client = ParlayAPI(api_key=key)
events = client.odds("basketball_nba", regions="us", markets="h2h")
if not events:
    print("No events returned for this request.")
else:
    for event in events:
        print(event.get("id"), event.get("home_team"), event.get("away_team"))
```

`ParlayAPI()` with no argument reads `PARLAY_API_KEY`, then the older
`PARLAYAPI_KEY`. Releases before 0.3.7 read only `PARLAYAPI_KEY`, so with those
pass `api_key=` as above. The command-line starter uses `PARLAY_API_KEY` only.

### Check game-line coverage before spending credits

In Python client 0.3.7, `odds_coverage` makes one
authenticated, zero-credit request. For example, to check recent EPL moneylines
for bet365 and Caesars:

```python
import os
from parlay_api import ParlayAPI

key = os.environ.get("PARLAY_API_KEY", "").strip()
if not key:
    raise SystemExit("Set PARLAY_API_KEY to the key for this account.")
client = ParlayAPI(api_key=key)
filters = {"bookmakers": ["bet365", "caesars"], "markets": "h2h"}
report = client.odds_coverage("soccer_epl", **filters, fresh_within_seconds=900)
rows = {row["source"]: row for row in report["sources"]}
for book in filters["bookmakers"]:
    row = rows.get(book)
    if row and row["markets_with_h2h"] > 0:
        print(book, row["games_covered"], "games, latest age in seconds:", row["latest_age_seconds"])
    else:
        print(book, "no moneyline counted for this request")
```

Use each requested book's `markets_with_h2h` and `games_covered` to decide
whether to make a separate, metered `client.odds("soccer_epl", **filters)` call
for actual prices. Either book may be absent. A book with `games_covered == 0`
can still have games outside the requested window. The default is pregame.
Use `live=True` for the in-play board or `include_live=True` for both.

The freshness cutoff accepts 60 to 86,400 seconds and applies to each book's
`last_update`. The most recent age can include a verification of an unchanged
price. `total_games_covered` counts distinct events on the board before the
per-book freshness cutoff. The response includes the server's `as_of` time.

[Read a final football score by event ID](https://github.com/JacobiusMakes/parlay-api-python/tree/main/examples/final-score). Run the saved Portugal–U.S. 0–0 example locally, then try a pending match. The reader preserves zero and matches each score to the named team even when the away score arrives first.

The client includes sports, odds, events, scores, historical odds, player props,
futures, usage and other endpoint methods. Check [current API documentation](https://parlay-api.com/docs)
for parameters, plan requirements and coverage. If migrating from another API,
verify your actual request and response handling against
[the migration guide](https://parlay-api.com/migrate-from-the-odds-api); endpoint similarities do
not establish identical coverage or behavior.

```python
from parlay_api import InvalidAPIKeyError, ParlayAPIError, RateLimitedError

try:
    events = client.odds("basketball_nba", markets="h2h")
except InvalidAPIKeyError:
    print("Check the API key for this account.")
except RateLimitedError:
    print("Rate limit reached; review the request schedule.")
except ParlayAPIError as error:
    print(type(error).__name__)
```

[Diagnose six first-response outcomes](https://github.com/JacobiusMakes/parlay-api-python/tree/main/examples/first-response), including a credit shortfall, a plan lookback, an empty selection and a stale market timestamp.

Practice choosing a next check with the
[offline first-response rehearsal](https://github.com/JacobiusMakes/parlayapi-notebooks/tree/main/labs/response-triage).
Its twelve invented cases distinguish authentication, access, rate-limit and
transport outcomes, with explicit attempt and wait budgets. The Python command
runs without keys or API requests.

After a successful SDK request, `client.last_quota` contains the returned usage
headers. Header fields may be `None` when the service does not provide them.
Read it immediately after success. A failed request can leave the previous
response’s values in place. [Estimate how much of tonight’s schedule fits](https://github.com/JacobiusMakes/parlay-api-python/tree/main/examples/first-response#how-many-nba-checks-are-left)
before restarting a polling loop.

Practice a disconnect, duplicate update and reconnect using the [offline WebSocket replay](https://github.com/JacobiusMakes/parlay-api-python/tree/main/examples/websocket-replay).
It runs with Python alone and includes a fictional price trace.

With the wheel above installed, add the WebSocket dependency with `python -m pip install "websockets>=11.0"`.
WebSocket access is Business tier and up; see the current docs before connecting.

### Request delayed Pinnacle game lines

To request delayed pregame NBA moneylines, pass `pinnacle_delayed` as the
**only** bookmaker. This is an authenticated REST odds request and normal odds
credit charges apply.

```python
import os
from parlay_api import ParlayAPI

key = os.environ.get("PARLAY_API_KEY", "").strip()
if not key:
    raise SystemExit("Set PARLAY_API_KEY to the key for this account.")
client = ParlayAPI(api_key=key)
events = client.odds("basketball_nba", markets="h2h", bookmakers="pinnacle_delayed")
print("Events returned:", len(events))
```

Prices are usually 1 to 16 minutes old. The service excludes prices older than
25 minutes, so the board can be empty. This delayed feed covers pregame REST
game lines only. The standard live Pinnacle feed is unavailable.
[Current Pinnacle coverage disclosure](https://parlay-api.com/v1/pinnacle-coverage)

## Existing examples

[Compare a +120 quote with a +105 close in the worked Python notebook](https://nbviewer.org/github/JacobiusMakes/betting-model-starter/blob/main/worked/closing-prices-worked.ipynb). Read the calculated price difference, then inspect how simulated books priced the same game at the close. The tables and chart open in your browser.

[Load a historical closing-lines CSV into SQLite](https://github.com/JacobiusMakes/parlay-api-python/tree/main/examples/historical-export). Start with three fictional rows, run the missing-price query, then import a saved export into a new private database. No API request is needed for the workshop.

The installed command and the standalone
[odds_workspace.py download](https://raw.githubusercontent.com/JacobiusMakes/parlay-api-python/main/examples/odds_workspace.py)
use the same source file. With no package installation, download that file and
run `python3 odds_workspace.py`; the same flags apply. See
[the source](https://github.com/JacobiusMakes/parlay-api-python/blob/main/examples/odds_workspace.py).

The repository also contains:

- [Langflow odds sample audit](https://github.com/JacobiusMakes/parlay-api-python/tree/main/examples/langflow): a native-tested visual workflow using a fictional fixture, with no API or model key required.
- [Bruno private-research collection](https://github.com/JacobiusMakes/parlay-api-python/tree/main/examples/bruno): keyless discovery and individually enabled requests using your own key, with a visible sport selector.
- [Compare a complete three-way soccer market in Python](https://github.com/JacobiusMakes/parlayapi-betting-agent-starter#four-books-three-complete-markets). Run the fictional match with no key. See why a missing draw price changes which books contribute to a consensus.
- [Compare player props from the same game](https://github.com/JacobiusMakes/parlay-api-python/blob/main/examples/ev_scanner.py). From a checkout with the SDK installed, run `python examples/ev_scanner.py --example`. Two fictional games have the same player and 19.5-point line. See why Friday’s +120 quote can be compared with Friday’s reference and Sunday’s +150 must be left out. The example runs offline.
- [Compare two fictional basketball quotes](https://github.com/JacobiusMakes/parlay-api-python/blob/main/examples/arb_finder.py) with `python examples/arb_finder.py --example --bankroll 100` from a checkout with the SDK installed. Two +110 prices leave a 4.76-point gap in implied probability and a modeled net of 5.00 units on 100. [Change one price in a browser Python notebook](https://jupyter.org/try-jupyter/lab/index.html?fromURL=https%3A%2F%2Fraw.githubusercontent.com%2FJacobiusMakes%2Fparlay-api-python%2Fmain%2Fexamples%2Fprice-pair.ipynb) and rerun the calculation.
- [websocket_stream.py](https://github.com/JacobiusMakes/parlay-api-python/blob/main/examples/websocket_stream.py): illustrates consuming a WebSocket stream with your own account.

These additional files are repository examples. Download or clone them separately;
`pip install parlay-api` does not create an `examples` directory.

## Is your model better than the closing line?

[closing-line-value](https://github.com/JacobiusMakes/closing-line-value) scores your forecasts against
the no-vig closing price with Brier and log loss. It is one Python file, and its examples use
fictional data and need no key.

## License and data use

The software is MIT licensed; see
[LICENSE](https://github.com/JacobiusMakes/parlay-api-python/blob/main/LICENSE).
Installing or sharing this code grants no data distribution rights. API data use
is governed by the [applicable Terms](https://parlay-api.com/terms) and any written
agreement. This starter is intended for personal analysis and does not offer a
shared community feed. These tool defaults do not amend existing customer
agreements. Each person running it should use their own account and key.

## Development and support

From a checkout, run the standalone offline tests with
`python -m unittest discover -s examples -p 'test_odds_workspace.py'`.
After installing a built wheel into a clean environment, run
`python /absolute/path/to/tests/test_installed_package.py` from outside the
checkout to verify the installed entry point and replay the same fixture tests.
All test requests are mocked.

Report bugs at [GitHub issues](https://github.com/JacobiusMakes/parlay-api-python/issues)
or [contact Support privately](https://parlay-api.com/support).
