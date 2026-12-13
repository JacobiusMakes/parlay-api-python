# Check a moneyline migration against saved responses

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
