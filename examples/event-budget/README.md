# How to cap daily sports odds API calls in Python

Following eight games? Checking each game separately 16 times costs **1,024 credits**
if each request has four billable markets and two regions. That can use up a
1,000-credit balance before the second day.

[Download event_cap.py](https://raw.githubusercontent.com/JacobiusMakes/parlay-api-python/main/examples/event-budget/event_cap.py)
and run the offline demo. It needs Python 3.9+ with SQLite. No API key or extra packages.

```sh
python3 event_cap.py demo
```

The demo budgets for seven days, sets aside 104 of the 1,000 credits and runs
two simulated passes of eight games. The third pass stops **before game one**.

| One pass per game list | Estimate |
| --- | ---: |
| 4 billable markets × 2 regions | 8 credits per game |
| 8 games × 8 credits | 64 credits per pass |
| 2 passes each day | 128 credits per day |
| 7 days | 896 credits total |

This example is for **single-event odds** at
`/v1/sports/{sport_key}/events/{event_id}/odds`. A sport-wide odds request,
a player props page and a historical query have different costs. For NBA
player points, [check the coverage first](../nba-player-points/).

## Use your own numbers

1. Check [current usage](https://parlay-api.com/dashboard) and the
   [cost for your request](https://parlay-api.com/docs#credits).
   [Get a free key](https://parlay-api.com/signup?utm_source=github&utm_medium=python_example&utm_campaign=event_pass_limit) if you need one for your own requests.
2. Open the [single-event calculator](https://jacobiusmakes.github.io/parlayapi-sheets/nba-props-budget/#event-odds).
   Enter the credit balance, games, billable markets and regions per game,
   desired passes, days and credits to leave for other work. Download the daily limits CSV.
3. Put the CSV beside the script. Start the counter once in a private folder.

```sh
python3 event_cap.py start event-odds-daily-limits.csv week.db
python3 event_cap.py status week.db
```

Day one is **today in UTC**. Each CSV row covers one consecutive UTC date.
An unused pass expires at midnight UTC. The file keeps the same count across
restarts and local jobs that share it. Keep using the same file. Creating a
different file gives that job an independent allowance.

## Wrap one pass of your own job

Save the following example as `run.py` in the same folder. Use a plan for
eight games, four billable markets and two regions to try these fictional identifiers.

```python
from event_cap import StopPass, run_pass

def check_game(event_id, markets, regions):
    print("Would request", event_id, markets, regions)

games = [f"game-{i}" for i in range(8)]
try:
    run_pass("week.db", games, ["a", "b", "c", "d"], ["x", "y"], check_game)
except StopPass as reason:
    raise SystemExit(str(reason))
```

Run `python3 run.py` once and check `python3 event_cap.py status week.db`.
The example only prints the calls. **It consumes a local pass**, so use a
practice file while testing. Check the counter again tomorrow.

For a real job, supply your actual event IDs, billable market keys and region
keys. Replace the print with **one** call to your existing client per event.
Disable automatic retries. Raise on errors, including HTTP 429. The wrapper
checks the number of games, markets and regions against your plan. It cannot
verify which keys are supported, inspect your client's requests or stop other apps.

The script records the entire pass locally before the first call. If a call
fails, the remaining games stop and the reservation stays used. Check the
actual dashboard balance before your next pass. Never bypass a stop, missing
file or database error by sending the requests anyway. This local counter
does not reserve credits on your account or schedule any requests.
