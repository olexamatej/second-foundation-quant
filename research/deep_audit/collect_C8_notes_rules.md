# collect_C8: note-mcp state, game rules, levers and feeds vs bot usage

Collected 2026-11-29 ~01:45 UTC (02:45 CET, 60 MW phase). Read-only. No bot/, systemd, git or note-mcp writes.
Sources are cited as file paths. Facts first; opinions only in section D.

---------------------------------------------------------------------------------------------------

## A. note-mcp shared notes

### A0. Access status: NOT REACHABLE, so the notes were NOT read directly
- I loaded the tools via ToolSearch 6 times (queries "note", "note-mcp", "+note-mcp", "list notes ...", plus a
  guessed `select:` name), with waits of about 20 s between some tries.
- Harness reported the server as failed: first `CONNECT_TIMEOUT` ("Version negotiation probe timed out after
  5000ms"), later `EHOSTUNREACH`. No `mcp__note-mcp__*` tool ever appeared, so I could not call list/read.
- Cause, from the repo: `AGENTS.md` ("VM outage" banner) says the VM `sf-hackathon` (10.77.42.1, via WireGuard)
  has been down since 2026-11-28 23:45 UTC, and lists note-mcp (`note-mcp.lufy.cz`) as down with it. `research/strategies.md`
  line 3 says the same ("`sf-live-status` ... od 2026-11-28 23:45 UTC nedostupné spolu s VM"). Memory
  `sf-live-bot-local` dates the outage ~23:50 UTC. The VM has been down about 2 h as of this collection.
- So I have not seen any of: `sf-live-status`, `sf-restart-2300`, `sf-alerts`, `sf-plan-noc`, `sf-lag1-gate`. Anything
  after ~23:45 UTC that was written there is invisible to me (including notes written between 23:45 and the outage).
- What is below is reconstructed from local mirrors. Treat it as SECONDARY. Do not assume it matches the notes' current text.

### A1. What the local sources say about the notes (names, roles)
From memory file `note-mcp-shared-coordination` (user's auto-memory):
- note-mcp is the cross-thread coordination channel: `sf-live-status` (shared state, every thread appends its own section),
  `sf-restart-2300` (approved deploy plan), `sf-pitfalls`, `sf-alerts`, `sf-plan-noc`, per-topic notes such as `sf-lag1-gate`.
- The user asks for findings to be written there; work left only in chat is lost.
- `save_note` replaces the whole note. **`sf-live-status` was already clobbered twice by foreign writes.** Rule: read immediately
  before writing, resend the full body, or use a dedicated note and leave a pointer line.
- Notes live server-side, not on disk.

### A2. `sf-pitfalls`: mirrored verbatim in `research/pitfalls.md` ("Přeneseno z note-mcp `sf-pitfalls`", 28.11.2026 20:22 CET)
Operations:
1. Two order writers (a Hetzner `sf-harness live` `spread_blend` book, 24 orders, rev 2, at 20:10 CET; our bot overwrote it at 20:15). Server keeps only the last book.
   Only service `sf-bot` on the main machine writes orders.
2. Bot died with the agent turn (`setsid nohup` not durable; nothing ran 20:15–20:19). Launch only via `systemd-run --user --unit=sf-bot`.
3. The key belongs to one thread. Only the thread holding key and permission restarts the bot.
4. Hot reload: a change to `bot/strategy.py` takes effect next round; a broken file means an empty book (0 PnL). Write new versions to a side file, switch after the gate.

Backtest and numbers:
5. `bot/backtest.py` does not model self-impact. v0 numbers at 60/180 MW are inflated; valid only at 20 MW, and slightly optimistic there.
6. v0 +412 vs +364 EUR/day come from two backtests, both in-sample in rule choice (lookback 60 d, |t| ≥ 3). An order of magnitude only.
7. History is zero-team; live prices contain the other teams. History impact and edge = upper bound of edge, lower bound of cost.

Strategy:
8. Self-impact on realised: our undelivered volume is system imbalance, ~0.0195 EUR/MWh per MW against us; with DA impact ~0.0086, about 0.028 total.
   At 180 MW ~5 EUR/MWh, more than the mean hourly edge. Optimum ≈ 17.6·|edge| MW.
9. Cap/floor (price-taker) orders under herding (1,000 MW same side): taker −13.7M vs limit +1.0M (180 MW, 2 yr). Use `limit_price` from `bot/impact.py`.
10. Forecast error is nearly unpredictable ex ante (OOS R² 0.00–0.04). Edge sits in systematic biases (wind +549 MW, thermal −727 MW, load shape F4, run revisions), not in provider choice.
11. Time zones: `market_tz` is UTC, bot logs local hours, hourly biases in the notes are UTC.
Docs: 12. scripts in `/tmp` vanish; 13. `save_note` overwrites the whole note.

### A3. State that I can verify locally (as of ~01:43 UTC), not from the notes
Deployed config. `bot/strategy.py` (read by me): label `v2rs-kguard-nosolar-thermal-nuc-h13-nonight` (this is also the `strategy` field in the last `bot.jsonl` rows).
- Core chain: v2 (ridge on gate outlook + feeds extras) → v2r (+lag1) → v2rd (limits priced off D̂ + trailing DA−D̂ bias) → v2rb (drift shift K=0.5, half-life 10 d, cap ±15) → v2rs (split ladder).
- v2rs: Ŝ side/size q = min(cap, |Ŝ|/(2·K_REAL)), K_REAL = 0.0195. With n ≥ 2 orders, round(n·0.5) tranches carry half the volume at limits 20 EUR/MWh more aggressive; the rest sit on the plain ladder. H13: when |Ŝ| < 13 the aggressive half is only 10 EUR over (deployed under Tier B, live t 2.4, hist t 1.4).
- Flags in `strategy.py`: `FUEL_LIMITS=False`, `WIND_LEVEL=False`, `THERMAL_MERIT=True` (nuclear returning-outage adjustment), solar geometry OFF (`SF_V2RB_SOLAR=0`, live t −1.72), **`NIGHT_OFF_UTC = {0..5}`: no orders for delivery hours 00–05 UTC at any cap** (since ~00:48 UTC; lead's decision, `research/sf180_search/REPORT.md`).
- Bot: `systemctl --user is-active sf-bot` = `active`. Running locally since the VM died (memory `sf-live-bot-local`). Last log rows 01:42 UTC: 180 orders/round (18 hours × 10), net −1080 MW (all short at 60 MW cap), decide 0.5–1.1 s, left_s ~24, no errors.
- Standing (`runs/live/leaderboard.jsonl`, last row 01:42:51 UTC, as_of sim-day 2026-06-20): **rank 8 of 21, PnL +1,577,568 EUR; leader Els Quantre Fantàstics 2,743,097; #2 2,476,330; #3 2,319,301; #4 2,276,418; #5 1,845,153.** Gap to #1 ≈ 1.17M; to #5 ≈ 0.27M. Rank went 7 → 8 → 8 in the last 4 minutes.
- Recent daily PnL (`pnl.jsonl`): sim-day 06-19 +17.5k (fill 0.61, hit 0.77); 06-20 −1.8k (fill 0.22, hit 0.71).
- Open alerts (`runs/live/alerts.log`, 179 lines; tail): `pnl_drop day=2026-06-08 pnl=−46,418 < −3x median 12,958` (01:37, resolved 01:38); `rank_drop rank 8 vs best 6 in last hour` (01:40); `pnl_sum10 −82,393 EUR through 06-17` (01:42, resolved 01:42:50). Alerts are noisy and self-resolving.

Decisions/rules in force (from memory files, i.e. user-stated, not from the notes):
- `sf-no-live-without-ok`: an order-writing change goes live only after the user's explicit yes for that change; test on data across regimes first. Two unapproved live flips (night-off at 00:08 UTC, later a v2a_pure_fast recommendation) already burned the user.
- `sf-pass-tiers`: Tier A (direction/model/size) = hist 550 d paired t ≥ 2 AND live not worse AND ex-top-5 > 0. Tier B (small bounded tweak) = same sign hist+live, combined z=(t_hist+t_live)/√2 ≥ 2.
- `sf-no-recent-window-flips`: no reversing a knob (lag1) on a recent window or proxy; `research/sf_r3` tested lag1 and said keep ON (history −476k with it OFF).
- `sf-find-fixes-not-kills`: on bad results, search and test fix candidates in both phases, report best with honest t-stats.
- `sf-crowd-tax-status`: "crowd eats Ŝ edge at 60 MW (K≈−0.029/MW)" has only INDIRECT support (`research/sf_r4_br`); direct tests null (sf_r4_cr K≈0; spread~Ŝ+net coef −0.001; edge by crowd-agreement quartile flat at 60 MW); Ŝ_eff = Ŝ − 0.029·net_hat KILLED (`sf_r5_nh`). The "180 MW book turns negative" projection is a circular proxy. Settle on the first ~10 settled 180 MW days with the pre-registered check in `sf_r5_nh/README`.

Plans for 180 MW (from `research/sf180_search/REPORT.md`, ~01:00 UTC; NOT from `sf-plan-noc`, which I could not read):
- Keep 00–05 UTC off at 180 MW (full book vs off: −6.7..−8.9k/day at crowd ×1, −15..−25k at ×2/×3). Halving the block loses too.
- Size cap is **OPEN** and not part of the night change: Qmax 90 vs 180 is −3.3/−0.4/+1.9k at K .0087/.0195/.028 with crowd ×1 (t ≈ n.s.), but +4.4..+9.6k at crowd ×1.68 and +12..+17k at ×2.36; Qmax 60 similar. Calibrated worlds: crowd ×1.68–×2.36 (from the 20→60 MW crowd growth of ×3.36 with realised damage ≈ 0.68 of linear). In those worlds every Ŝ-following book loses at any size. The PnL is a linear-K proxy, not re-cleared with `bot/impact.clear_with_order`.
- AGENTS.md: ~75–80% of the remaining score is the 180 MW phase; 20 MW results are not decision evidence.
- Newer commits (git log): `rivals_60` (final 60 MW crowd estimate N_sell~1.2, N_buy~2, P(adapt)~0.8; dashboard down since 00:59), `sf_r6_pv` (provider skill-tilt KILL), `sf_r6_un` (uncertainty size cut KILL: live t −1.1, hist t −4.6), `sf_r6_th` (thermal scale-up KILL), `sf_shadow` (offline shadow logger C6/F20/E_nlrw). Other directories `sf_r6_180`, `sf_r4_br`, `cand180`, `impact180` also exist.

Disagreements visible in the local record (not in notes):
- Night block: history (550 d, no crowd) says OFF is t −4.1 (loses); live 60 MW data to sim 02-10 says OFF is right (full book − off ≈ −2k/day, t −2.2..−2.4); 20 MW live shows the block earned money. Month proxy PnL of the block: Aug −105k, Sep −65k, Oct −112k, Nov −48k, Dec +61k, Jan +5k, Feb(1–10) −121k. Per the lead it fails both Tier A and B (opposite signs hist vs live) yet was deployed by the lead's decision.
- Crowd-tax: indirect-only evidence vs direct nulls (see above).
- Hist vs live on the same-window recommendation: v2a_pure_fast was recommended after a one-window audit but killed by `sf_oos_adaptive` (t≈0.6) and by my predecessor's March 2025 replay (t≈0.1).

---------------------------------------------------------------------------------------------------

## B. Game rules (from kit/*.md, kit/sf_hackathon_client, examples)

### B1. Concept
- Synthetic day-ahead power market. One round = one simulated delivery day (24 hourly products, UTC). Trade "DA vs realised":
  `PnL = signed filled MWh × (realised price − DA price)`; buys positive, sells negative. Example in docs: buy 10 MW @80, settle 75 → −50 EUR; selling earns +50.
- No explicit fee. Implicit costs: DA price impact and the (undisclosed) settlement effect of undelivered team volume.
- Score = **total cumulative PnL in EUR over the whole period** (plain, no risk penalty). Only EUR PnL ranks.

### B2. Auction clearing
- Hourly auction. Consumers, producers and players bid; clearing price is where supply and demand curves cross; **every cleared participant receives the uniform price**. Team orders are part of the curves; large ones can shift the price.
- Curves are step functions over distinct bid prices. `cumulative_supply_mw` = MW offered at or below price (rising); `cumulative_demand_mw` = MW bid at or above price (falling).
- Rule: clearing price = first price where `supply ≥ demand`; if the crossing falls on a buyer's step, the highest price below it. Cleared volume = the smaller of the two curves at that price. (Repo reconstruction `bot/impact.py:clear` reproduces 100.00% of 17,544 historical hours in price and volume — `research/impact.md`.)
- Supply: solar/wind around zero (possibly negative), nuclear slightly positive, other thermal well above (driven by commodity prices). Demand: most load inflexible and bids the maximum price; some flexible, lower.
- A limit order: buy up to X MW at or below p, or sell up to X MW at or above p. Fills may be full, partial or none (docs don't give the pro-rata/tie rule at the margin).
- Prices rounded to 0.0001 EUR/MWh, volumes to 1 kW in the curve feed.

### B3. Settlement and what realised depends on
- Settlement every 15 min; **hourly realised = mean of the four 15-min prices**. Live settlement/PnL are released only after the whole hourly product ends (`realised_available`, `pnl_available`; value can be null if the auction had no clearing price).
- Docs (`02_game-description.md`, "Settlement"): "Energy must be physically delivered, and keeping the grid balanced has a cost. **Your orders are not physically delivered, so they can affect it. The exact rules are not disclosed; working them out is part of the challenge.**"
- `05_data-reference.md`: historical settlement is a **zero-team baseline**; **"Live outcomes include price impact from teams' orders."** Live `realised_fundamentals` uses the running game's outcomes and "can differ from the zero-team baseline".
- So: **yes, team positions can affect both the DA price (via the curves) and the realised/balancing price (undisclosed)**. The kit gives no formula. Team estimate (repo-derived, not official): realised moves ~0.0195 EUR/MWh per MW of unfilled team position (`research/discovery.md`, from zero-team regression), DA ≈ 0.0086 per MW (measured on curves), total ≈ 0.028. Live check `research/sf_r4_br` finds K≈0.029 in the residual vs decoded team net, but direct tests are null (see A3). The unresolved question is whether a filled team position moves realised price at all and with what coefficient.
- Zero-team model of realised (R² 0.93 hourly): spread ≈ −0.0195·(solar surprise) −0.0191·(wind) +0.0211·(load) −0.0100·(thermal) per MW (`bot/features.py:SPREAD_PER_MW`).
- Dispatch note: renewable "realised" is "available before dispatch and curtailment"; `demand_mw` is inflexible load only.

### B4. Schedule, rounds, caps (`03_competition-start.md`)
- Competition runs Sat 28 Nov 2026 20:00 CET to Sun 29 Nov 08:00 CET (12 h). Kit and history released when the 30-minute opening round starts. 1,411 rounds on the uninterrupted schedule. Each round's limits are set at its start. The elapsed-time clock continues during pauses.

| elapsed | CET window | round length | MW/product/side | orders/product/side | rounds |
|---|---|---|---|---|---|
| 0:00–0:30 | 20:00–20:30 | 30 min | 20 | 1 | 1 |
| 0:30–4:00 | 20:30–00:00 | 60 s | 20 | 1 | 210 |
| 4:00–8:00 | 00:00–04:00 | 30 s | 60 | 10 | 480 |
| 8:00–12:00 | 04:00–08:00 | 20 s | 180 | 10 | 720 |

- (My arithmetic: 1+210+480+720 = 1,411 ✓.) In UTC the 180 MW phase starts 03:00 UTC and the game ends 07:00 UTC.
- Accepted books: **300 in the opening round, 60 per later round**, including replacements and empty withdrawals. `429 submission_limit_reached` → stop for that round.
- Orders: `delivery_utc`, `side`, `price_eur_mwh`, `volume_mw`. Price within `[price_floor_eur_mwh, price_cap_eur_mwh]` inclusive (from the brief). MW is summed separately for buys and sells per product against `max_buy_mw_per_product` / `max_sell_mw_per_product`; `max_orders_per_side_per_product` limits counts; every row counts. Finite real prices, non-negative volumes.
- **Both sides on the same product are allowed by the schema** (separate caps and counts per side). The docs do not say whether a buy and a sell from the same team on one hour are netted or restricted.
- Submission: `GET /api/game/orders?round_id=` for the current book + `revision`; `PUT` the same URL with a new `submission_id` (UUID), `expected_revision` and the **complete** `orders` list (empty = withdraw). The **last accepted book at the deadline** goes to auction. Retrying an uncertain write: same round ID, UUID, revision, payload → original receipt returned, counted as one submission.
- A book is per round; a new book must be submitted for each round traded. The server must accept the book before the deadline; brief preparation counts toward round time. Real time left = `submission_deadline − server_time` from the same status response.
- Rate limits per key: 10 req/s combined (burst 20), of which ≤ 5 market-data reads/s (burst 10) and 1 write/s (burst 2), 4 concurrent. Briefs, forecasts and results count as market data. Teammates share the allowance. Use one order writer per team.

### B5. Information structure
- Simulated auction gate = **12:00 UTC on the day before delivery** (D−1). Each briefing holds only what was known at the gate; results and past rounds are released as days play out (so when D's round opens, D−1 hours 00–11 UTC have settled; D−1 12–23 are not yet; the full settled day is D−2, per `SETUP_DECISIONS.md` D3 — the repo's reading, the docs only say settlement is released after the whole hourly product ends).
- Several independent forecast providers (not equally good/everywhere). They issue runs 17, 9 and 1 hours before the gate; the outlook uses the latest run.
- Planned and unplanned outages exist; announced ones appear in the briefing. Notice revisions: select the highest `version` per `event_id` BEFORE filtering by interval or summing.
- History: about two years (`2023-01-01` to `2025-01-01`, cutoff `2024-12-31T12:00Z`), zero-team baseline, 9 parquet categories. Live: the game replays further days (the live sim is currently around 2026-06-22).

### B6. Status, voids, recoveries, freeze
- `get_game_status()` → `game.state` (active/paused/finished...), `current_round` (id, state open, `submission_deadline`, `order_limits`), `pause_requested` (game pauses after the current round; the round keeps its deadline; in `paused` new rounds wait for an organiser). `server_time` in the same response.
- **Voided days**: `days[].voided_by` populated = recovery day **excluded from team PnL**. `409 round_voided` → refresh recovery history (`get_recoveries()`) and move to the announced round. DB rollback increases `game.history_revision`; earlier released results may change; reload cached results for affected rounds.
- **Standings freeze**: near the scheduled end public standings and the Team PnL graph freeze (`frozen_at`) until organisers publish final results; `get_leaderboard()` returns the last public standings; `get_score()` keeps updating own PnL with `rank=None`. Final PnL/fills at Finalize; final standings when `results_published_at` is set. Teams appear in standings after their first accepted book. `reference_round_id` reads a round's game after a game switch. No explicit freeze time in the docs ("near the scheduled end").
- Error table: 401/403 key; 404 brief/results pending; 409 `round_not_ready` (respect Retry-After); `revision_conflict`; `submission_id_conflict`; `game_not_active`/`round_closed`; 422 bad orders; 429 `submission_limit_reached`; 503 `maintenance`.
- Announcements on Discord `#announcements` (rules, settings, deadlines, outages). Replacement keys on `#ask-for-help`.

### B7. Endpoints and fields available at decision time (client methods in `kit/sf_hackathon_client/client.py`)
| route / method | content |
|---|---|
| `GET /api/team` `get_team()` | team identity / key check |
| `GET /api/game/status` `get_game_status()` | `game.state`, `game.history_revision`, `current_round.{id,state,submission_deadline,order_limits}`, `pause_requested`, `server_time` |
| `GET /api/game/brief?round_id` `get_round_brief()` | `delivery_day`, `products` (24 hourly starts), `product_ends`, `simulated_gate_at`, `outlook` (opening gate outlook per product), `order_constraints` (`price_floor_eur_mwh`, `price_cap_eur_mwh`, `max_buy_mw_per_product`, `max_sell_mw_per_product`, `max_orders_per_side_per_product`) |
| outlook columns | `solar_<prov>`, `wind_<prov>`, `load_<prov>` (forecaster_1..4; MW), `solar_installed_mw`, `wind_installed_mw`, `thermal_announced_mw` |
| `GET /api/game/data` `get_round_data(delivery_from, delivery_to)` | latest released day + 2 predecessors (≤3 UTC dates): `outlook`, `market[]` (`delivery_start`, `day_ahead_price_eur_mwh`, `settlement_price_eur_mwh`, `spread`, `day_ahead_volume_mw`, `realised_available`), `realised_fundamentals[]` (`solar_mw`, `wind_mw`, `demand_mw`, `thermal_available_mw`, `realised_available`), `own_results[]` (`net_energy_mwh`, `pnl_eur`, `pnl_available`), `days[]` (`delivery_day`, `source_round_id`, `available`, `complete`, `data_version`, `voided_by`), `window_summary` (`released_pnl_eur`, `complete`, `pending_products`) |
| `GET /api/game/forecasts` `get_forecasts(delivery_from, delivery_to, as_of_round_id, as_of_simulated_at)` | rows: `technology` (solar/wind/load), `forecaster`, `create_date_utc`, `value_date_utc` (15-min start), `value_mw`; all runs ≤ cutoff, 15-min resolution; ≤ 3 UTC dates |
| `GET /api/game/outage-notices` `get_outage_notices(...)` | rows: `event_id`, `unit_id`, `version`, `published_utc`, `start_utc`, `end_utc`, `unavailable_mw` |
| `GET /api/game/commodity-quotes` `get_commodity_quotes(...)` | rows: `commodity` (gas, coal, co2), `trade_date`, `delivery_date` (maturity), `price` (EUR/MWh thermal; CO2 EUR/t) |
| `GET /api/game/commodity-curves?commodity=` `get_commodity_curve("gas")` | latest published run per commodity, ≤ 365 maturities: `trade_date`, `rows` |
| `GET /api/game/day-ahead-curves` `get_day_ahead_curves(delivery_from, delivery_to)` | per product: parallel `price_eur_mwh`, `cumulative_supply_mw`, `cumulative_demand_mw`; **includes team orders**; released once a day's round settles; `days[].available`. Defaults to the latest published day if settled, else the preceding one |
| `GET /api/game/orders?round_id` `get_orders()` / `PUT` `submit_orders()` | current book + `revision`; replace complete book |
| `GET /api/game/team-results?round_id` `get_team_results()` | own fills per order/product for a round (client text: "your fills") |
| `GET /api/game/results?round_id` `get_results()` | round results |
| `GET /api/game/score` `get_score()` | `released_pnl_eur`, `rank`, `provisional`, cumulative PnL (active game) |
| `GET /api/game/leaderboard` `get_leaderboard(limit, offset)` | public standings; frozen near the end |
| `GET /api/game/recoveries` `get_recoveries()` | voided/recovery history |
| `GET /api/datasets` `get_datasets()` | historical ZIP URL, SHA-256, expiry, coverage |
- Historical ZIP: `forecasts`, `outlook_15m`, `outlook_hourly`, `prices_hourly`, `prices_15m`, `day_ahead_curves`, `base_truth_15m`, `thermal_notices`, `commodity_quotes`.
- Not available to teams (per docs): other teams' orders directly; intra-round info on others; only aggregates via post-settlement curves. The `kit/examples/simple_bot.py` toy: polls status every 5 s, reads brief + `get_round_data`, submits random 1 MW orders for every product, one side chosen randomly, price uniform between floor and cap.
- Unknowns not answered by the docs: exact balancing/settlement price formula; exact floor/cap values per phase (read from brief; repo reports "price_floor/price_cap" exist but I did not see values); exact freeze time; fill allocation at the marginal price; whether a team's own buy and sell on one hour interact.

---------------------------------------------------------------------------------------------------

## C. Levers and feeds vs bot usage

Verification method: I read `bot/strategy.py`, `strategy_v2rs.py`, `strategy_v2rb.py`, `strategy_v2.py` (ladder), `strategy_v2rd.py`, `run.py`, `features.py` and grepped the rest of `bot/` for each field/method. "Live path" = what decides the order book each round.

### C1. Order levers the rules allow
| # | lever | rule allows | live bot | status |
|---|---|---|---|---|
| 1 | Orders per product-side up to 10 (curve-shaped ladders) | 10 from 00:00 CET; 1 before | `v2.ladder` makes up to n = 10 tranches (`m = min(n, q // 1 MW)`), 180 orders/round at 60 MW now (18 hours × 10) | **USED** |
| 2 | Ladder shape (spacing, price per tranche) | free | tranche i at `D̂ + sgn·(\|Ŝ\| − 2·K_REAL·(i−0.5)·q/m)`; equal volume per tranche; v2rs moves half the book +20 EUR (+10 if \|Ŝ\|<13) | **USED** (one fixed family) |
| 3 | Unequal tranche volumes / non-uniform ladder | free | all tranches equal volume | UNUSED |
| 4 | Limit price placement vs DA | free in [floor, cap] | off D̂ (own DA forecast) + drift bias; not off the live curves | **USED** (clamped to floor/cap) |
| 5 | Price-taker orders at cap/floor | allowed | none deliberately; only via clamp when limit exceeds bounds | UNUSED by design (herding tests: taker −13.7M vs limit +1.0M) |
| 6 | Per-hour sizing | free | `q = min(cap, \|Ŝ\|/(2·K_REAL))` per hour (Ŝ from model) | **USED** |
| 7 | Per-hour on/off (skip products) | allowed | hours 00–05 UTC off (`NIGHT_OFF_UTC`); none else; `Ŝ = 0` or `q<1 MW` → no order | **USED** (static block) |
| 8 | **Both sides on the same product simultaneously** (buy and sell ladders; e.g. buy low / sell high around D̂, a DA-band market-maker) | caps are per side, separate counts | only one side per product (`side = buy if Ŝ>0 else sell`) | **UNUSED** |
| 9 | Different books per phase/cap | limits set at round start | same logic for all caps, only `cap_mw` changes | partly (cap scales) |
| 10 | Sizing below cap by uncertainty / crowd estimate | free | tested: `sf_r6_un` KILL; crowd-tax Ŝ_eff KILL; size cap Qmax OPEN (not applied) | tried / open |
| 11 | Replace book multiple times per round (60 accepted books) | allowed; last accepted wins | one PUT per round (≤3 retries on failure); decide done in ~1 s with ~24 s left | **UNUSED** (no intra-round updating) |
| 12 | Hold back and submit at the last second | allowed | bot submits immediately after decide (SAFETY_S 3 s) | n/a / UNUSED |
| 13 | Skip an entire round (no book / empty book) | allowed | only on error fallback; strategy trades every round | UNUSED as a deliberate lever |
| 14 | Withdraw (empty book) | allowed | used only as failure fallback | fallback only |
| 15 | Exploit cross-round state (positions are per-round; each round = separate delivery day) | no carry-over; but the bot's own history (live spreads, drift, D̂ bias) feeds the next rounds | drift shift and D̂ bias use trailing live data (settled ≤ D−2; DA−D̂ over 7 d) | **USED** (as model state) |
| 16 | Use post-settlement day-ahead curves (include all teams' orders) to infer the crowd | `/api/game/day-ahead-curves` after settlement | research only (`orders_decode`, `sf_r4_cr`, `rivals_60`, `crowd_*`); NOT in live decisions (crowd-tax candidate was killed) | research-only |
| 17 | Contrarian / "fade the crowd" books | allowed | tested: `sf_crowd_fade` fails Tier L | tried / KILL |
| 18 | Order volume granularity | 1 kW (rounded); non-negative | `MIN_TRANCHE_MW = 1.0` (≥1 MW tranches), vol floored to 1 kW | USED |
| 19 | Price rounding | 0.0001 allowed | limits rounded to 0.01 | trivial |

### C2. Data feeds / endpoints vs bot usage
Bot grep scope: `bot/run.py` (the only live order writer), `bot/strategy*.py`, `_v1/_v2/_v2r/_v2rb_core.py`, `features.py`, `thermal_merit.py`, `pnl_watch.py`, `index_market.py` (the last two are monitoring/indexing, not decisions).

| feed / field | used in live decisions? | where / note |
|---|---|---|
| `GET /api/team` | log only | `run.py:313` prints team name |
| `get_game_status`: `state`, `current_round.{id,state,submission_deadline}`, `server_time` | **USED** | `run.py` loop + time budgeting (`left()` = deadline − server_time) |
| status: `history_revision` | logged only (fuel path, off) | `run.py:231`, `index_market.py` |
| status: `current_round.order_limits`, `pause_requested` | UNUSED | not referenced (limits come from the brief instead) |
| `get_round_brief`: `products` | **USED** | all strategies |
| brief: `order_constraints` (floor, cap, max MW per side, max orders) | **USED** | `clip()` + ladder cap/n |
| brief: `outlook` (provider solar/wind/load, installed, `thermal_announced_mw`) | **USED** | `_v1_core.outlook_from_brief`; `features.da_blend`; margin/residual-load features |
| brief: `simulated_gate_at`, `delivery_day` | **USED** | gate time, feed date windows |
| brief: `product_ends` | UNUSED | not referenced (hourly assumed) |
| `get_round_data` → `market[]` (DA price, settlement price, `realised_available`) | **USED** | `merge_live` → spreads/DA history for lag1, drift, D̂ bias |
| round data: `realised_fundamentals[]` | UNUSED (live) | not referenced in `bot/run.py` or strategies; offline research uses `/tmp/sfrefit` round data |
| round data: `own_results[]`, `window_summary`, `days[].voided_by`, `view_kind` | `own_results` / `window_summary` UNUSED; `voided_by` only in `merge_pnl_log` skip | PnL tracked separately by `pnl_watch.py` (team-results) |
| round data: `outlook` (extra copy) | UNUSED | brief's outlook used |
| `get_forecasts` (all provider runs, 15-min) | **USED** | `fetch_feeds` per round: runs 17/9/1 h → `run_columns`, revisions `solar_rev/wind_rev/load_rev`; 3456 rows/round observed (`feeds: 3456/…`) |
| `get_outage_notices` (D−1 .. D+1) | **USED** | `returning_outage_mw`, `thermal_merit` nuclear returning-outage adjustment; notices count 5–9/round observed |
| `get_commodity_quotes` | **UNUSED live** | only fetched when `FUEL_LIMITS` is True (False now); fuel-limits overlay disabled; no fuel prices in the v2/v2rs Ŝ model (gas/coal/CO2 columns only "if the caller joined them" in `_v1_core.features`) |
| `get_commodity_curve("gas"/"coal"/"co2")` | UNUSED | no references |
| `get_day_ahead_curves` | UNUSED in live; research only | `impact.py` offline; `features.py` used it to fit DA weights; `rivals_60` / `crowd_*` research |
| `get_team_results`, `get_score`, `get_leaderboard` | monitoring only | `pnl_watch.py` → `pnl.jsonl`, `leaderboard.jsonl`, `alerts.log`; not fed back into orders (except `merge_pnl_log` which restores settled hours' spread/DA) |
| `get_results`, `get_recoveries`, `get_datasets` | UNUSED by the live bot | history archive downloaded once to `data/history/` |
| `get_orders` | **USED** | `revision` for `expected_revision` |
| `submit_orders` (PUT) | **USED** | one submission per round with fallback v0 book on 422 |
| Historical categories: `prices_hourly`, `outlook_hourly`, `forecasts`, `thermal_notices`, `commodity_quotes` | **USED** (training) | ridge fit + `gate_frame`; commodity_quotes used in `gate_frame` features (research / v2 core `training_arrays` — **I did not trace whether `_v2_core` uses commodity columns; grep found none**) |
| Historical `day_ahead_curves` | used for DA blend weights (offline) and impact model | not in live book |
| Historical `outlook_15m`, `prices_15m`, `base_truth_15m` | not used by the live path | hourly aggregation only |

### C3. Other notes on what the live model actually uses (for the "blind to something" question)
- Predicts the spread Ŝ per hour (v2: ridge λ=50 on outlook provider deviations, margin/residual-load, 17/9/1 h run revisions, returning outages; v2r adds lag1; v2rb adds drift; thermal nuclear adj on), and a D̂ (DA forecast) for limit placement.
- Does **not** observe in real time: other teams' books, current-round fills (they come after settle), any intra-round signal.
- Settled live spreads feed back with a lag (≤ D−2 for drift; D−1 morning hours for lag1).
- Realised fundamentals are available for settled days but not used as live model input (they would only provide outcome labels).

---------------------------------------------------------------------------------------------------

## D. Collector notes (my views, max 10)

1. **note-mcp content is missing from this audit.** It has been down ~2 h with the VM, so the five judging models are looking at mirrors (pitfalls.md, REPORT.md, memory files) rather than the actual `sf-live-status` / `sf-lag1-gate` / `sf-plan-noc` text. Anything written after 23:45 UTC is not seen. If note-mcp comes back, re-collect before trusting section A.
2. **The kit gives no balancing/settlement formula.** Everything about "does our position move realised price" (K_REAL = 0.0195, crowd K ≈ 0.029) is repo-estimated, and `sf-crowd-tax-status` says the direct tests are null while only the indirect residual fit supports it. The 180 MW size-cap decision (Qmax 60–120 vs 180) rests on that unverified crowd-scaling assumption (×1.68–×2.36). The 180 MW phase is ~75–80% of remaining score, so this is where a wrong assumption costs most.
3. **Two-sided ladders are an entirely unused lever.** The schema allows a buy ladder and a sell ladder per hour; the bot always takes a single side from the sign of Ŝ. I found no research directory testing a both-sided (band/market-making) book at 60/180 MW; `crowd_*` and `sf_crowd_fade` test fading but I did not read them. Not claiming it works. One mechanical property: buy limit below sell limit can't both fill on one DA price.
4. **Intra-round re-submission is unused.** Up to 60 accepted books per round exist; the bot submits once, ~1 s after decide, with ~24 s left on a 30 s round. There is no new public information during a round, so the likely gain is small; noting the capacity anyway.
5. **Live-curve information is used only offline.** `day-ahead-curves` (includes all teams' orders, released after settlement) is the only direct view of the crowd. The live book does not use it; the one attempt to convert crowd inference into a book (Ŝ_eff) was killed. `realised_fundamentals` and `own_results` are also not read by the live path.
6. **Commodity data is unused live.** `FUEL_LIMITS=False`; no gas/coal/CO2 enter Ŝ in the live chain (as far as I grepped). Fuel moves thermal merit order and DA level; whether it matters for the spread is a research question, not verified here.
7. **Standing: rank 8/21 at 1.58M, leader 2.74M (gap 1.17M).** The best teams are running ~1.7× our PnL after about 6.7 h; if the 180 MW phase pays 3× per round as the cap schedule implies, the order of magnitude of any gap-closing depends on 180 MW behaviour, which we have not yet seen live. The first ~10 settled 180 MW days are the pre-registered check for the crowd-tax question.
8. **Night block is a decision that contradicts its own gate.** OFF passes neither Tier A nor B (hist t −4.1 vs live t −2.2..−2.4 with opposite sign), was deployed by the lead's call, and a previous unapproved flip of the same knob has already cost ~67–70k. The recorded 7-month proxy PnL of the block is negative in 5 of 7 months but Dec +61k. Worth the five models' independent judgement.
9. **Evaluation caveats on record:** proxies are linear-K, not re-cleared with `impact.clear_with_order`; history is zero-team; ~80 variants were already tuned on history (Bonferroni req t ≈ 3.24); overlapping windows are not independent. These are the main reasons "KILL"/"PASS" labels may be wrong in either direction.
10. **Not verified by me:** exact floor/cap values per phase; the freeze time; whether fills at the margin are pro-rata; whether own buy and sell on one hour net. Each is checkable from the brief / API docs (`/docs`) / a small live probe, but I did no API calls.
