# NHL odds in Python • Why do two teams add up to 105.91%?

Anaheim at −250 implies 71.43%. Colorado at +190 implies 34.48%. Those were the FanDuel prices in a ParlayAPI sample on 28 December 2026 at 03:13 UTC. Feed both numbers directly into a hockey model and you’ve assigned an extra 5.91 percentage points to the game.

One way to account for the margin is to divide each implied probability by their sum. That gives **67.44% for the Ducks and 32.56% for the Avalanche**. It's a proportional estimate of how the market priced the teams.

## Try another matchup

Paste this into Python 3.9 or later. One public request returns up to five games without a key. Each block shows the event ID, source and market update time (? if missing). Each team gets its American odds, decimal odds and adjusted probability.

```python
import json
from urllib.request import urlopen

sport = "icehockey_nhl"
with urlopen(f"https://parlay-api.com/v1/try/{sport}/odds", timeout=10) as r:
    board = json.load(r)
if board.get("sport_key") != sport or not isinstance(board.get("events"), list):
    raise ValueError("sport / events")

rows = 0
for game in board["events"]:
    home, away = game["home_team"], game["away_team"]
    names = [home, away]
    for book in game["bookmakers"]:
        for m in book["markets"]:
            if m.get("key") != "h2h":
                continue
            prices = m["outcomes"]
            odds = {o["name"]: o["price"] for o in prices}
            if len(prices) != len(names) or set(odds) != set(names):
                continue
            if any(type(x) != int or abs(x) < 100 for x in odds.values()):
                continue
            dec = {k: 1 + (x / 100 if x > 0 else 100 / -x) for k, x in odds.items()}
            total = sum(1 / d for d in dec.values())
            print(game["id"], book["key"], m.get("last_update") or "?")
            for k in names:
                print(f"  {k}  {odds[k]:+d}  {dec[k]:.3f}  {1 / dec[k] / total:.2%}")
            rows += 1
print("Complete markets", rows)
```

Zero complete markets can mean missing sides. Check overtime and shootout rules before comparing sources. A quote in the sample doesn't establish availability in your province.

## Budget for game nights

One standard odds market in one region costs one credit per request. Four hours a night over 20 nights means 960 credits at five-minute intervals or 4,800 at one-minute intervals. Budget separately for retries and extra requests.

[Start free with 1,000 monthly credits](https://parlay-api.com/signup?utm_source=python_sdk&utm_medium=example&utm_campaign=nhl_ca_en&utm_content=free) · [Choose Starter for 20,000 monthly credits](https://parlay-api.com/signup?tier=starter&billing_interval=month&utm_source=python_sdk&utm_medium=example&utm_campaign=nhl_ca_en&utm_content=starter) · [Compare plans](https://parlay-api.com/pricing)
