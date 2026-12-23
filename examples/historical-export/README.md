# Load a historical odds CSV into SQLite

Import one saved ParlayAPI closing-lines CSV into a new local SQLite database. Every source column is stored as text, including timestamps, blank observations and the original price strings. This example uses the Python standard library. It makes no network requests.

## Run the workshop

From this directory, run the importer on the three fictional practice rows. Choose a new database filename each time. The destination filesystem must support hard links.

```sh
python load_csv.py practice.csv practice.sqlite
```

Open the result with a SQLite reader and run this query. It counts the rows with at least one missing side for each date and source.

```sql
SELECT game_date, source, COUNT(*) AS delivered_rows,
       SUM(CASE WHEN over_price = '' OR under_price = '' THEN 1 ELSE 0 END)
           AS missing_either_side
FROM closing_lines
GROUP BY game_date, source
ORDER BY game_date, source;
```

| Game date | Source | Delivered rows | Missing either side |
| --- | --- | ---: | ---: |
| 2024-08-16 | practice_book | 2 | 1 |
| 2024-08-17 | practice_book | 1 | 0 |

Read the August 16 row for Sam Example. Its under price is blank. Another player's price and the next day's price describe different observations.

## Use your own saved export

Pass the path of a CSV you are entitled to use and a fresh output filename. An export with only the header creates an empty table. A malformed row fails the import before the new database becomes available. A repeat using an existing destination stops before replacing it.

```sh
python load_csv.py /path/to/your/export.csv private-snapshot.sqlite
```

The ParlayAPI daily prop export is `GET /v1/historical/closing-lines.csv`. It accepts one UTC date per request. Choose the date and filters before using your own account. Preserve the request scope and the response headers `X-Export-Rows` and `X-Export-Credits` with your private source file. A result at the requested limit may represent part of the day. Keep the CSV and database in a private working directory. [Historical coverage](https://parlay-api.com/historical-coverage?utm_source=github&utm_medium=workshop&utm_campaign=historical_export_sqlite) · [Data-use terms](https://parlay-api.com/terms)

## Did all the player prop rows arrive?

A download that stops right after a complete row can look like a valid CSV. Compare the imported records with the **X-Row-Count** header from that same successful response. The header excludes the column names. A quoted player name can contain a newline, so counting lines in a text editor can mislead you.

Try this offline with the three practice records. The first command simulates an export that should have contained four records. Run the commands separately.

```sh
python load_csv.py practice.csv checked.sqlite --expected-rows 4
```

You should see “Expected 4 rows, found 3” and no new database. Now use the correct count and simulate a request capped at three rows.

```sh
python load_csv.py practice.csv checked.sqlite --expected-rows 3 --limit 3 --export-credits 1 --monthly-exports 30
```

The import succeeds and warns that the request hit its limit. All three records arrived, but more could exist at the source. A matching count alone cannot detect a duplicated row replacing another, prove that both sides have prices or establish complete coverage.

For a real download, check the HTTP status, CSV content type and transfer completion first. Use the row count, request limit and **X-Export-Credits** from your own request. The importer takes those numbers directly and never needs an API key. A header-only export can still cost one credit. Inspect the file you have before requesting it again, since another download can incur another charge.

## How much history fits my plan?

For an NBA player prop model, check both **how far back** you need to go and **how many credits** the downloads use. Start with the [free archive lookup](https://parlay-api.com/historical-coverage). Look up the sport and source, then confirm the actual market, player and date on a small sample within your access window. A date span can have gaps.

These examples assume no other calls, a 30-day month and the same charge per export each time. Substitute your own observed debit. For varying days, add the individual charges.

| Example workload | Monthly estimate | Plan that fits |
| --- | ---: | --- |
| Collect yesterday’s file every day at 1 credit each | 30 credits | [Free](https://parlay-api.com/signup?utm_source=python_sdk&utm_medium=example&utm_campaign=prop_csv_check&utm_content=recent_daily) includes 1,000 credits and 48 hours of history |
| Collect yesterday’s file every day at 40 credits each | 1,200 credits | [Starter monthly](https://parlay-api.com/signup?tier=starter&billing_interval=month&utm_source=python_sdk&utm_medium=example&utm_campaign=prop_csv_check&utm_content=daily_volume) includes 20,000 credits and 168 hours |
| Backfill the last 14 completed UTC dates once at 1 credit each | 14 credits | [Pro monthly](https://parlay-api.com/signup?tier=pro&billing_interval=month&utm_source=python_sdk&utm_medium=example&utm_campaign=prop_csv_check&utm_content=two_week_history) includes 100,000 credits and 720 hours |

The last example costs fewer credits than the first, but the oldest date is outside both Free and Starter. If you already collect each day and store it privately, you may have the history you need. Check [current pricing and access](https://parlay-api.com/pricing) or [manage an existing subscription](https://parlay-api.com/dashboard/billing). A longer lookback cannot fill a missing market.
