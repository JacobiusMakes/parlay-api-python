# Six checks after your first odds request

Use the HTTP status and service error code to decide what to do with a failed request. For a successful request, inspect the actual selection and its timestamp before using the price. The examples below use invented records. The structured exception handling described here requires Python SDK 0.3.5. See the [official GitHub releases](https://github.com/JacobiusMakes/parlay-api-python/releases) for installable wheels.

| What you observe | How to interpret it | Next action |
| --- | --- | --- |
| HTTP 401, `detail.error = UNAUTHORIZED` | Authentication failed. The Python client raises `InvalidAPIKeyError`. | Confirm the intended account key is supplied privately to the client. Keep it out of the URL, logs and support messages. |
| HTTP 403, `detail.error = HISTORICAL_LIMIT` | The chosen date falls outside the plan's historical lookback. The client raises `TierGatedError`. | Check the permitted lookback and whether archive rows exist for your sport and source. If an earlier date is essential, confirm both access and data availability before purchasing. |
| HTTP 403, `detail.error = OUT_OF_USAGE_CREDITS` or `CREDIT_LIMIT_REACHED` | The billing-period allowance is exhausted. The client raises `CreditLimitExceededError`. | Stop scheduled paid reads. Review usage and the reset information your account supplies before resuming. A rapid retry consumes time without replenishing the allowance. |
| A read times out before returning a status | Your client has no usable result. The server may have processed and charged the call. | Record the local UTC time, route template and timeout. Check usage. Decide whether another read fits your request and credit budgets. |
| HTTP 200 with an empty event list or no matching outcome | Your exact selection has no usable quote in this result. | Preserve the requested sport, fixture, source, period, market and outcome. Check sport and source availability. Change a filter only when the revised scope answers your original question. |
| HTTP 200 with a quote older than your cutoff | A successful response can contain an older market observation. | Compare your receipt time with the update time for that same selection or market. Treat an absent or timezone-free timestamp as unknown. Keep stale and unknown prices out of decisions that require freshness. |

**Worked example.** You receive an NBA moneyline at 12:04:00 UTC. Its market last updated at 12:00:00 UTC. The observed age is 240 seconds. If your application requires a price no older than 90 seconds, withhold the quote. Game start time and a fresh timestamp on a different book cannot establish when this quote changed.

A separate HTTP 429 means a request-rate limit was reached. Pause callers sharing the limit and respect a supplied `Retry-After`. To [prepare a private support report offline](../support-report/), retain the request ID if supplied, the UTC time, status, error code and route template. Keep the key, raw authorization headers and private response out of the report.

[Check historical coverage](https://parlay-api.com/historical-coverage) · [Check current plan limits](https://parlay-api.com/pricing) · [Rehearse retry decisions offline](https://github.com/JacobiusMakes/parlayapi-notebooks/tree/main/labs/response-triage) · [Inspect an NBA response without a key](https://parlay-api.com/try)
