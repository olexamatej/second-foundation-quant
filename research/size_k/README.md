# size_k: sizing constant K' for the 180 MW phase (FINDINGS `size-k-180`)

Pre-registered 2026-11-29 ~00:55 UTC, before any result below was looked at. Research only; nothing deployed.

## Hypothesis
The live book (bot/strategy.py → strategy_v2rs, n = 10, half +20 / H13) sizes q = min(cap, |Ŝ|/(2·K_REAL)),
K_REAL = 0.0195, so it sits at the cap in ~94 % of 60 MW hours. Sizing with K' = 0.05 (smaller books on weak Ŝ)
should raise PnL once our own impact is priced, most of all at cap 180. K' = 0.035 and 0.1 are sensitivity only.

## Change (one flag, sizing only)
`bot/strategy_v2rs_size.py`: `SIZE_K` (default K_REAL). It calls the v2rs ladder with cap' = min(cap, |Ŝ|/(2·SIZE_K)),
so only q changes; rung spacing (2·K_REAL per MW), the aggressive half and every v2rb path stay v2rs.
Harness wrapper `sf_harness/strategies/size_k.py:strategy`, flag `size_k`; flag off must print `[IDENTICAL]` against
`live_bots:active` on the same hub and window.

## Protocol
The harness problems (`market_full`, `market_historical`) fill at the observed DA price with no impact, so they
cannot price sizing. They are used only to (a) check `[IDENTICAL]` and (b) produce the deployed strategy's exact
per-hour (Ŝ, D̂) on MetaCentrum (`dump_books`, no local backtest). `reclear.py` then rebuilds each book and re-clears it.

- **Inputs.** Ŝ/D̂ dumps: `market_full --start 2025-07-31` (live 60 MW days) and `market_historical` in two windows
  (…2024-03-31, 2024-04-01…). Live DA curves `data/orders_decode/curves/` (GET-only `research/orders_decode/fetch.py`,
  2025-07-31..2026-02-22). Our actual hourly net from the live index releases (`own_results`). History curves from
  the archive (`bot._v1_backtest.load_curves`).
