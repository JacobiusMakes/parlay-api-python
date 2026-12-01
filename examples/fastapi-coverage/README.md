# Serve a private coverage snapshot with FastAPI

Read one NBA coverage result from a local HTTP endpoint. The starter runs with fictional counts first, so you can wire a consumer and test an empty board before connecting an account. It binds to the loopback interface and keeps one snapshot in process memory.

## Run the fictional example

With Python 3.12 and a checkout of this repository, run these commands from the repository root.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install . -r examples/fastapi-coverage/requirements.txt
python examples/fastapi-coverage/app.py
```

In a second terminal, read the snapshot.

```sh
curl --fail http://127.0.0.1:8080/coverage
```

The response identifies its mode as `fictional` and reports three distinct games across two contributing sources. Its fixed January observation time belongs to the sample. Refreshing the URL reads the same snapshot. Press Ctrl-C in the first terminal to stop the server.

## Read your account's coverage once

Use this mode for a private evaluation after checking the sport, route access and permitted use for your account. The MIT license covers the starter code. Consult your API agreement before exposing data to other users. [Account and plan details](https://parlay-api.com/pricing)

Supply your own `PARLAY_API_KEY` through the server process environment and start the example with `--account`. Keep the key out of URLs and client code. Run from the same virtual environment. [Get an account key](https://parlay-api.com/signup?utm_source=github&utm_medium=fastapi_example&utm_campaign=fastapi_coverage)

```sh
python examples/fastapi-coverage/app.py --account
```

The installed repository SDK makes one authenticated GET to `/v1/sports/basketball_nba/odds/coverage`, requesting US pregame moneylines with a 900-second freshness threshold. The adapter exposes the report's observation time and its two aggregate counts. Read `distinct_games` across sources as the number of distinct games covered in that response. A game appearing at two sources counts once. Zero is a valid result.

Every local GET reads the startup snapshot. Check `observed_at` before using a result. Restarting in account mode requests a new snapshot. A denied request, rate limit, timeout or unexpected response ends startup. The starter has no scheduled refresh. [SDK coverage request and filters](../../README.md#check-game-line-coverage-before-spending-credits)
