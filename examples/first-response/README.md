# Six checks after your first odds request

**Installed from PyPI?** Check the package in the same Python environment.

```bash
python -c "from importlib.metadata import version; print(version('parlay-api'))"
```

On **0.3.3**, a nested HTTP 403 can end with `AttributeError` about a missing `lower` method.
An error like that while the SDK handles a 403 means it could not read the reason.
Stop the loop. Check [account usage](https://parlay-api.com/dashboard) privately.
With two credits left, a three-credit props page cannot run. If the balance covers
your request, check access and historical date limits. An upgrade may not fix it.
Version 0.3.3 puts the key in the request URL even when it comes from an
environment variable. Keep transport logs, tracebacks, URLs and raw responses private.
The two updated standalone
[props](../ev_scanner.py) and [moneyline](../arb_finder.py) examples stop after
one failed call. Download the file again for this behavior. It does not change the installed SDK.

Use the HTTP status and service error code to decide what to do with a failed request. For a successful request, inspect the actual selection and its timestamp before using the price. The examples below use invented records. The structured exception handling described here applies to Python SDK versions 0.3.5 through 0.3.7. See the [official GitHub releases](https://github.com/JacobiusMakes/parlay-api-python/releases) for installable wheels.

| What you observe | How to interpret it | Next action |
| --- | --- | --- |
| HTTP 401, `detail.error = UNAUTHORIZED` | Authentication failed. The Python client raises `InvalidAPIKeyError`. | Confirm the intended account key is supplied privately to the client. Keep it out of the URL, logs and support messages. |
| HTTP 403, `detail.error = HISTORICAL_LIMIT` | The chosen date falls outside the plan's historical lookback. The client raises `TierGatedError`. | Check the permitted lookback and whether archive rows exist for your sport and source. If an earlier date is essential, confirm both access and data availability before purchasing. |
| HTTP 403, `detail.error = OUT_OF_USAGE_CREDITS` or `CREDIT_LIMIT_REACHED` | The allowance cannot cover this request. A smaller balance may remain. The client raises `CreditLimitExceededError`. | Stop scheduled paid reads. Check [how many calls fit](#how-many-nba-checks-are-left) and review the reset information your account supplies before resuming. A rapid retry consumes time without replenishing the allowance. |
| A read times out before returning a status | Your client has no usable result. The server may have processed and charged the call. | Record the local UTC time, route template and timeout. Check usage. Decide whether another read fits your request and credit budgets. |
| HTTP 200 with an empty event list or no matching outcome | Your exact selection has no usable quote in this result. | Preserve the requested sport, fixture, source, period, market and outcome. Check sport and source availability. Change a filter only when the revised scope answers your original question. |
| HTTP 200 with a quote older than your cutoff | A successful response can contain an older market observation. | Compare your receipt time with the update time for that same selection or market. Treat an absent or timezone-free timestamp as unknown. Keep stale and unknown prices out of decisions that require freshness. |

**Worked example.** You receive an NBA moneyline at 12:04:00 UTC. Its market last updated at 12:00:00 UTC. The observed age is 240 seconds. If your application requires a price no older than 90 seconds, withhold the quote. Game start time and a fresh timestamp on a different book cannot establish when this quote changed.

A separate HTTP 429 means a request-rate limit was reached. Pause callers sharing the limit and respect a supplied `Retry-After`. To [prepare a private support report offline](../support-report/), retain the request ID if supplied, the UTC time, status, error code and route template. Keep the key, raw authorization headers and private response out of the report.

[Check historical coverage](https://parlay-api.com/historical-coverage) · [Check current plan limits](https://parlay-api.com/pricing) · [Rehearse retry decisions offline](https://github.com/JacobiusMakes/parlayapi-notebooks/tree/main/labs/response-triage) · [Inspect an NBA response without a key](https://parlay-api.com/try)

## How many NBA checks are left?

Imagine checking NBA moneylines, spreads and totals together every minute. It’s the last night of your run. You have **560 credits** and four hours to cover. When will your loop stop?

For a league odds request with all three markets billable in one US region, allow three credits per call. The number of games on that board doesn’t multiply the cost. You can make **186 full checks**. That leaves two credits, so check 187 won’t fit. At one check per minute, you’d miss the **last 54 minutes** if you started now.

Try changing the remaining balance or the interval. This example runs offline in Python 3.9+.

```python
def nba_window(remaining, minutes=240, interval=1):
    """One three-credit league request at minute zero, then before the end."""
    if type(remaining) is not int or remaining < 0:
        raise ValueError("Check the current credit balance in your dashboard.")
    if any(type(x) is not int or x < 1 for x in (minutes, interval)):
        raise ValueError("Use positive whole minutes.")
    scheduled = (minutes + interval - 1) // interval
    covered = min(scheduled, remaining // 3)
    return {
        "checks_covered": covered,
        "checks_short": scheduled - covered,
        "credits_left": remaining - 3 * covered,
    }

print(nba_window(560))
print(nba_window(560, interval=5))
```

```text
{'checks_covered': 186, 'checks_short': 54, 'credits_left': 2}
{'checks_covered': 48, 'checks_short': 0, 'credits_left': 416}
```

**Already running the Python SDK?** Define this helper alongside the first one. Call it only when your odds request succeeds and count only future checks in the same billing period. Use one client per worker so another request cannot overwrite the headers before you read them.

```python
def remaining_window(client, minutes, interval):
    quota = client.last_quota
    if quota is None:
        raise ValueError("No response headers yet.")
    return nba_window(quota.requests_remaining, minutes, interval)
```

For example, call `remaining_window(client, 240, 1)` immediately after a successful request if you have four hours left to monitor. `requests_remaining` is the returned credit balance. `requests_last` is the previous call’s charge, which can differ from the cost of your next one. If the request fails, the client can still hold an older balance. Stop the loop and check [your dashboard](https://parlay-api.com/dashboard) before using it again.

The estimate assumes no other usage or retries. It doesn’t reserve credits. Keep the schedule inside the current period and look for `credits_reset_at` in the raw error response when supplied. The SDK exception may only include the message. A rate limit (429) needs a pause even with plenty of credits left.

## Pick a schedule for a full month

Suppose you want those same three markets for four hours each night. Each row starts with a fresh monthly allowance. Checking less often can miss a price change.

| Schedule | League requests | Credits | New project |
| --- | ---: | ---: | --- |
| Five nights, every five minutes | 240 | 720 | [Free, 1,000 credits](https://parlay-api.com/signup?next=%2Fplayground%3Fsport%3Dbasketball_nba%26markets%3Dh2h%252Cspreads%252Ctotals%26interval%3D5%26hours%3D4%26days%3D5%26live%3D0%23project&utm_source=python_sdk&utm_medium=example&utm_campaign=nba_credit_cutoff&utm_content=five_nights) |
| 28 nights, every five minutes | 1,344 | 4,032 | [Starter monthly, 20,000 credits](https://parlay-api.com/signup?tier=starter&billing_interval=month&utm_source=python_sdk&utm_medium=example&utm_campaign=nba_credit_cutoff&utm_content=five_minutes) |
| 28 nights, every minute | 6,720 | 20,160 | [Pro monthly, 100,000 credits](https://parlay-api.com/signup?tier=pro&billing_interval=month&utm_source=python_sdk&utm_medium=example&utm_campaign=nba_credit_cutoff&utm_content=one_minute) |

Where did the 560 come from? After 27 nights at 720 credits a night, a Starter key would have used 19,440. If the final hour matters most, you could start an hour later that last night. Three hours would cost 540 credits and leave 20.

[Adjust the 28-night estimate](https://jacobiusmakes.github.io/parlayapi-collections/odds-api-cost/#schedule-v1/nba/1/4/28/1/h2h-spreads-totals) or [check current plans](https://parlay-api.com/pricing). If you already have an account, [review Billing & Plan](https://parlay-api.com/dashboard/billing) there. Keep your existing account and confirm the terms before changing plans.
