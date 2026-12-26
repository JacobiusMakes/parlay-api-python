# NBA player props API in Python

**How do I check for player points without spending my monthly credits?** Use the coverage route first. It takes an account key and uses zero credits. The coverage script, `check.py`, never requests a paid page. The separate `points.py save` command and keyed scanner runs spend credits. Game moneylines use a different endpoint.

[Jump to the two-price example](#compare-two-nba-player-points-prices) to try it without a key.

## 1. Check the budget offline

Save [check.py](check.py) locally. It uses Python 3.9 or newer and the standard library. No account or downloads beyond that file are needed for this step.

```sh
python3 check.py --checks 2 --days 30
```

Two single-page checks each day for 30 days would use **180 credits**. Try the following to see what a request every minute for six hours would cost on just one day.

```sh
python3 check.py --checks 360 --days 1
```

### How many NBA props checks fit in a month?

**One six-hour window at one check per minute costs 1,080 credits.** That's 360 single-page checks at three credits each. If you have all 1,000 free credits left, try checking every two minutes in the first hour and every minute for the next five. You get 30 + 300 checks for **990 credits**, with 10 left.

```sh
python3 check.py --checks 330 --days 1
```

Need every minute for all six hours? Here's how many credits to budget for one page per check within one billing month.

| Six-hour windows | Single-page checks | Credits | Smallest allowance that fits |
| --- | ---: | ---: | --- |
| 1 night | 360 | 1,080 | Starter |
| 10 nights | 3,600 | 10,800 | [Starter monthly signup](https://parlay-api.com/signup?tier=starter&billing_interval=month&utm_source=python_sdk&utm_medium=readme&utm_campaign=nba_props_schedule&utm_content=ten_nights_monthly_starter) |
| 30 nights | 10,800 | 32,400 | [Pro monthly signup](https://parlay-api.com/signup?tier=pro&billing_interval=month&utm_source=python_sdk&utm_medium=readme&utm_campaign=nba_props_schedule&utm_content=thirty_nights_monthly_pro) |

```sh
python3 check.py --checks 360 --days 10
python3 check.py --checks 360 --days 30
```

These commands only calculate totals. They never schedule requests. Use `--pages 2` if each check needs two pages. Include other activity and billable retries. Checking more often can return the same price.

[Compare two schedules without a key](https://jacobiusmakes.github.io/parlayapi-sheets/nba-props-budget/) or [review current prices and access](https://parlay-api.com/pricing). The table uses full monthly allowances as of December 15, 2026. Check the market below before choosing a plan.

### When does one more page change the plan?

Say your model checks FanDuel every minute for six hours on ten nights. You also
want DraftKings. If both books fit on one page, you can still use one request per
check. If you make two separate requests or need a second page, count both.

```sh
python3 check.py --checks 360 --days 10 --pages 2
python3 check.py --checks 333 --days 10 --pages 2
```

At 360 checks a night, the second page takes you from **10,800 credits on Starter**
to **21,600 on Pro**. At 333 checks a night the two-page total is **19,980**,
leaving 20 credits on Starter. One more check each night would put you over.
The script prints the smallest full monthly allowance that fits, the remaining
credits and a signup link. The estimate assumes no other calls this billing month.
It never reads your account or changes your plan.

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

### Check the same book and player you plan to request

For the FanDuel example below, replace `Player Name` with a partial name
or leave out `--player` to check the book as a whole. Choose `draftkings`
instead for a DraftKings request.

```sh
python3 check.py --coverage --book fanduel --player "Player Name" --checks 360 --days 10
```

This still makes just one zero-credit coverage request. The last two numbers
describe your planned schedule. A positive row count shows the monthly comparison
for that schedule. A zero, an empty response or an error gives you no signup
prompt. The link contains no player, book, key or usage figure. Use the same
filters on a later paid request. A partial name may match several players.

## 3. Decide whether to spend three credits

Choose one way to get a page. The [player props guide](https://parlay-api.com/player-props-api#quickstart) shows the separate `/props` request. The optional save command below makes that request for one book. A successful page costs three credits even if empty. Inspect the player, book, market, side, line and price. To check one sportsbook, apply the same bookmaker filter to coverage and prices. Save the response privately. On a second check, compare only matching selections and distinguish a changed line from a changed price.

## Read an empty scan

Friday and Sunday, same player, same 19.5 points line. Why does the scanner
ignore Sunday's better price? Try [the scanner](../ev_scanner.py) twice from the
repository root with the Python SDK installed. Both commands use fictional rows
and work offline.

```sh
python3 examples/ev_scanner.py --example
python3 examples/ev_scanner.py --example --edge 5
```

Friday's reference book prices both sides at −110. Removing the margin gives
the over a 50% estimate. Another book's +120 implies 45.45%, a **4.55 percentage
point** difference. That clears the default 3 points and misses 5. Sunday's
+150 belongs to another game with no matching reference. Both runs compared
the same two Friday prices, one over and one under.

If a real scan comes up empty, read the summary before spending another three credits.

| Scanner result | What to check |
| --- | --- |
| No rows on this page | [Check coverage](#2-check-the-market-once) for NBA player points with your key at zero credits. A single page can miss a player. |
| No eligible two-sided reference | Check your baseline book has over and under prices for the same selection. Conflicting quotes or incomplete identifiers can rule it out. |
| No matching price from another book | Look at the game ID, player, market, period and line. A 20.5 price cannot fill a gap at 19.5. |
| Compared prices, none reached the cutoff | The comparison ran. Changing the cutoff on the same rows can change the result. |

A keyed scan reads one page. Each successful page costs three credits, even
with zero qualifying prices. Divide the printed credits remaining by three
and round down to budget more one-page checks. If the balance is unknown,
check [your dashboard](https://parlay-api.com/dashboard).

For example, checking every five minutes on 12 nights in one billing month
gives you two options if one page per check covers your selections.

* **Two hours a night** uses 24 × 12 = 288 checks, or **864 credits**.
  [Free signup](https://parlay-api.com/signup?utm_source=python_sdk&utm_medium=example&utm_campaign=nba_scan_result&utm_content=free_2h) includes 1,000 monthly credits.
* **Four hours a night** uses 48 × 12 = 576 checks, or **1,728 credits**.
  [Starter monthly signup](https://parlay-api.com/signup?tier=starter&billing_interval=month&utm_source=python_sdk&utm_medium=example&utm_campaign=nba_scan_result&utm_content=starter_4h) includes 20,000 monthly credits.

Already signed up? [Review billing](https://parlay-api.com/dashboard/billing)
after accounting for extra pages, billable retries and other requests.
The scanner runs once. Check quote times and settlement rules separately.

## Compare two NBA player points prices

Did the price move, or did the sportsbook change the number of points? Save
[points.py](points.py) and try the fictional game first. Python 3.9+ is all you need.

```sh
python3 points.py demo
```

```text
Fictional NBA example. The extra 23.5 line is a different selection.
2026-12-18 | Moons at Stars (sample) | fanduel | Ari Vale over 22.5 points | -105 to -120
Comparable sides: 2. Different prices: 1. Same prices: 1.
Only matching full-game sides on these pages are compared.
```

Ari's **over 22.5** had two different prices. The under stayed at −115.
The second file also has **over 23.5** at +110. Comparing that price with −105
would mix two different bets. The demo and the file comparison both work offline.

### Check one saved page before another request

Do you already have a price for the player you want? Use [points.py](points.py)
to check the first page in your terminal. No key or API request is needed.

```sh
python3 points.py inspect --example --player Vale
```

In this fictional first page, Ari Vale has **Over 22.5 at −105** and
**Under 22.5 at −115**. Both report a December 17 update for a December 18
game. The update is the time on the saved row. Check the tipoff separately.

For a real file, save the ungrouped NBA player points response body without
headers. Keep it private. Start with all usable prices or filter by partial name.

```sh
python3 points.py inspect before.json
python3 points.py inspect before.json --player "Player Name"
```

Replace `Player Name` with part of the player's name. Check the game ID,
book, player, line and side. If a price is missing, check your filters and
coverage before spending more. A single page can be incomplete. It can't
show whether the price moved.

Want to come back before the game? [Open the first-file check](https://jacobiusmakes.github.io/parlayapi-sheets/nba-prop-movement/#compare),
choose the earlier file and select a price. Under **Plan a second check before
tipoff**, pick a time and import the optional calendar file. You'll get a link
back to the comparison. You'll need your saved file again. No request runs
on a schedule.

### Take the result into a spreadsheet

[Open the browser comparison](https://jacobiusmakes.github.io/parlayapi-sheets/nba-prop-movement/) and choose **Try the example**.
The CSV contains both sides at 22.5, with the two reported times and prices.
The new 23.5 line has no match. You can also select your own two saved
response bodies. The browser reads them locally without a key or another
API request. Keep downloaded files private.

### Use your own two saved pages

If you already have two successful, ungrouped JSON response arrays, skip the paid steps.
Save only the response bodies, without HTTP headers. Put the earlier file first.

```sh
python3 points.py compare before.json later.json
```

This example handles full-game NBA player points in American odds from FanDuel
or DraftKings. It matches the canonical event, date, teams, book, exact player
name, market, period, side and whole or half-point line. When a side has a
selection ID, both files must have the same one. Without an ID, a match relies
on the other fields. Check for players who share a name.

Use game dates in `YYYY-MM-DD` format. An invalid game date stops the import.
A usable update time includes the seconds and a UTC offset or `Z`.

Duplicate lines at the same book, missing prices, older updates and conflicting prices
with the same update time are skipped. The result only describes the two pages.
A missing match can reflect a different line, filters, paging or incomplete coverage.
It cannot establish that a sportsbook took a market down.

### Can I afford the second snapshot?

You saved the first price and have 29 credits left. How many players can
you check again before tipoff? Try this locally, with no key or API call.

```sh
python3 points.py demo --remaining 29
```

At three credits a page you can take **nine follow-up snapshots** if each
needs one page. If you're starting from scratch, that's **four new pairs**
with five credits left. Both estimates use the same balance. If several
players are on one page, inspect that file for each player before paying
for a separate request.

For a month of checks, say you save one page per player at lunch and
another before tipoff, for one book on 20 nights. Each separate player
filter adds 20 × 2 × 3 = 120 credits to the monthly total.

* **Eight filters per night** use 960 credits. [Free includes 1,000 a month](https://parlay-api.com/signup?utm_source=python_sdk&utm_medium=example&utm_campaign=nba_snapshot_pairs&utm_content=eight_filters), leaving 40 for other requests.
* **Nine filters per night** use 1,080 credits. [Starter includes 20,000 a month for $5](https://parlay-api.com/signup?tier=starter&billing_interval=month&utm_source=python_sdk&utm_medium=example&utm_campaign=nba_snapshot_pairs&utm_content=nine_filters).

Already have an account? [Check your plan and usage](https://parlay-api.com/dashboard/billing)
or [compare allowances](https://parlay-api.com/pricing). Count extra pages,
billable retries and other API activity too. Each save is a separate decision.
A second request can return an empty page or a different line.

After a save, the example uses the reported remaining credits for this
estimate. It skips the estimate for a partial or flagged stale page, missing
balance, missing or unexpected cost or no usable full-game prices. Check the actual
selection in the file before spending more. Nothing runs on a timer.

### Optional paid steps for a future game

**Each save requests one page for 3 credits, including an empty page. Two successful
saves cost 6 credits.** Use the [matching coverage check](#check-the-same-book-and-player-you-plan-to-request) and check [your balance](https://parlay-api.com/dashboard)
first. Keep your key in `PARLAY_API_KEY` on your own machine. Use a private folder
outside source control. The command creates a new file and refuses to overwrite one.

For the first check, choose a game that will still be ahead of you tomorrow.
Pick one book, `fanduel` or `draftkings`. You can add `--player "Player Name"`
to narrow both requests to the same partial name. Both the coverage check and
save reject `%`, `_` and backslash before connecting. If the API reports
ignored parameters, the save stops without writing any rows. Check usage
before retrying because the request may have cost credits.

```sh
python3 points.py save before.json --book fanduel --spend-3
```

Run `python3 points.py inspect before.json` on the file you just saved.
Check for your game, player, line, side and price before another request.
If it is empty or the request fails, stop. Check usage and remove any empty or
partial file before deciding what to do next. A failure can happen after a debit.

**Tomorrow, before tipoff**, check your balance again. When ready, take the
second snapshot with the same filters and compare locally.

```sh
python3 points.py save later.json --book fanduel --spend-3
```

```sh
python3 points.py compare before.json later.json
```

Each save asks for up to 50 rows and available selection IDs. There is no
automatic second page, scheduled polling, redirect or retry. If the result has no
comparable prices, inspect the files before spending any more credits.

[Current plan limits](https://parlay-api.com/pricing) · [Market aliases and row identity](https://parlay-api.com/docs#props-source-contract)
