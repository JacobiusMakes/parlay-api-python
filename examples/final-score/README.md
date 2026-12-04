# Read one final football score in Python

Portugal and the United States finished 0–0 in the 2023 Women’s World Cup. An upcoming game can also have zero **score rows**. Only the first of those records gives you a final score.

[Replay Group E in your browser](https://jacobiusmakes.github.io/parlayapi-notebooks/womens-world-cup-group-e/) · [Ver a tabela em português](https://jacobiusmakes.github.io/parlayapi-notebooks/womens-world-cup-group-e/pt-br/)

[Download the complete example (ZIP)](https://github.com/JacobiusMakes/parlay-api-python/releases/download/final-score-reader-v1/final-score-reader.zip) and open a terminal in the extracted directory. Use Python 3.9 or newer. The example needs only the standard library and makes no network requests.

```sh
python3 read_score.py example.json example-portugal-usa
python3 read_score.py example.json example-usa-vietnam
```

The first command returns Portugal 0, United States 0. The second returns United States 3, Vietnam 0, even though Vietnam’s score appears first in the file. The two final scores come from the [2023 match records](https://github.com/martj42/womens-international-results/blob/1102e60045cf3c1bc1d4651d0e76a72804ee2d25/results.csv). The IDs and API-shaped records are teaching examples. Harbor–Vale is fictional.

Try `python3 read_score.py example.json example-pending`. It reports that the event has no confirmed final status, writes no score to standard output and exits with status 1.

## Use a saved response

Save the event list from your own authorized `client.scores(sport_key)` call as JSON. Pass its filename and the exact event ID to the same command. The reader requires a completed event, two distinct teams, and one nonnegative integer score for each named team. A rematch between the same teams has its own event ID. The output preserves the supplied scores; qualification, shoot-outs and betting settlement require their own records.

For a new integration, [check archive coverage by sport and source](https://parlay-api.com/historical-coverage?utm_source=github&utm_medium=python_tutorial&utm_campaign=final_score_reader). Check current plan access and request cost before calling a keyed endpoint. The historical replay runs independently of current coverage.
