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
