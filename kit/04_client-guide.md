# SF Hackathon Python client

## First session

After [setup](01_README.md), run the exercise from the kit folder.

```sh
python first_session.py run
```

Enter your key at the prompt or set `SF_HACKATHON_API_KEY` in your environment.
The exercise downloads history and **replaces your team's book for one round**
with two sample orders of up to 1 MW each. Use `--data-dir PATH` to change the
history folder. The receipt includes the round ID for retrieving results.

```sh
python first_session.py results --round-id ROUND_UUID
```

## Submit orders

Use `https://hackathon.ana.secfo.dev` as `BASE_URL` and check that the round
is open before submitting.

```python
from sf_hackathon_client import GameClient, Order, SubmissionRequest

with GameClient(BASE_URL, API_KEY) as client:
    status = client.get_game_status()
    round_id = status["current_round"]["id"]
    brief = client.get_round_brief(round_id)
    current = client.get_orders(round_id)
    request = SubmissionRequest(
        expected_revision=current["revision"],
        orders=(
            Order(
                delivery_utc=brief["products"][0],  # use this round's products
                side="buy",
                price_eur_mwh=75.0,  # Check the brief's price bounds.
                volume_mw=1.0,
            ),
        ),
    )
    receipt = client.submit_orders(round_id, request)
```

Each submission replaces your team's **complete book** for that round. An empty
`orders` tuple withdraws it. Use the current book's `revision` as
`expected_revision` and keep the same `SubmissionRequest` and round ID across
retries. The API returns the original receipt for an accepted retry.

Follow the [competition order limits](03_competition-start.md#orders-and-limits).
Use finite real numbers for prices and nonnegative volumes. NumPy real scalars
work too.

## Run the toy bot

[examples/simple_bot.py](examples/simple_bot.py) polls every five seconds for a
new open round, reads its brief and released data, submits random 1 MW orders,
and repeats. Replace the calculation in `play_round` with your strategy.

Set `SF_HACKATHON_API_KEY` in your local environment and start the bot.

```sh
python -m examples.simple_bot
```

The bot logs API errors and moves on to the next round. Run one order writer
per team. For a continuing strategy, track deadlines and save uncertain
submissions so you can reconcile them after a restart.

## Read live inputs

```python
forecasts = client.get_forecasts()
notices = client.get_outage_notices()
quotes = client.get_commodity_quotes()
```

These calls default to one delivery date. Supply `delivery_from` (inclusive)
and `delivery_to` (exclusive) for a range of up to three UTC dates. For
commodity quotes, these are maturity dates. See the [feed fields](05_data-reference.md#detailed-live-feeds).

## Read day-ahead curves

```python
curves = client.get_day_ahead_curves()
```

Use `days[].available` to check release status. Supply `delivery_from` and
`delivery_to` to select a single day. Each entry in `products` contains
parallel price, supply and demand arrays. See the [curve fields](05_data-reference.md#day-ahead-curves).

## Read a commodity curve

```python
gas = client.get_commodity_curve("gas")
coal = client.get_commodity_curve("coal")
co2 = client.get_commodity_curve("co2")
```

Each call returns the latest published quote run for one commodity. Use
`trade_date` to identify the run and `rows` for its maturity prices. Select up
to 365 UTC maturity dates with `delivery_from` and `delivery_to`.

## Read released round data

`get_round_data()` returns the latest published delivery day and its two
predecessors. Supply `delivery_from` (inclusive) and `delivery_to` (exclusive)
to select up to three UTC dates.

Check availability flags before using prices or PnL. Refetch incomplete days
as more products are released. See the [hourly data fields](05_data-reference.md#released-hourly-data).

## Read scores and standings

```python
score = client.get_score()
board = client.get_leaderboard(limit=100, offset=0)
print(score["released_pnl_eur"], score["rank"], score["provisional"])
```

Teams appear in standings after their first accepted book. When `frozen_at`
is set, `get_leaderboard()` returns the last public standings and `get_score()`
keeps updating your own PnL with `rank=None`. Your final PnL and fills are
available at Finalize. Final standings appear when `results_published_at` is set.
Pass `reference_round_id=round_id` to read a round's game after a game switch.

## Download historical data

```python
from pathlib import Path
from sf_hackathon_client import download_history

summary = download_history(client, Path("history"))
print(summary)
```

History is available from the start of round 1. `download_history` verifies
the ZIP and extracts it under `history/<archive SHA-256>/`. It reuses a
verified local copy.

For a manual download, call `get_datasets()` and fetch `archive.url` directly
from storage. Verify its SHA-256 before unpacking. Send the game key only to
the game API. Keep the download URL private and contact support if it expires.

## Handle retries and errors

The client retries temporary network errors, proxy `429`, `502`, `503`, `504`
and data that is still being prepared, subject to its retry limit and capped
`Retry-After`. Inspect `status_code`, `code`, `retry_after` and `details`
on `APIError`.

| Response | Action |
| --- | --- |
| `401` or `403` | Check the API URL, key and team permissions. |
| `404` on brief or results | Refresh game status. The round or its results may still be pending. |
| `409 round_not_ready` | Respect `Retry-After` and recheck the deadline. |
| `409 revision_conflict` | Read the current book before replacing it. |
| `409 submission_id_conflict` | Reconcile the request associated with that ID. |
| `409 game_not_active` or `round_closed` | Reconcile the original request against its original round. |
| `409 round_voided` | Refresh recovery history and move to the announced round. |
| `422` | Correct the orders or narrow the requested data window. |
| `429 submission_limit_reached` | Stop submitting for that round. |
| Other `429` | Respect `Retry-After` and slow down across the team. |
| `503 maintenance` | Wait the full `Retry-After` between calls, then check game status. |

After a timeout on a write, retry the original `SubmissionRequest` against
the same round.

In the unlikely event of a database rollback, `game.history_revision` in game
status increases. Previously released results may change. Use `get_recoveries()`
to find the affected rounds and reload any cached results for those rounds.

For short rounds, use timeouts and retries that fit the remaining round time.

```python
with GameClient(api_url, api_key, timeout=2.0, max_retries=1, max_retry_delay=1.0) as client:
    status = client.get_game_status()
```

Defaults are a 10-second timeout, two retries and a three-second cap on retry
delays. The timeout applies to individual network operations. Check the server
deadline before submitting.

## Read game status

`get_game_status()` returns `game.state` and the current round. Submit orders
while the current round is `open` and its deadline is still ahead.

`pause_requested` means the game will pause after the current round finishes.
The round keeps its deadline. In `paused`, new rounds wait for an organiser
to resume the game. See the [API reference](https://hackathon.ana.secfo.dev/docs)
for the full status response.

## Response types and request limits

The client returns dictionaries and lists with the API's field names.
Timestamps become timezone-aware `datetime` values. Delivery day fields and
date bounds become `date` values.

Each key allows 10 requests/second combined (burst 20), including at most
5 market-data reads/second (burst 10) and 1 write/second (burst 2), with four
concurrent requests. Teammates share the key's allowance. Briefs, forecasts
and results count as market data. Status and own-order reads count toward
the combined allowance.
