# Testing an OpticOdds alternative in Python

Would your NBA scoreboard show the right team at the right price if you switched feeds?
In this example the first OpticOdds row is the **away** team and the first ParlayAPI
outcome is the **home** team. Joining the two arrays by position puts **+105** on
the Owls. The Owls price in that same file is **-120**.

Run the [two saved responses](demo.json) through [the Python checker](check.py)
from the repository root. Python 3.9+ is enough. It uses no network, key or credits.

```sh
python3 examples/odds-migration/opticodds/check.py
```

| Team in the fictional game | OpticOdds selection | ParlayAPI market |
|---|---|---|
| Harbor Owls (home) | -120 at 00:56:07.250 UTC | -125 at 00:56:12 UTC |
| Valley Comets (away) | +105 at 00:56:04 UTC | +110 at 00:56:12 UTC |

These prices and teams are invented. A selection time and a market time describe
different records. Their difference cannot tell you which feed arrived faster.
For that, record each arrival on the same clock and compare the same change.

## Map one pregame moneyline

| Match | [OpticOdds fixture odds](https://developer.opticodds.com/reference/get_fixtures-odds) | [ParlayAPI sport odds](https://parlay-api.com/docs) |
|---|---|---|
| Game | Find the fixture in `data` by `id` | Find the event in the response array by its own `id` |
| Identity | `league.id`, `start_date`, home and away display names | `sport_key`, `commence_time`, `home_team`, `away_team` |
| Sportsbook | `odds[].sportsbook` | `bookmakers[].key` |
| Market | `market_id=moneyline`, main line | `markets[].key=h2h` |
| Side and price | `selection`, `price` | `outcomes[].name`, `price` |
| Time | Selection `timestamp` in Unix seconds | Market `last_update` with a time zone |

To check your own files, save a private copy of `demo.json` outside this repository.
Use two successful HTTP 200 responses for the same full-game, pregame NBA market
with American odds and matching overtime rules. Check the sportsbook and jurisdiction
yourself. The four IDs and names in `mapping` are your crosswalk. The checker trusts
those choices and requires exact team labels. Use only data you can access.

1. Put the OpticOdds v3 `/fixtures/odds` response object in `opticodds`.
2. Put the ParlayAPI `/v1/sports/basketball_nba/odds?regions=us&markets=h2h&oddsFormat=american` response array in `parlayapi`. The public preview uses a different wrapper.
3. Omit credentials, headers and private URLs. Pass the local file path as the only argument.

```sh
python3 examples/odds-migration/opticodds/check.py /path/to/private-copy.json
```

Try removing the away outcome. The checker exits with code 2 and prints no prices.
It also stops on ambiguous rows or missing clocks. A match checks the saved fields.
Verify current availability, update cadence and display rights separately.

## Choose a plan for your scoreboard

[Preview up to five games without a key](https://parlay-api.com/try) and check the
books you need. [Review current plans](https://parlay-api.com/pricing) before checkout.

* **One snapshot a minute.** Six hours a night for 30 nights means 10,800 calls.
  At one credit per call for this one league, one region and one market,
  that leaves 9,200 of Starter’s 20,000 monthly credits before retries or other usage.
  [Change the schedule](https://jacobiusmakes.github.io/parlayapi-collections/odds-api-cost/)
  or [choose Starter monthly](https://parlay-api.com/signup?tier=starter&billing_interval=month&utm_source=python_sdk&utm_medium=example&utm_campaign=opticodds_nba&utm_content=starter_monthly).
* **Updates between snapshots.** [Try an eight-second move](https://jacobiusmakes.github.io/parlayapi-collections/odds-stream-timing/#polling).
  [Odds streaming over WebSocket or SSE](https://parlay-api.com/live-odds-api) starts with Business.
  [Choose Business monthly](https://parlay-api.com/signup?tier=business&billing_interval=month&utm_source=python_sdk&utm_medium=example&utm_campaign=opticodds_nba&utm_content=business_monthly).

If 1,000 monthly credits cover your REST use, start free. The monthly links begin
account setup. Review the selected plan and billing interval before confirming payment.
