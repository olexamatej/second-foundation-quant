# dayside_leaders: decode the top-3 teams' daily side and test copying it as a day-level tilt

Read-only research. No API calls, nothing under `bot/`, no live files touched. Inputs on disk only:
`data/krejzac/days/*.json` (team daily PnL, hourly DA/realised), `data/sf_shadow/feats.parquet` + `data/sf_mayjun/feats25.parquet`
(live gate features), `runs/live/v2rb_shat.jsonl` + `data/shat_full.parquet` (live Ŝ), `runs/live/v2rd_dhat.jsonl`,
`runs/live/pnl.jsonl` + `data/orders_decode/curves` (live re-clear), archive `data/history/*/prices_hourly` +
`runs/research/sizing/rec_*.parquet` (history Ŝ, D̂) + leaders60 gate engine (history re-clear).

## PRE-REGISTRATION (written 2026-11-29 before any feature/target number was computed)

**Leaders** = Els Quantre Fantàstics, fritezovane opice, Gaians. Implied daily side of team k on day D:
`L_k = pnl_k / full_buy_eur` (= implied_avg_mw / cap, mean position as a share of cap if the team held a constant
position), clipped to [−1, 1], set NaN when |full_buy| < 0.05·cap·24·5 € (tiny days, ratio meaningless).
`L = mean_k L_k`. Caveat stated up front: on mixed days `pnl/full_buy` also contains within-day timing skill;
on one-sided days (`regime` ≠ mixed) it is close to the true average position. Both are reported.

**(a) skill vs bias.** Per leader and for L: mean L (static bias), walk-forward month-of-year / trailing-60d mean L
(seasonal/slow bias, gate-legal: only days < D), corr(L, sign(full_buy)) all days and one-sided days.
PnL decomposition on live: Σ pnl = Σ L·fb = Σ bias·fb + Σ (L − bias)·fb, with bias = trailing-60 d mean L
(prior days only); reported for all days and trend days.

**(b) gate features (all known at D−1 12:00 UTC, asserted in code).** Common set (computable on archive and live):
- `zL7, zW7, zS7, zN7`: day-mean 4-provider load / wind / solar / netload forecast for D minus mean of the same for
  D−7 and D−14 (same weekday), in GW.
- `zL28, zW28, zS28, zN28`: same minus trailing 28-day mean of the delivered-day forecasts D−28..D−1 (seasonal norm proxy).
- `dW, dL, dS`: provider dispersion (std across the 4 providers, GW), day mean.
- `shm`: mean Ŝ(D) (our model's gate output). `m010`: mean realised spread D−1 hours 00..10 (products ending ≤ 11:00 <
  gate 12:00). `r7`: mean daily spread D−7..D−2. `da1`: mean DA(D−1) − mean DA(D−29..D−2).
- `wkend` (Sat/Sun), `sdoy, cdoy` (sin/cos day of year).
Live-only extras (descriptive, not used in the history mapping): `rW, rL, rS` day-mean provider revisions, `retout`, `margin`.
Model: ridge λ = 10 on z-scores (training-window scaling), no feature search. Targets: L (leader side) and, for the
leader-free rule, `y` = day-mean realised spread.
Walk-forward on live 2025-01-15..2026-07-16 (feature coverage end): expanding window, refit every 30 days,
first 90 usable days train-only. Report OOS corr(L̂, L), corr(L̂, y), sign hit on one-sided days; univariate corrs.

