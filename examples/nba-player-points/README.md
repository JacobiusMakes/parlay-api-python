# NBA player props API in Python

**How do I check for player points without spending my monthly credits?** Use the coverage route first. It takes an account key and uses zero credits. This example never requests a paid page. Game moneylines use a different endpoint.

## 1. Check the budget offline

Save [check.py](check.py) locally. It uses Python 3.9 or newer and the standard library. No account or downloads beyond that file are needed for this step.

```sh
python3 check.py --checks 2 --days 30
```

Two single-page checks each day for 30 days would use **180 credits**. Try the following to see what a request every minute for six hours would cost on just one day.

```sh
python3 check.py --checks 360 --days 1
```

That schedule would use **1,080 credits**, more than the free plan's 1,000 monthly credits. The script calculates the total locally. It never schedules any calls. Use `--pages 2` if each check needs two pages. Count other activity and any billable retries separately.

## 2. Check the market once

[Get a free key](https://parlay-api.com/signup?utm_source=github&utm_medium=python_example&utm_campaign=nba_props_check) if needed. [Set PARLAY_API_KEY privately](https://parlay-api.com/getting-started) in your terminal. Keep it out of source files and chats.

```sh
python3 check.py --coverage
```

This makes **one** authenticated GET, with no redirects or automatic retry. Your schedule options only affect the local estimate.

```text
/v1/sports/basketball_nba/props/coverage?markets=player_points&limit=50
```

The output lists each bookmaker and its reported count of visible rows. A zero can reflect the limit or the current board. Counts can be cached for up to 120 seconds. A positive count cannot establish a specific player, a priced side or what will appear on the next page. An error leaves the result unknown.

## 3. Decide whether to spend three credits

When ready, use [the player props guide](https://parlay-api.com/player-props-api#quickstart) for the separate `/props` request. A successful page costs three credits even if empty. Inspect the player, book, market, side, line and price. To check one sportsbook, apply the same bookmaker filter to coverage and prices. Save the response privately. On a second check, compare only matching selections and distinguish a changed line from a changed price.

[Current plan limits](https://parlay-api.com/pricing) · [Market aliases and row identity](https://parlay-api.com/docs#props-source-contract)