- **Book.** v2rs ladder (n = 10, lo/hi −500/4000) with sizing K ∈ {0.0195 (base), 0.035, 0.05, 0.1}, at cap 60 and 180.
- **Live re-clear** (method of research/sf_r2_tl/live_reclear.py, research/sf_r2_k1/build.py). Our live orders are
  not on this host, so the stripped book is the replayed base book at cap 60. An hour is used only if that book,
  filled at the observed DA, gives our actual live net within 0.5 MW (same book as traded). Strip it from the
  released curve (`sf_re_re6/reclear.strip`), re-clear every book with `bot._v2_backtest.clear_book`
  (= `bot/impact.clear_with_order` per order), PnL = net·(realised − kr·(net − net_actual) − DA').
- **History** (method of research/sf_r2_tl/bt_hist.py): archive curves have no orders of ours,
  PnL = net·(realised − kr·net − (DA + ΔDA_curve)).
- **Self-impact** kr ∈ {0.0087, 0.02, 0.028} €/MWh per MW, every number labelled with its kr.
- **Stats.** Paired daily Δ = PnL(K') − PnL(0.0195), same cap, same kr, same hours. t = mean/sd·√n.
  Drop-top-5 = Δ with the 5 largest daily Δ removed. Months with Δ > 0 / < 0.

## Decision rule (K' = 0.05 only; 0.035 / 0.1 never change the decision)
SHIP (recommend to the team; deployment stays the user's call) only if **all** hold:
1. `[IDENTICAL]` for flag off, and dump validation: ≥ 50 % of live 60 MW hours match the actual net within 0.5 MW.
2. Live paired daily Δ t ≥ 2.5 at cap 180 **and** cap 60, for each kr ∈ {0.0087, 0.02, 0.028}.
3. History Δ ≥ 0 at cap 60 and cap 180 for each kr.
4. Live drop-top-5 Δ > 0 in every cap × kr cell.
Any failure → DON'T SHIP. If only cap 180 passes 2–4 and cap 60 fails 2, the result is still DON'T SHIP,
reported as "180-only, not gated". Month counts are reported, not gated.

## Results (2026-11-29 ~01:00 UTC; all tables in `out/analyse.txt`)
Runs (MetaCentrum, hub on this host): dumps `20261129T004704Z_dev_size_k_ff4ebf` (live 2025-07-31..),
`…_311a58` (history to 2024-03-31), `…_f35775` (history from 2024-04-01); live baseline `20261129T004704Z_dev_bot_active_1860ee`.
Flag-off dump run vs that baseline: hourly PnL identical (max |Δ| 0.0 on 4344 h); the formal `[IDENTICAL]` run is in FINDINGS.
Dump vs its own harness net: 98.6 % of hours equal. Re-clears ran locally (arithmetic on fixed books, no model fit).

**Validation failed criterion 1.** Today's `active` replay gives the book that was actually traded in only 41.8 % of
live hours (1736 / 4157, 175 days; sign agreement 62 %). The live bot used other versions and live feeds; its
orders are not on this host. On matched hours the stripped re-clear reproduces our actual net in 99.8 %.

K' = 0.05, Δ vs K = 0.0195 (€/day, t), kr = self-impact €/MWh per MW:

| set | cap | kr 0.0087 | kr 0.02 | kr 0.028 | ex-top-5 (€/day, kr .0087/.02/.028) | months +/− |
|---|---|---|---|---|---|---|
| live matched (primary) | 60 | +108 (0.85) | +115 (0.91) | +120 (0.94) | −59 / −52 / −47 | 6/2 |
| live matched (primary) | 180 | +1062 (0.88) | +1761 (1.47) | +2256 (1.88) | −439 / +240 / +721 | 5/3, 6/2, 6/2 |
| live all hours (sensitivity) | 60 | +359 (1.41) | +409 (1.59) | +444 (1.73) | −1 / +46 / +79 | 8/0 |
| live all hours (sensitivity) | 180 | +2197 (1.24) | +3568 (2.00) | +4539 (2.54) | +153 / +1490 / +2432 | 6/2, 7/1, 8/0 |
| history 550 d | 60 | −334 (−3.31) | −271 (−2.69) | −226 (−2.24) | | 3/15 |
| history 550 d | 180 | −3383 (−4.59) | −1741 (−2.37) | −577 (−0.79) | | 2/16, 4/14, 7/11 |

Sensitivity K' = 0.035 / 0.1 points the same way. History: every cell is negative except cap 180, K' 0.035, kr 0.028
(+135, t 0.36). K' = 0.1 costs −12.2k/day at cap 180, kr 0.0087.

**Decision: DON'T SHIP.** Criteria 1 (match 41.8 % < 50 %), 2 (best live t 1.88 < 2.5), 3 (history negative in all
six K' = 0.05 cells) and 4 (ex-top-5 negative at cap 60 and at cap 180 kr 0.0087) all fail.
Why: smaller books help only where the replayed book loses money anyway (live matched base −205 €/day at cap 60).
In history, where the model has an edge (+15–16k/day at 60 MW), they give up paying hours, and the more so the
lower kr is. The gain is a bet on "no edge right now", not a sizing improvement.

**After the night cut (sensitivity, added post-registration).** `e43a749` (live since 00:48 UTC) drops every order
for delivery 00-05 UTC. On 06-23 UTC only, K' = 0.05: live matched cap 60 +45 / +50 / +54 €/day (t 0.36–0.43),
cap 180 −375 / +153 / +526 (t −0.33..0.47), ex-top-5 negative everywhere; history cap 60 −264 / −216 / −183
(t −2.75..−1.91), cap 180 −2547 / −1338 / −482 (kr 0.0087 / 0.02 / 0.028). Most of the live gain was in the
night hours that are no longer traded, so the decision holds more firmly.
