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
