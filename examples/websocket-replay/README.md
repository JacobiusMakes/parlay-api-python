# What happens to a price when a WebSocket reconnects?

Follow one fictional NBA moneyline through two connections. You can run the exercise with Python 3.9 or later. It reads the included JSON trace and makes zero network requests.

```sh
python3 examples/websocket-replay/replay.py
```

From the downloadable example bundle, run `python3 websocket-replay/replay.py` instead.

| Trace step | What to look for |
| --- | --- |
| 2–4 | The partial initial state contains home −115 and away +105. A duplicate repeats the same price and row clock. The next update changes both. |
| 5 | A heartbeat leaves the row clock and prices untouched. |
| 6–8 | Disconnecting clears the displayed observation. A delayed callback from connection 1 cannot populate connection 2. |
| 9–10 | Connection 2 starts with an empty recent-row snapshot. Its first matching update supplies a price observed on this connection. |
| 11–12 | Cancel clears the observation. A later callback from that connection is ignored. |

The outer `action` and `connection` fields belong to the local exercise. Inside `frame` are examples of odds-stream messages. The client matches the event, bookmaker, market, period and teams before using a two-sided price. A row's `last_update` is an epoch-millisecond clock. Print it separately from the time your client received the frame.

An empty partial snapshot only describes the rows returned. A reconnect can miss intermediate changes. A later receipt can carry an older observation. For other markets, use the fields that identify that selection, including the player, side, period and line when applicable. The reducer covers the illustrated moneyline shapes.

## Trying one live connection

The sibling `websocket_stream.py` example opens one connection, sends the credential in the handshake header and stops after the chosen frame count. Install `parlay-api[ws]` and set `PARLAY_API_KEY` privately before using it. Use an eligible Business-or-higher account with an available streaming allowance. Each invocation makes a new connection attempt.

```sh
python3 examples/websocket_stream.py basketball_nba --frames 3
```

For a free browser exercise, try the [streaming guide and fictional event](https://parlay-api.com/live-odds-api?utm_source=github&utm_medium=developer_example&utm_campaign=sports_data_preview&utm_content=ws_replay).

## Why did my odds WebSocket close?

If your application reads game lines over REST but your first odds socket
closes with **4001**, check which account owns the key. This feed requires
Business or higher. Increasing a REST request budget alone won’t open it.

Try a refusal locally before connecting. From the repository root run this
with Python. It reads no key and makes no network requests.

```python
from examples.websocket_stream import close_summary

for code in (4001, 4002, 1008):
    print(close_summary(code))
```

- **4001** — check the [current subscription](https://parlay-api.com/dashboard/billing) for this key.
- **4002** — close idle connections. Each new invocation opens a separate socket.
- **1008** — check the credential. **4003** means the key didn’t arrive.
- **4004** — check the account allowance and reset time.
- **4005** — review both the request filters and the account status.

The example uses the close code received from the server. It never prints
the server's free-text reason or reconnects automatically. An HTTP refusal
before the WebSocket opens can leave you without a close code. A connection
acknowledgement or a heartbeat alone tells you nothing about the latest price.

### How much would an NBA scoreboard cost?

For one pregame NBA moneyline board in one US region, assume a single
shared request per refresh. Run for two hours on each of 30 nights in one
billing month. The standard odds request costs one credit for this combination.

- Every five minutes uses 24 checks per night, or **720 credits**. [Free includes 1,000 credits](https://parlay-api.com/signup?utm_source=github&utm_medium=python_example&utm_campaign=odds_stream_access&utm_content=five_minutes).
- Every 15 seconds uses 480 checks per night, or **14,400 credits**. [Starter includes 20,000 for $5 a month](https://parlay-api.com/signup?tier=starter&billing_interval=month&utm_source=github&utm_medium=python_example&utm_campaign=odds_stream_access&utm_content=fifteen_seconds).
- For push updates, [Business starts at $40 a month](https://parlay-api.com/signup?tier=business&billing_interval=month&utm_source=github&utm_medium=python_example&utm_campaign=odds_stream_access&utm_content=odds_socket). Odds WebSocket messages cost zero credits. Separate REST checks and recovery requests still count.

These estimates assume no other usage. Polling can miss a move between two
checks. A stream can also combine updates or miss changes during a disconnect.
Verify your books and markets before subscribing. Check [stream access](https://parlay-api.com/docs/websocket#errors),
[credit costs](https://parlay-api.com/limits) and [current prices](https://parlay-api.com/pricing).
