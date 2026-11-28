# SF Hackathon — competition instructions

Read the [game description](02_game-description.md) for the challenge and the
[setup guide](01_README.md) to get started.

## Schedule and rules

The competition runs from **Saturday, 28 November 2026 at 20:00 CET** to
**Sunday, 29 November at 08:00 CET**. The kit and historical data are released
when the 30-minute opening round starts.

| Time since start | Round duration | MW per team, hourly product and side | Orders per team, hourly product and side |
| --- | ---: | ---: | ---: |
| 0:00–0:30 | 30 minutes | 20 | 1 |
| 0:30–4:00 | 60 seconds | 20 | 1 |
| 4:00–8:00 | 30 seconds | 60 | 10 |
| 8:00–12:00 | 20 seconds | 180 | 10 |

The uninterrupted schedule has **1,411 rounds**. Each round’s limits are set
at its start. The elapsed-time clock continues during pauses.

Final rankings use only total PnL in EUR. Organisers post updates on game
rules, settings, deadlines and outages in `#announcements` on Discord.

## Links and credentials

| Item | Where to find it |
| --- | --- |
| Game API | `https://hackathon.ana.secfo.dev` |
| API reference | [Interactive API docs](https://hackathon.ana.secfo.dev/docs) |
| Standings | [Live standings](https://hackathon.ana.secfo.dev/) |
| Help and replacement keys | `#ask-for-help` on Discord |

Send your shared game key in one `X-API-Key` header. Check it with
`GET /api/team`. Use one order writer per team and keep keys private.

## Your first session

Run `python first_session.py run` after [setup](01_README.md). The exercise checks
your key, downloads history and **replaces your team’s book for one round**
with two sample orders of up to 1 MW each. Run it before starting your strategy.

The [client guide](04_client-guide.md#first-session) shows how to retrieve the
receipt and results. To explore the data first, [download history](04_client-guide.md#download-historical-data)
on its own.

## Orders and limits

Read `products` and `order_constraints` from the brief for each round.
Game status also reports the limits in `current_round.order_limits`.
An order has `delivery_utc`, `side`, `price_eur_mwh` and `volume_mw`.

- Set each buy order’s maximum price or sell order’s minimum price within
  `price_floor_eur_mwh` and `price_cap_eur_mwh`, inclusive.
- Add submitted MW separately for buys and sells on each product. Use
  `max_buy_mw_per_product` and `max_sell_mw_per_product` for the sums, and
  `max_orders_per_side_per_product` for the order counts. Every row counts.
- Each team can submit **300 accepted books in the opening round** and **60
  in each later round**, including replacements and empty withdrawals.

### Submit or replace orders

Read `GET /api/game/orders?round_id={round_id}` for the current book and
revision. Use `PUT` on the same URL with a new `submission_id`, the current
`expected_revision`, and the **complete** `orders` list. Submit an empty list
to withdraw the book. The last accepted book at the deadline goes to auction.
Submit a new book for each round you want to trade.

If the outcome of a write is uncertain, retry the same round ID, submission
UUID, expected revision and payload. An accepted retry returns the original
receipt and counts as the same submission. Read current orders to check for
a later replacement.

## Competition timing

Each round is one simulated delivery day. API timestamps and delivery dates
use UTC. Compute real time remaining from `submission_deadline` minus
`server_time` in the same status response. Brief preparation counts toward
the round duration. The server must accept your order book before the deadline.

Near the scheduled end, public standings and the Team PnL graph freeze until
organisers publish the final results, while your own PnL and fills remain available.

## Working with data and results

- [Data reference](05_data-reference.md) for historical files, live fields and
  release cutoffs.
- [Scores and standings](04_client-guide.md#read-scores-and-standings) for team PnL
  and rank. Use `get_team_results(round_id)` for your fills.

## Connection problems and retries

See the [per-key request limits](04_client-guide.md#response-types-and-request-limits)
and [retry guidance](04_client-guide.md#handle-retries-and-errors).

For technical help, post in `#ask-for-help`. Include the API path, error code,
approximate UTC time and round UUID. Remove keys and signed download URLs.
