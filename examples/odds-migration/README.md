# Check a moneyline migration against saved responses

[Evaluating a backup feed?](#is-a-second-odds-feed-worth-paying-for) See which gaps it fills in one offline command.

Using OpticOdds? [Map one NBA moneyline by team and sportsbook](opticodds/) with the separate fixture checker.

**Moving a football feed?** The NBA example below checks two teams. For a three-way market, look for home, draw and away prices together at each book. Choosing a league alone can leave your request on US books.

- [Premier League with UK books](https://jacobiusmakes.github.io/parlayapi-notebooks/ligue-1-odds-api/#uk) · In the [request builder](https://parlay-api.com/migrate-from-the-odds-api#request-builder), choose Premier League, Moneyline, UK and American. Clear “Include games already in progress” for the pre-match example.
- [Ligue 1 avec le filtre France](https://jacobiusmakes.github.io/parlayapi-notebooks/ligue-1-odds-api/#france) · Lancez `python3 check_board.py ligue1 --region fr` après avoir téléchargé le script. Vérifiez que le nul figure bien parmi les trois cotes du même opérateur.

Both linked examples preview the request offline with fictional prices. They check market completeness. Use your own saved responses to compare providers.

If you already consume The Odds API v4 and want to evaluate ParlayAPI,
start with one fixture that both feeds identify. This example checks the parts
of a US NBA moneyline that a two-team price consumer needs. It runs locally
with Python 3.9 or later and uses only the standard library.

From the repository root, run the fictional example.

```sh
python3 examples/odds-migration/compare.py examples/odds-migration/example.json
```

Both captures pass. The Owls have a home price of −120 in the first observation
and −125 in the second. The fixture has different event IDs in the two feeds.
A consumer joining by raw ID would need a mapping even for this example.
Different observation times can also produce different prices.

## Match the request before spending credits

In the [ParlayAPI request builder](https://parlay-api.com/migrate-from-the-odds-api#request-builder), select **NBA**, **Moneyline (h2h)**, **US** and **American**. Clear **Include games already in progress**. The builder lets you check the command before sending anything.

Compare its path and query against this example.

```text
/v1/sports/basketball_nba/odds?regions=us&markets=h2h&oddsFormat=american
```

Try a dry run. In a private copy of the fictional packet, add `"include_live": "true"` to `candidate.request.query`. Run the checker on that copy. Even with the same prices it reports a filter mismatch. Keep the original query in a real capture so you can spot that difference.

If you need your own capture, [create a free account and return to the builder](https://parlay-api.com/signup?next=%2Fmigrate-from-the-odds-api%23request-builder&utm_source=python_sdk&utm_medium=example&utm_campaign=python_odds_migration&utm_content=nba_builder). Recheck the settings above and [review request costs](https://parlay-api.com/tools/cost-calculator) before a keyed call. With `curl -i`, separate the HTTP status and JSON body. Leave headers and credentials out of the packet.

**Comparing spreads or totals?** [Try the browser checker](https://jacobiusmakes.github.io/parlayapi-collections/same-line/) with its fictional five-point finish. It accepts two full-game NBA response arrays in decimal format. Keep those files separate from this American moneyline example.

## Use your own captures

1. Copy the example JSON into a private working directory. Fill in the teams
   as named by both adapters, the scheduled start with a time zone, and the
   bookmaker key. Set `require_market_clock` according to your application.
2. For each side, record the event ID used by **that** provider. Copy the
   HTTP method, request path, non-secret query parameters actually sent, the HTTP status
   and the decoded JSON response body. Record an error response with its actual
   status even when it has no events. Use `null` for an unavailable body.
   Remove credentials, headers and private error text from your local copy.
   Keep all other query parameters so additional filters show up as a mismatch.
3. Pass the local file to the same command. Read each side’s issues and its
   bookmaker and market clock states. A passing comparison reports the two
   sets of whole American prices by team and whether the sample IDs match.

The supported request uses `GET /v4/sports/basketball_nba/odds` for The Odds
API and the corresponding `/v1/` or `/v4/` path for ParlayAPI, with
`regions=us`, `markets=h2h` and `oddsFormat=american`. The packet labels each
provider by its previous or candidate role. Credentials and hostnames
stay outside it. Check your provider's plan and cost before collecting new
responses. The script makes zero HTTP requests.

A pass means that the recorded filters, selected fixture, bookmaker, two
team prices and required clock matched these checks. Validate each additional
sport, market, pagination rule and error contract your application uses.
One fixture cannot establish production coverage, freshness, licensing or costs.

## Try three failure cases

Make each change in a separate copy of the example.

| Change to the candidate | What to look for |
| --- | --- |
| Set `status` to `403` and `body` to `null` | The report retains HTTP 403. Check access before comparing prices. |
| Keep `status` at `200` and set `body` to `[]` | Zero matching events. Check which fixture and observation window you selected. |
| Remove the market’s `last_update`, keeping the bookmaker timestamp | The market clock is missing. With `require_market_clock` enabled, the comparison fails. |

Exit codes are `0` for a comparable sample, `1` for a capture that fails a
check and `2` for an unreadable or malformed packet.

For the endpoint contract and migration costs, consult
[The Odds API v4 guide](https://the-odds-api.com/liveapi/guides/v4/) and
[the ParlayAPI migration comparison](https://parlay-api.com/compare/the-odds-api).

## Compare cost at five deadlines

Which feed gives you more usable checks for your budget? The cheaper subscription can cost more per result when the quote is missing or too old. Try this fictional trial before collecting data. Both commands use local files and Python 3.9 or later. Use a new filename if you already have a file called trial.json.

~~~sh
python3 examples/odds-migration/trial.py --example > trial.json
python3 examples/odds-migration/trial.py --input trial.json
~~~

The same NBA game, sportsbook and two moneyline sides must be available at each deadline. Here the analyst checks once a minute from 00:55 through 00:59 UTC. A market update is usable for up to 60 seconds. The game starts at 01:00 UTC.

| Fictional monthly fee | Usable checks | What failed | Projected cost per 1,000 usable checks |
| --- | ---: | --- | ---: |
| $20 | 2 of 5 | Three old markets | $4.63 |
| $30 | 4 of 5 | One HTTP 403 | $3.47 |

Both feeds pass at 00:55 and 00:58. Only the second passes at 00:56 and 00:59. Neither passes at 00:57. These are invented prices and outcomes for the two roles. They say nothing about either vendor’s rates or performance.

**Change the decision.** Set `max_age_seconds` to 120 in trial.json and rerun the second command. The first feed now passes four times. Its projected cost falls to $2.31 per thousand. The second still fails at 00:57 because the refusal arrived before that check. Pick an age limit your application can actually use.

### Is a second odds feed worth paying for?

Your NBA model needs a price at five deadlines. A second feed passes four.
How many of those four did your first feed miss?

From the root of [the source checkout](https://github.com/JacobiusMakes/parlay-api-python), run this fictional replay with Python 3.9+. It uses no key, network or installed package.

```sh
python3 examples/odds-migration/trial.py --demo
```

Look for `candidate_as_backup`. Two checks already had a usable quote,
**two more** now have one, and both feeds miss the 00:57 UTC check.
At that sample rate, 10,800 decisions a month would gain 4,320 usable checks.
A fictional $30 second subscription costs **$6.94 per 1,000 additional checks**.
In this example, increasing the age limit from 60 to 120 seconds lets the first
feed cover all four. With zero extra checks, the cost per thousand shows as
`null`. A free backup that actually fills gaps shows `0.00`.
[Replay the same deadlines with your own responses](#run-your-own-comparison)
before drawing conclusions about either provider. If you keep your primary
subscription, enter the extra monthly cost of adding the candidate in
`candidate.monthly_fee_usd_cents`.

**What would ParlayAPI cost alongside my current feed?** Suppose you fetch one
NBA moneyline board in one US region on every refresh, six hours a day for 30 days.
Budget [one credit per request](https://parlay-api.com/limits), including checks where both feeds agree.

- Every 15 minutes → 720 credits → [Free · 1,000/month](https://parlay-api.com/signup?utm_source=python_sdk&utm_medium=example&utm_campaign=nba_backup_feed&utm_content=every_15m)
- Every minute → 10,800 credits → [Starter · $5/month for 20,000](https://parlay-api.com/signup?tier=starter&billing_interval=month&utm_source=python_sdk&utm_medium=example&utm_campaign=nba_backup_feed&utm_content=every_1m)
- Every 15 seconds → 43,200 credits → [Pro · $20/month for 100,000](https://parlay-api.com/signup?tier=pro&billing_interval=month&utm_source=python_sdk&utm_medium=example&utm_campaign=nba_backup_feed&utm_content=every_15s)

These estimates cover the second feed alone. Include other calls and retries
when you [check your usage](https://parlay-api.com/dashboard/billing).
An on-demand fallback has a different cost and must still arrive before your deadline.

### Run your own comparison

1. [Compare monthly plans for the same schedule](https://jacobiusmakes.github.io/parlayapi-collections/odds-api-cost/). Verify both plans allow the intended use and cover the whole workload. Include other calls, retries and taxes in your budget where applicable. The trial assumes 10,800 scheduled checks per month, equivalent to once per minute for six hours on 30 days. A check is a decision your application makes. It need not trigger a network request.
2. If you need a candidate feed, [open an NBA moneyline project with a free account](https://parlay-api.com/signup?next=%2Fplayground%3Fsport%3Dbasketball_nba%26markets%3Dh2h%26live%3D0%23project&utm_source=python_sdk&utm_medium=migration_guide&utm_campaign=python_feed_trial&utm_content=nba_checks). Review [coverage, access and credit costs](https://parlay-api.com/pricing) before making any keyed requests. Both trial commands work without signup.
3. Use authorized captures for one fixture, one bookmaker and one pregame window. Keep `require_market_clock` true. In each feed’s `responses` array, give every complete response a timezone-aware `received_at` from your collector and its corresponding `capture` object from the example above. Keep non-200 responses. Leave the array empty if nothing arrived. Remove credentials, headers and customer information. Never commit your local file.
4. Set the first decision time with its timezone. Enter whole numbers for `checks` (1 to 100,000), `interval_seconds` (1 to 86,400), `max_age_seconds` (0 to 86,400), `monthly_checks` (1 to one billion) and each fee in US cents (0 to ten billion). Every decision must precede scheduled start.

### Read the result

At each deadline, the latest response received at or before it wins. Tied receipts on one feed are ambiguous and stop the trial. A later error, missing selection or malformed quote supersedes any earlier good price. A quote may serve multiple decisions until it ages out. The comparison uses the market clock, never the bookmaker clock. An update dated after receipt fails that check. A missing response, timeout with no receipt or silence cannot create a new observation.

Read `by_deadline` in schedule order. A failed capture can be diagnosed with the single-packet command above. The projected cost equals 1,000 times the monthly fee divided by monthly decisions times the observed usable fraction, with the full product in the denominator. When no check passes, cost is unknown and the report prints `null`. A missing or malformed trial file exits with code 2. A completed report exits with code 0 even when neither feed passes.

Repeat this on representative games and days. Collector clock errors, unusual slates, partial logs and very small samples can change the comparison. These checks cannot establish supplier latency, actual customer debits or future availability.