**(c) PnL test of copying the predicted leader side.** Tilt Ŝ'_h = Ŝ_h + c·L̂_D in every hour of D, v2rs+H13 ladder
(as live), cap 60. **Primary c = 20 €/MWh** (L̂ is a share of cap; full predicted side = +20 €/MWh, flips hours with
|Ŝ| < 20·|L̂|). c = 10 and 40 reported, not used for the verdict.
- Live: (1) proxy on all live days with Ŝ and features: q = clip(Ŝ'/2K0, ±60), pnl = q·(spread − K·q), K 0.0087/0.0195/0.028,
  paired vs c = 0. (2) re-clear (sf_r8_dd/d.py method: released curves with our logged orders stripped, rebuilt book,
  realised' = realised − K·(net − net_logged)) on 60 MW days with logs + curves. Walk-forward L̂ (OOS).
- History 2023-07..2024-12 (no leaders exist there): **leader-free version** = the leader model frozen on all live days
  (common features only), applied to archive features → L̂_hist, same tilt c = 20, leaders60 gate engine (DA re-clear on
  archive curves + K_real), K 0.0087/0.02/0.028. Secondary: model fitted directly on y (walk-forward on history,
  ŷ scaled to share of cap by ŷ/ sd(ŷ)·sd(L̂) — reported only).
- Stats: paired daily Δ €/day, t, ex-top-5-days, months +/−, halves (first/second half of each sample).

**Decision (primary c = 20, cap 60, K 0.0195/0.02 headline):**
0. Signal gate: OOS corr(L̂, y) > 0 on live walk-forward and corr(L̂_hist, y) > 0 on history.
1. Tier A: t_hist ≥ 2, live Δ ≥ 0 (proxy and re-clear), ex-top-5 > 0 on both.
2. Tier B: same sign hist & live, z = (t_hist + t_live)/√2 ≥ 2 with t_live from the re-clear (proxy as cross-check),
   no half with t < −1.
3. Else KILL. A pass at c = 10/40 only is reported, not a pass.

## RESULTS (computed after the pre-registration; scripts a_data → b_decode → c_live → d_hist → e_stats; outputs out_b.txt, out_e.txt)

**VERDICT: KILL** (all c, leader-copy and leader-free). Signal gate passes, but the PnL signs disagree: history +, live −.

### (a) Leaders' implied side: skill, not static bias (live 60 MW, 342 days, 141 one-sided)
| team | mean L | corr(L, sign fb) (t) | one-sided corr (t) / hit | Σ bias60·fb | Σ (L − bias60)·fb | trend-day skill part |
|---|---|---|---|---|---|---|
| EQF | −0.05 | +0.18 (3.4) | +0.20 (2.4) / 0.62 | +122k | +1,728k | +1,035k |
| opice | +0.02 | +0.17 (3.2) | +0.11 (1.3) / 0.55 | +36k | +1,849k | +695k |
| Gaians | −0.03 | +0.13 (2.3) | +0.23 (2.8) / 0.61 | −53k | +1,557k | +1,125k |
| us | −0.03 | +0.13 (2.4) | +0.04 (0.5) / **0.48** | −16k | +865k | +192k |
Static/trailing-60 d bias explains ≈ 0 of their PnL; the day-side is day-specific. At 20 MW all three leaders were short-biased
(mean L −0.19..−0.25), at 60 MW they are neutral on average. Inter-leader side corr 0.55–0.68; with our ratio-side 0.47–0.63.

### (b) Their side is predictable at the gate, but the predictable part is mostly our own Ŝ
- Univariate (60 MW) corr with L: shm **+0.63**, m010 +0.37, zS28 −0.39, zN28 +0.34, zN7 +0.33, margin −0.33, zS7 −0.31,
  zL7 +0.28, sdoy −0.27, dW −0.20. Same features vs realised day direction y on live: all |corr| ≤ 0.18 (shm +0.13, zS28 −0.18).
- Walk-forward ridge (common features) OOS: corr(L̂, L) **+0.64** (t 14.4, 60 MW, n 303); corr(L̂, y) +0.13 (t 2.3);
  sign hit on y 0.558, on one-sided days 0.548. Halves corr(L̂, y) +0.09 / +0.08 (t 1.1 each). Live extras (revisions,
  retout, margin) add nothing (0.657 / +0.126).
- Full-live model coefficients (per sd): shm +0.29, cdoy +0.12, zS28 −0.10, sdoy −0.09, m010 +0.08, dW −0.05, dS +0.05.
- Conditional on our mean Ŝ, L̂ does not predict y on live: y ~ shm + L̂ → b_L̂ t **+0.82** (live) vs t +3.88 (history).
- Attribution 60 MW: leaders' Σ L·fb = 1,898k; predictable part Σ L̂·fb = 1,170k (daily t 2.15), residual 728k; our own
  Σ L_us·fb = 1,011k. On one-sided days predictable 728k (t 1.46) of 1,114k. The unexplained 728k (+ the timing within
  mixed days) is the part we cannot reproduce from gate features on disk.
- Leader-free ŷ (ridge on y directly): live OOS corr +0.16 (t 2.85) but halves +0.02 / +0.16, sign hit 0.49.
- History (frozen live leader model on archive features): corr(L̂, y) +0.39 (t 9.8), halves t 4.7 / 8.6 — driven by shm,
  whose day level is predictive on history (slope 0.94) and not on live (0.33, see sf_r8_dd).

### (c) Tilt Ŝ' = Ŝ + c·L̂, v2rs+H13, cap 60 (paired daily Δ vs c = 0)
| test | c | K | days | Δ €/day | t | ex-top-5 €/day | months +/− | halves €/d (t) |
|---|---|---|---|---|---|---|---|---|
| history 2023-07..2024-12 | **20** | 0.02 | 550 | **+1,088** | **+2.20** | +625 | 12/6 | +996 (1.56) / +1,180 (1.56) |
| history | 10 | 0.02 | 550 | +699 | +2.34 | +398 | 10/8 | +590 (1.53) / +808 (1.77) |
| history | 40 | 0.02 | 550 | +1,155 | +1.53 | +494 | 12/6 | |
| live re-clear 12-01..07-15 | **20** | 0.0195 | 219 | **−898** | **−0.98** | −1,554 | 2/6 | −1,226 (−0.80) / −574 (−0.57) |
| live re-clear | 10 | 0.0195 | 219 | −633 | −1.12 | −1,064 | 1/7 | |
| live proxy 60 MW | 20 | 0.0195 | 303 | −1,332 | −1.33 | −2,096 | 4/8 | −538 (−0.34) / −2,121 (−1.72) |
| live proxy all (20+60) | 20 | 0.0195 | 373 | −1,192 | −1.45 | −1,808 | 4/10 | +322 (0.29) / −2,697 (−2.28) |
| leader-free yfree20 hist | | 0.02 | 550 | +463 | +0.84 | +19 | 9/6 | |
| leader-free yfree20 live re-clear | | 0.0195 | 219 | −509 | −0.38 | −1,907 | 3/5 | |
K 0.0087 / 0.028 move every number < 10 %. Re-clear validation: the logged book re-clears to the logged DA in 4421/4421 h.
Tier A fails (live < 0). Tier B fails (signs differ; z = (2.20 − 0.98)/√2 = 0.86; a live half has t −1.72/−2.28 on the proxy).

## Interpretation
- The leaders' day side is ≈ 40 % gate-predictable (R² ≈ 0.41), and the predictable part is mainly "our own day-mean Ŝ
  plus a low-solar / high-netload / season lean". Copying it adds a day-level push in the direction our Ŝ already has,
  which pays on history (Ŝ day level slope 0.94) and loses on live (0.33). It is the same failure as sf_r8_dd and f20.
- Their PnL edge is in the non-predictable residual (≈ 728k on 60 MW) and in within-day timing. Neither is recoverable
  from the gate features we hold (provider revisions, outages, margin add nothing OOS).

## Ranked candidates
1. **None.** Leader-side copy tilt c 10/20/40: KILL (hist t 2.2, live re-clear t −1.0). Leader-free ŷ tilt: KILL.
2. Do not retry a day-level tilt built from shm / m010 / anomalies on live 60 MW; the day level is not predictable there
   beyond what Ŝ already trades.
