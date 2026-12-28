# Read an NBA odds CSV by game and bookmaker

Which bookmaker supplied both team prices? Which market supplied a timestamp? Generate a standalone HTML report with Python 3.9 or newer. The reporter reads a local CSV and the resulting page works offline.

[Download the report kit](https://github.com/JacobiusMakes/parlay-api-python/releases/download/nba-csv-report-v1.3/nba-csv-report.zip). Open `fictional-report.html` to see the example immediately. North has both prices. South has only the Owls price, with its market time missing.

## Does your NBA sample have two complete books?

In the fictional game, North has an Owls price and a Foxes price. South has only an Owls price. That leaves **zero of one game** with two complete books, even though you can compare the Owls at two books. The replay still accepts a single team price per book. An extra outcome or duplicate team in either selected book stops the replay, even when that row belongs to the other team.

The report counts distinct event IDs in the CSV. Each complete book key needs both named teams and two valid American prices. Missing games cannot enter the denominator. Verify market times, availability and settlement rules separately.

When at least one game has two complete books, the report also shows how to budget a private project. One US NBA moneyline board covers the games returned in that request. At one credit per board every five minutes over 20 nights, four hours a night uses 960 credits and six hours uses 1,440. Allow for other calls and retries. The report works offline. Opening a plan link is optional and sends no CSV fields.

To regenerate the example in the extracted directory:

```sh
python3 report.py --example > local-example.html
```

## Read your first API response

Use a Python environment with the [ParlayAPI Python SDK](https://github.com/JacobiusMakes/parlay-api-python#readme) installed. This shell command uses the public NBA preview. The report runs after the fetch exits successfully.

```sh
python3 -m parlay_api --sport basketball_nba > odds.csv && python3 report.py odds.csv > nba-report.html
```

Open `nba-report.html`. Each game retains its event ID, and each row uses one bookmaker’s NBA moneyline outcomes. A dash marks a missing or unusable price. Conflicting or extra selections make the row ambiguous. If the market clock is missing, the page leaves that visible. A header-only export gives an empty report. Check the starter’s diagnostics for skipped rows.

## Record a board for a deadline replay

The previous CSV on disk may have been copied hours after the game. To record when **your computer** had a board, run this command from the extracted report kit with Python 3.9 or later. The kit includes the CSV reader and needs no install or account.

```sh
python3 capture.py
```

It makes one request to the public NBA preview, ignores API keys and prints the path to a new folder. Open `report.html` for the matchups and per-book prices. Keep `receipt.json` with `odds.csv`. The receipt records the time just after the response body was read on your machine, rounded up to the next whole millisecond when needed. The market update times remain in the CSV. Clock accuracy depends on your computer.

A successful empty board produces a receipt with zero events. The receipt also counts exported rows and validation issues, so five events with no usable prices can be distinguished from zero events. Each run creates its own folder. A refused or incomplete request produces no snapshot.

To replay a selected team, use the printed folder path, an event ID, team and two book keys from the report. For example, adapt the following fictional identifiers to your own capture.

```sh
python3 replay_pair.py nba-preview-YOUR-FOLDER/odds.csv --receipt nba-preview-YOUR-FOLDER/receipt.json --event fictional-final --team "Harbor Owls" --books north south
```

The converter checks the receipt against the CSV’s exact bytes. Keep each receipt with its original capture. Identical CSV rows can recur at different times. Both selections need a valid price and market time. For a private integration that needs more than this sample, [create a project API key](https://parlay-api.com/signup?utm_source=github&utm_medium=python_tutorial&utm_campaign=nba_csv_report&utm_content=recorder) and check the cost of the route you intend to use.

## Can you compare both prices at a deadline?

The starter CSV records the market update time. A replay also needs the time your collector had the response. File modification time cannot recover that observation. If you recorded both clocks, the included converter can export one team from two named books to the [base-R replay kit](https://github.com/JacobiusMakes/parlayapiR/releases/tag/two-book-replay-v1).

From the extracted Python kit or this example directory, run the following with the supplied fictional pair. Its collector had both rows at 14:00:06 UTC.

```sh
python3 replay_pair.py fictional-pair.csv --event fictional-final --team "Harbor Owls" --books north south --received-at 2026-10-01T14:00:06Z > replay.csv
```

After the command succeeds, give the R kit the path to that CSV. From its extracted directory, run:

```sh
Rscript compare-books.R /path/to/replay.csv 2026-10-01T14:00:06Z 2000 fictional-final nba_preview_unspecified "Harbor Owls" north south
```

South’s 2.05 leads at the 2,000 ms limit. Change the limit to 1,000 ms and North’s 1,500 ms source age rules out the comparison. The public preview omits the period, so its exported rows have their own scope. A missing market clock, ambiguous price or update later than receipt stops the conversion before it writes any rows. Use a known receipt for each snapshot and keep the original files.

For a larger private project, [set up your own API key](https://parlay-api.com/signup?utm_source=github&utm_medium=python_tutorial&utm_campaign=nba_csv_report&utm_content=reader). Check plan access and endpoint cost for your request.
