# FINDINGS.md

Append-only decision log (`merge=union` in `.gitattributes`, so parallel appends never conflict). Append new entries at the end; earlier entries stay as written. The ledger already records every run.

Open hypotheses = `HYPOTHESIS` slugs with no decision entry yet: `grep -E '^### \[[0-9].* (HYPOTHESIS|KEEP|KILL|PROMOTE) ' FINDINGS.md`.

---

<!-- Templates (same <slug> links a hypothesis to its decision):
### [HH:MM] HYPOTHESIS <slug> · <owner>
- **Expected:** Δ≈... MDE in regime ... because ...

### [HH:MM] <KEEP|KILL|PROMOTE> <slug> (`<run_id>` vs `<baseline>`)
- **Got:** zone=... | Δ=... | t=... vs req=... | shrink_Δ=... (tried #N) | risk_adj_Δ=... | drop-top-5=...
- **Why / next:** ...
-->

### [20:15] KEEP v0-hour-mean @20 MW (`bot/backtest.py` 2023–24)
- **Got:** +412 EUR/den @20 MW, Sharpe ann. 3.4, hit 59 %, obchoduje 375/731 dní; druhý backtest +364/den, t≈4.0. In-sample ve volbě pravidla.
- **Why / next:** jednoduché a bezpečné na 20 MW, nasazeno jako `sf-bot`. Při 180 MW podle modelu nákladů (research/impact.md §3b) prodělává → nahradit v2 do 00:00 CET.

### [20:25] HYPOTHESIS struct-all-v2 · fanout:1
- **Expected:** struct_all po nákladech 19.4k EUR/den @180 MW (t 5.3, walk-forward 641 dní, research/discovery.md §5) s `optimal_volume` + `limit_price`; v1 sám ~5× v0, ale posledních 30 dní záporných.
- **Gate:** backtest se self-impactem (`bot/_v2_backtest.py`) musí porazit v0 i na posledních 90 dnech; teprve pak přepnout `bot/strategy.py`.

### [20:25] KILL hetzner-spread-blend-live
- **Why / next:** druhý order writer přepisoval naši knihu (revize 2). Kód není v repu, neověřený. Porovnat offline až po pushi na `hetzner/spread-blend`.

### [20:45] PROMOTE struct-all-v2 @20 MW (`bot/_v2_backtest.py` vs v0)
- **Got:** gate @20 MW: v2 bez feeds 30 d 27,1k / 90 d 449k / Sharpe 6,7 vs v0 21,9k / 113k / 3,6; v2 s feeds 54,0k / 559k / 8,4. Live od 20:33 CET: +95,6k za 9 sim. dní (2 ztrátové), rank 2/21. Detail: research/strategies.md.
- **Why / next:** gate z 20:25 splněn (beats v0 i na 90 d). Další: feeds patch run.py (c90498d0), gate 60/180 MW se žebříčkem a v3 kalendářem (fanout:1), REALISED_K ze živého testu, rollback pravidlo (research/live_monitor.md).

### [20:39] HYPOTHESIS live-provider-bias-regimes · metju
- **Expected:** Better forecast calibration in weak/strong generation regimes by estimating provider errors from fully released D−2 and earlier outcomes. Effect size to measure on live dev.

### [20:39] HYPOTHESIS live-disagreement-sizing · metju
- **Expected:** Smaller losses in high-disagreement or steep-ramp hours by adjusting size using opening hourly outlook. Effect size to measure on live dev.

### [20:39] HYPOTHESIS live-residual-lag-by-side · metju
- **Expected:** A release-safe lag of the unexplained spread could improve side calibration across MW limit changes. Test buy and sell hours separately on live dev.

### HYPOTHESIS `live-dashboard-replay`

One-click offline replay can compare the existing bot versions over the same settled live delivery days. Gate briefs and already published spreads feed each bot, and the fixed-price scorer isolates order selection from auction price impact. Verify that the blind fill fixture matches and each version produces a dev summary on the same snapshot. This is a tooling check, with no claimed strategy improvement.

### HOLD `live-dashboard-replay` (strategy selection)

The blind fill fixture and offline VM replay passed. All bot summaries used the same live snapshot, the automatic causality probe ran for each bot, and the saved hourly results matched the summary totals. The daily scheduler reused the saved selection and skipped an already scheduled day. Fixed-price replay is a diagnostic view; keep strategy promotion on the gated evaluation path.

### Oracle Per-Parts Evaluation Suite (`bot/oracle_eval`) — 2026-11-28
- Built modular 7-part Oracle evaluator (`bot/oracle_eval/`: `waterfall`, `fundamentals`, `volatility`, `time_calendar`, `execution_mm`, `crowd`, `live`) with automated **Ranked Model Lacks Scorecard** and multi-strategy side-by-side comparison (`uv run python -m bot.oracle_eval --strategy ...`).
- Fixed `bot/oracle.py` (`make_ablation_decide`) to resolve `v2.ladder` for strategies like `strategy_v2r`/`strategy_v3` that delegate ladder construction to `v2`.
- Side-by-side historical per-parts comparison on `2024-07-01..2024-12-31` (184d, 180 MW, 10 ord/side, Oracle ceiling `154,314 EUR/d`):
  - `strategy_v2`: `37,136 EUR/d` (`24.1%` capture, Sharpe `7.57`), `s_corr=0.3116`, wind `21.8%`, solar `23.5%`, load `29.3%`, Q1 calm bleed `-304,301 EUR`, weekend `15.6%` vs weekday `27.2%`.
  - `strategy_v2r`: `40,614 EUR/d` (`26.3%` capture, Sharpe `7.77`, `+3,478/d` vs `v2`), `s_corr=0.3494`, wind `24.3%`, solar `25.8%`, load `29.9%`, weekend jumped `15.6% -> 22.5%`, Dec jumped `5.1% -> 11.0%`.
- Top remaining lacks on `strategy_v2r` (ranked by EUR/day gap):
  1. **Wind imbalance** (`51.4%` of ceiling): only `24.3%` capture when wind dominates (`-59,875/d` gap, `corr(net_mw)=0.255`).
  2. **Direction signal** (`+56,741/d` if true sign at v2r's own sizing).
  3. **Solar imbalance** (`21.9%` of ceiling): `25.8%` capture, `corr(net_mw)=0.093` (`-26,745/d` gap).
  4. **Load imbalance** (`19.1%` of ceiling): `29.9%` capture, `corr(net_mw)=0.120` (`-19,993/d` gap).
  5. **Q1 calm hours bleed**: `-334,087 EUR` (`-33.4%` capture, `-1,816/d`) — over-trading weak-signal hours (`P1_weak_sig` makes only `1.7%` capture at `53.4%` hit rate).
  6. **Execution / DA price error**: on `v2r`, limit ladder now trails plain taker by `-1,195/d` (`fillH=71.2%`; oracle DA fixes `+1,489/d` at L0), and under heavy herding (`crowd_herd=1000 MW`) taker beats limit ladder by `+3,717/d`.
  7. **Negative-spread asymmetry**: `pos capture 30.8%` vs `neg capture 21.0%` (`+9.8 pp` gap; `s_hat_bias = -3.38`, `d_hat_bias = +8.70`).

### HYPOTHESIS `live-dashboard-replay-cache`

A cached replay of the same effective inputs can reuse the original dev run. Verify on a VM snapshot that the same bot keeps its run ID, a newly selected bot adds its own run, and a corrected settlement price invalidates the cache. This checks repeatability of the dashboard, with no strategy decision.

### HOLD `live-dashboard-replay-cache` (strategy selection)

The VM replay reused the original run IDs with no new ledger entries for identical inputs. Selecting an extra bot evaluated only that bot. Editing a settlement price in the test snapshot caused a cache miss and fresh dev runs. The cache preserves the original evaluation evidence and does not change any strategy verdict.

### HYPOTHESIS `live-replay-date-pairing`

The apparently conflicting v2rs values use different simulated delivery dates. The one-day harness run resolves to April 5, while the reported team result resolves to April 7. Verify that replay rows pair official settlement with the matching accepted bot and delivery date and that two dates keep distinct results. This is a dashboard measurement check.

### HOLD `live-replay-date-pairing` (strategy selection)

The VM replay matched v2rs to its own accepted revisions on April 5 and April 7, and the paired result reproduced each day's published settlement. Replay scope checks kept different dates and range sizes separate after reloading. These checks address the display mismatch and leave strategy selection to the gate.

### Operator rollout decision · thermal-stack-fuel-trailing-edge
- **Decision:** Enable the trailing fill-edge rule as an operator-directed live experiment. Retain v2rs's forecast, volumes, sides and ladder. Track baseline and fuel limits at each gate and fall back to the existing limits until seven comparable days have fully settled. The archived backtest remains a failed gate and the pooled shadow result against plain v2 remains dev evidence.
- **Monitor:** Review accepted books, quote availability, elapsed time, active sides, and incremental settlement P&L, especially the quality of added sell fills. Follow the trading-bot section of the infrastructure runbook for team edits and rollback.
- **Matched production replay:** On the pinned 52-day March–April screen, the VM's v2rs policy plus this overlay gained €423.22/day versus unchanged v2rs at recorded prices. Gate FAIL and NOISE, t 1.41 vs 1.68. Both passed causality. Control `20261128T214925Z_dev_vm_v2rs_fuel_dc405b`, candidate `20261128T215004Z_dev_vm_v2rs_fuel_3b5671`. This operator rollout is not a promotion from the replay.

### HYPOTHESIS dashboard-daily-catalog
The dashboard can evaluate every checked-in bot policy, including the live selector in `bot/strategy.py`, using the same settled UTC day and the dev harness causality probe. This is a catalog/replay validation, not a promotion test or a claim about live-feed parity.

### HOLD dashboard-daily-catalog
- VM dev smoke on 2025-07-06 UTC: all 14 bot policies and Oracle completed; each bot ran with the causality probe enabled. Replay job `0a765dd0629048ef90e6e30761fd4e60`; active `20261128T223717Z_dev_bot_active_0de748`, suffixed candidate `20261128T223907Z_dev_bot_v2rs_crowd_3d092c`.
- The catalog and replay wiring are validated. Do not rank policies on this one day: the index omits separate live feeds, so a successful replay may exercise a fallback. There was no gated performance comparison.
