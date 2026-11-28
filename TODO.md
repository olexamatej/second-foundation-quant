# TODO

## Kickoff: organisers' rules (verified from `kit/` & `manifest.json`)
Write each answer into the adapter (`score()`, `selfcheck()`) as soon as it arrives.

- [x] **Clearing rule:** **Uniform price** day-ahead auction (`kit/02_game-description.md`, `kit/05_data-reference.md`). First price where `cumulative_supply_mw >= cumulative_demand_mw`, or if crossing falls on a buyer's step, the highest price below it. **Team orders enter the curves and can shift the DA clearing price.**
- [x] **Units:** Power/forecasts/capacities/auction volumes in **MW**, energy in **MWh**, electricity prices/spreads in **EUR/MWh**, PnL in **EUR**, gas/coal in **EUR/MWh thermal**, CO2 in **EUR/tonne**. Auction is **hourly** (24 products/UTC day, so 1 MW × 1 h = 1 MWh); settlement is **15-min**, and the hourly realised price is the **mean of its four 15-min prices**. `PnL = signed filled MWh × (realised − DA)` (buys positive, sells negative).
- [x] **Fees:** **No explicit trading/order fee** in the PnL formula. Implicit cost comes from **DA curve price impact** + **settlement/balancing impact** (team orders are not physically delivered and can affect grid balancing cost; exact settlement rules are undisclosed).
- [x] **Negative prices:** **Yes, possible** (solar/wind bid around zero or negative). Limit prices must lie within `[price_floor_eur_mwh, price_cap_eur_mwh]` from each round's brief; settled with the same linear `signed MWh × (realised − DA)` formula.
- [x] **Intraday:** **No — day-ahead auction only.** One round = one delivery day (24 hourly products); filled positions settle automatically at the realised price.
- [x] **Score:** **Total cumulative PnL in EUR** over the whole period (plain PnL, no risk penalty). Voided recovery days (`voided_by`) are excluded. Public standings freeze near the end (`frozen_at`), while `get_score()` keeps updating own PnL (`rank=None`).
- [x] **Data:** **Synthetic power market.** History (`data/history/<sha256>/`, `2023-01-01` to `2025-01-01` UTC, cutoff `2024-12-31T12:00:00Z`) is a **zero-team baseline** across 9 Parquet categories (`forecasts`, `outlook_15m`, `outlook_hourly`, `prices_hourly`, `prices_15m`, `day_ahead_curves`, `base_truth_15m`, `thermal_notices`, `commodity_quotes`). Live API data includes all teams' orders and impact.
- [x] **Constraints:** Runs on own laptop (no server RAM/runtime/import caps). **Hard per-round order caps** (HTTP 422 on violation; read from `brief["order_constraints"]`):
  - `0:00–0:30` (30 min round): **20 MW**/product/side, **1 order**/product/side, **300** accepted books.
  - `0:30–4:00` (60 s/round): **20 MW**/product/side, **1 order**/product/side, **60** accepted books/round.
  - `4:00–8:00` (30 s/round): **60 MW**/product/side, **10 orders**/product/side, **60** accepted books/round.
  - `8:00–12:00` (20 s/round): **180 MW**/product/side, **10 orders**/product/side, **60** accepted books/round.
  - **Shared API rate limits per team key:** 10 req/s combined (burst 20), max 4 concurrent; 5 market-data reads/s (burst 10); 1 write/s (burst 2). **One order writer per team.**
- [x] **Live schedule & rounds:** Sat 28 Nov 2026 **20:00 CET** – Sun 29 Nov **08:00 CET** (12 h), **1,411 rounds** uninterrupted (no offline private test file; elapsed-time clock continues during pauses).
- [x] **Submission:** REST API `https://hackathon.ana.secfo.dev` (`X-API-Key`), via `kit/sf_hackathon_client` (`GameClient`). `GET /api/game/orders?round_id=...` for `revision`, then `PUT /api/game/orders?round_id=...` with `submission_id` (UUID), `expected_revision`, and complete `orders` list (empty list withdraws). Deadline = `submission_deadline − server_time` from the same `get_game_status()` response.
