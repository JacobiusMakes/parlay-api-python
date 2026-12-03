# Read an NBA odds CSV by game and bookmaker

Which bookmaker supplied both team prices? Which market supplied a timestamp? Generate a standalone HTML report with Python 3.9 or newer. The reporter reads a local CSV and the resulting page works offline.

[Download the report kit](https://github.com/JacobiusMakes/parlay-api-python/releases/download/nba-csv-report-v1/nba-csv-report.zip). Open `fictional-report.html` to see the example immediately. North has both prices. South has only the Owls price, with its market time missing.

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

For a larger private project, [set up your own API key](https://parlay-api.com/signup?utm_source=github&utm_medium=python_tutorial&utm_campaign=nba_csv_report&utm_content=reader). Check plan access and endpoint cost for your request.
