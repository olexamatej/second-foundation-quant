# dayside3_wind: what do the top-3 know on wind days?

Research only. No API calls to the game, nothing under bot/ edited, no live change. krejzac mirror refreshed with
research/krejzac/fetch.py (to 2026-10-22). Disk data only. Big outputs: data/dayside3_wind/ (gitignored data dir).

Scripts: `build.py` (hourly vintages/realised/Ŝ) → `feats.py` (day + hour features, leaders' L) → `screen.py`,
`screen_h.py` (signal screens, out_screen*.txt) → `wf.py` (walk-forward γ, candidate Ŝ') → `eval.py` (PnL, out_eval.txt).

## Gate legality (D-1 12:00 UTC)
- Forecast vintages for D: issued D-2 19:00 (v19), D-1 03:00 (v03), D-1 11:00 (v11), 4 forecasters each; build.py asserts
  create_date ≤ gate on every live row and keeps only these three lags on history.
- Realised fundamentals/spreads: only delivery < D-1 12:00 (error persistence uses D-1 00..11 vs D-1's own v11 forecast;
  the bot already uses D-1 00..11 spreads for lag1). Forecaster skill weights and trailing bias use days ≤ D-2.
- krejzac: day D-2 is complete before the D-1 gate, but **no krejzac quantity enters any feature**; leaders' L_D
  (top-3 mean PnL / full-buy PnL of day D) is only a target.
- Walk-forward coefficients use days ≤ D-2 only (asserted).

## Signal screen (done before the PnL pre-registration; out_screen.txt, out_screen_h.txt)
Eras: hist 2023-07..2024-12 (549 d), live20 2025-01..07-30 (211 d), live60 2025-07-31..2026-10-17 (438 d). There is no
180 MW day on disk (krejzac cap 60 through 10-22), so the 180 MW era is empty.
Per 1 sd of x, y = day mean spread 06–23, controls shm (day mean Ŝ):

| feature (gate-legal) | predicts e_w (wind error) | y∼shm+x hist / live20 / live60 (t) | leaders L∼shm+x live20 / live60 (t) |
|---|---|---|---|
| wrev (v11−v19 consensus wind revision) | yes, t 2.8–4.1 all eras | −0.3 / −1.2 / −2.0 | −0.3 / −0.7 |
| wdisp (forecaster disagreement) | yes, t 1.3–3.0 | −1.3 / +0.1 / −0.9 | +0.2 / −1.9 |
| ew_d1late (yesterday's wind error persistence) | yes, t 6.2 / 1.6 / 2.1 | **−2.1 / +0.9 / +1.4 (flip)** | −2.9 / −0.7 |
| wsd_h (intraday wind shape) | mixed | 0.0 / +1.9 / −2.6 (flip) | −0.8 / −1.2 |
| wskill (skill-weighted − equal consensus) | no (t 0.2–0.9) | +0.4 / +0.2 / −0.6 | −0.3 / −2.2 (windy −3.6) |
| ws_mid (midday wind × solar) | yes | −1.1 / −0.4 / −1.5 | −2.4 / −4.0 |
| **ren_share_mid ((W+S)/L, 10–15 UTC)** | yes | **−0.0 / −0.6 / −3.0** | **−3.9 / −6.4** |
| rl_min (min residual load forecast) | yes | −0.7 / +0.7 / +2.8 (hist flip) | +3.7 / +5.8 |

- Oracle check: leaders' L loads on the realised wind error beyond shm on 60 MW (b −0.094, t −3.5), ours does not
  (−0.019, t −0.8). So they do carry wind-day information we lack. But the gate wind-forecast information (revisions,
  disagreement, provider skill) is already inside Ŝ's imbalance ridge (provider-vs-DA-blend features, cf/cf², last-run
  revision); none of these features explains L beyond shm except weakly wskill.
- The one strong, era-consistent explainer of the leaders' direction beyond our Ŝ is the **midday renewable share /
  minimum residual load** of D (wind × solar interaction): t −3.9 (20 MW) and −6.4 (60 MW) for L, and also for L − L_us.
  It predicts our day residual only at 60 MW (t −3.0; 2025 −2.1, 2026 −1.6; live60 H1 −0.7, H2 −3.8), flat on history.
  Hourly residual load RL11 itself is null; it is a day-level effect.
- Error persistence is real wind information (predicts e_w) but its price effect flips from history to live: rejected
  at screen. wsd_h and rl_min flip sign across eras: rejected at screen.

## PRE-REGISTRATION (written before any PnL below was computed)

Additions to the traded Ŝ (hourly), Ŝ' = Ŝ + γ_t · x, hours 06–23:
- **A. REN**: x = ren_share_mid_D (day-level, broadcast to all hours).
- **B. WREV**: x = wrev_h (hourly consensus v11 − v19 wind revision, GW).
- **C. WSKILL**: x = wskill_D (day mean of skill-weighted − equal-weight v11 wind consensus, GW).

γ_t: walk-forward OLS spread_h ∼ 1 + Ŝ_h + x_h on all hours 06–23 of days ≤ D−2, refit every 30 days.
- primary (`wf_all`): expanding from 2023-07-01, min 120 days of training;
- fix variant (`wf_live`): expanding from 2025-01-01 (live market only), min 90 days; history Δ = 0 by construction,
  so it can only be judged on live (Tier A impossible, reported as such).
No other knob. Base Ŝ, lag1 ON, unchanged.

Books: current bot sizing q = min(cap, 0.10·|Ŝ|/(2·0.0195)), strategy.beta_ladder tranches, cap 180 (headline) and 60.
- Live re-clear on released curves with our logged orders removed: 60 MW era 2025-07-31..2026-08-29
  (research/deep_audit/r3_OOS hours_base, inferred anchors) + 2026-08-30..latest curves (logged traded Ŝ and anchor
  d_hat from runs/live/shat_final.jsonl, HB14 anchors from 09-10). K_self 0.0195.
- Proxy everywhere (history, live20, live60): pnl_h = q·(spread − K·q), q signed, K 0.0195.
- Paired daily Δ = candidate − base. Report by era (hist / live20 / live60 / 180: none) and the fresh holdout
  2026-08-26..latest separately; HAC t, ex-top-5, halves, months.
- Tier A: t_hist ≥ 2, live not worse, ex-top-5 > 0. Tier B: same sign hist & live, z = (t_hist + t_live)/√2 ≥ 2, no half
  with t < −1. "live" = 60 MW re-clear (headline) — proxy reported alongside. Else KILL (or PROMISING if close).

## RESULTS (eval.py, out_eval.txt; paired daily Δ = candidate − base, €/day, HAC t)
Re-clear: 6996 hours, 394 days (2025-07-31..2026-10-11; late days from curves + logged orders/Ŝ). Frame Ŝ matches the
record Ŝ exactly. 180 MW era: no days. Base β=0.10 cap 180: re-clear live60 +4910 €/d, fresh +3378.

Cap 180 (headline), t_hist = proxy hist, t_live = 60 MW re-clear:

| candidate | hist px | live20 px | live60 rc (pre-fresh) | fresh rc 08-26+ | verdict |
|---|---|---|---|---|---|
| REN wf_all | −427 (t −1.39) | +1090 (+1.63) | −332 (−0.38) (+636, +0.76) | **−7649 (−2.91)** | KILL |
| REN wf_live | 0 | +2316 (+1.25) | −1083 (−0.77) | **−12058 (−2.99)** | KILL |
| WREV wf_all | −83 (−0.99) | +207 (+1.27) | +190 (+1.66), ex5 +74, months +12/−4 | +282 (+1.45) | PROMISING (hist sign flip, not Tier B) |
| WREV wf_live | 0 | +191 (+0.62) | +312 (+1.51), ex5 +124, px +416 (+2.05) | +400 (+1.31) | PROMISING (live only) |
| WSKILL wf_all | −129 (−0.49) | −19 (−0.09) | −12 (−0.21) | −130 (−1.82) | KILL |
| WSKILL wf_live | 0 | −118 (−0.49) | −96 (−1.09) | −255 (−1.16) | KILL |

Cap 60 gives the same picture (REN fresh −5032 t −2.98; WREV wf_all live60 rc +103 t +1.31, hist px −115 t −1.87).

Reading:
- REN is the leaders' wind-day signature (explains L beyond Ŝ at t −6.4), but trading it fails: walk-forward γ grew
  from −7 to −19 €/MWh into 2026Q3 just as the effect reversed; the fresh holdout loses −7.6k/day (t −2.9), and history
  is flat-to-negative. The leaders' midday-renewables direction is not a stable price edge in our data; it looks like a
  positioning style that paid in 2025 H2 – 2026 H1 only. KILL (fix variant wf_live is worse).
- WREV (hourly v11−v19 consensus wind revision, γ ≈ −1 to −3 €/MWh per GW) is consistently positive on live (12/16
  months, both halves, fresh holdout positive) but small (+190–310 €/d) and slightly negative on history. Not Tier A
  (t_hist < 2), not Tier B (sign differs hist vs live; wf_live z = (0 + 1.51)/√2 = 1.07). PROMISING only.
- WSKILL: null everywhere. KILL.
- Screen-rejected (sign flips across eras, no PnL run): ew_d1late / ew_d1m error persistence, wsd_h, rl_min, ew_b7.
No recommendation for a live change.
