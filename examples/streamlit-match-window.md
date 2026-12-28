# How many credits will a Streamlit odds dashboard use?

A Raspberry Pi tracking ten Serie A matches can spend **480 credits in four hours**. It can also spend 480 tracking just one. What matters is how often the server asks for the board.

In [peppe8o’s Raspberry Pi walkthrough](https://peppe8o.com/betting-odds-raspberry-pi-odds-api/), the downloadable dashboard requests Serie A match odds for Europe. The Streamlit fragment runs on a 30-second interval. Its cached function uses a time bucket as well as a 30-second lifetime. That matters when you count the calls.

## Try your own match window

Run this in Python 3 without a key. It calculates a schedule offline. It makes no requests and starts no timer.

```python
from math import ceil

def monthly(minutes, days, seconds, boards=1):
    # One opening request, then checks strictly before each window ends.
    # One market, one region and one independent request per board.
    return ceil(minutes * 60 / seconds) * days * boards

for label, minutes, days, seconds in [
    ("Match evenings", 240, 20, 30),
    ("Every day", 1440, 30, 30),
    ("Slower evenings", 240, 20, 300),
]:
    print(label, f"{monthly(minutes, days, seconds):,}", "credits")
```

| One league | Scheduled checks per month | Smallest plan by credit allowance |
| --- | ---: | --- |
| Four hours on 20 evenings, every 30 seconds | 9,600 | [Starter monthly](https://parlay-api.com/signup?tier=starter&billing_interval=month&utm_source=github&utm_medium=python_guide&utm_campaign=pi_match_window&utm_content=evenings) |
| All day for 30 days, every 30 seconds | 86,400 | [Pro monthly](https://parlay-api.com/signup?tier=pro&billing_interval=month&utm_source=github&utm_medium=python_guide&utm_campaign=pi_match_window&utm_content=continuous) |
| Four hours on 20 evenings, every five minutes | 960 | [Free](https://parlay-api.com/signup?utm_source=github&utm_medium=python_guide&utm_campaign=pi_match_window&utm_content=five_minutes) |

The middle row assumes a process actually requests data around the clock. Streamlit [runs the fragment on a timer while a session is active](https://docs.streamlit.io/develop/api-reference/execution-flow/st.fragment). A Pi can be powered on with no active dashboard session. Over a 31-day month the same continuous schedule would use 89,280 credits.

## What if I add other leagues?

Set `boards=2` for separate Serie A and La Liga calls. At the evening pace that makes **19,200 credits**. Starter has 20,000, leaving 800 for other requests. Adding a third independently fetched league takes the estimate to 28,800. [Compare current monthly plans](https://parlay-api.com/pricing).

For this standard odds request, one market (`h2h`) in one region (`eu`) costs one credit. Home, draw and away are three outcomes in that market. Keep all three together when you [check a soccer price in Spanish](https://parlay-api.com/tools/cuotas-futbol-1x2?utm_source=github&utm_medium=python_guide&utm_campaign=pi_football_es) or [work through the example in Brazilian Portuguese](https://parlay-api.com/tools/odds-futebol-1x2?utm_source=github&utm_medium=python_guide&utm_campaign=pi_football_br). Those exercises use a Premier League sample. [Check the request cost](https://parlay-api.com/v1/meta/credit-costs) again if you change the markets, regions or bookmaker filter.

## Check the bill against one session

Count HTTP calls inside the cached function. A screen redraw can reuse the result, and a restart can trigger an extra request. The dashboard clock alone cannot tell you how old the bookmaker’s price is.

For an existing successful call in the current Python client, read the quota immediately after the request inside the cached function. If your function ends with `return client.odds(...)`, change that line to `events = client.odds(...)` with the same arguments. Insert the following lines at the same indentation, then finish with `return events`. This keeps a single request.

```python
quota = client.last_quota
cost = quota.requests_last if quota is not None else None
print("Credits for this response", cost if cost is not None else "unknown")
```

Compare the sum with account usage for the same time window. Keep missing costs unknown and include retries and other jobs on the account. [Review account usage](https://parlay-api.com/dashboard) before leaving the dashboard running. Check coverage for the matches you need separately from the plan’s credit allowance.
