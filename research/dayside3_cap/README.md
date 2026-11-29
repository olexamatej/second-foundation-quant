# dayside3_cap: is the day-level loss field impact tied to the cap? (causal test + cap-aware fix)

Read-only research. No game API calls, nothing under bot/ touched, no live change. Data on disk only (krejzac mirror
refreshed with research/krejzac/fetch.py, released DA curves, our logs). Outputs in `data/dayside3_cap/` (gitignored).

## PRE-REGISTRATION (written 2026-11-29 ~03:00 UTC, before any number below was computed)

Known before writing (round 2, research/dayside2_diag): contribution of R_res to slope(y | shm) is +0.079 hist,
−0.156 live 20 MW, −0.655 live 60 MW. So the 20→60 ratio is already known to be near 1/3; the test below is
therefore only partly blind. New here: the formal out-of-era prediction with an error band, the fresh 60 MW holdout
after 2026-08-25, the hourly and within-day versions, where the effect sits (|shm|, consensus), the field-volume
regressor, the 180 MW prediction, and a fix re-cleared on the current bot.

Objects. Day = mean of hours 06–23 UTC (n ≥ 17). Ŝ = gate-time traded Ŝ (history: rebuilt production Ŝ;
live: recomputed traded Ŝ ≤ 2026-08-25, then the bot's logged Ŝ). R_res = spread − c0 − Σ c_k·e_k with the frozen
end-of-archive structural map (krejzac `residual` component, same map, level-aligned). Eras: hist 2023-07..2024-12
(no teams, cap 0), 20 MW 2025-01-01..07-30, 60 MW 2025-07-31.. split into 60a (..2026-08-25) and fresh 60f
(2026-08-26..latest), 180 MW if any settled day exists when the script runs.
Note: krejzac labels 2025-11-03..11-30 as cap 20, but our own book traded 60 MW/h those days (gross 1331 MWh vs the
480 MWh a 20 MW cap allows). It is a dashboard artifact and those days are 60 MW here.

**P1 (primary, daily).** b_e = OLS slope of daily R_res on daily shm in era e. Field-impact model b_e = b0 − κ·cap_e.
κ is estimated from the 20 MW era only: κ̂ = (b_hist − b_20)/20 (b0 = b_hist, the zero-team anchor). Prediction
b̂_60 = b_hist − 60κ̂, b̂_180 = b_hist − 180κ̂. Error band: day-block bootstrap (2000 draws) of hist and 20 MW days.
HOLDS if the observed b_60 lies inside the 95 % band on BOTH 60a and 60f. Sensitivity (not decisive): anchor b0 = 0,
and 20 MW era without July 2025 (the known one-month fundamentals miss).

**P2 (hourly).** Same with hourly R_res on hourly Ŝ: (a) pooled, (b) within-day (both demeaned by day). Report the
predicted vs observed 60 MW slope and band. Not decisive on its own.

**P3 (where it sits).** Signed residual m = mean(sign(shm)·R_res) per era, δ_e = m_e − m_hist.
(a) by |shm| tercile (terciles of the pooled live |shm|): field impact predicts δ more negative in higher terciles and
δ_60/δ_20 ≈ 3. (b) by day consensus c_D = share of hours with sign(Ŝ_h) = sign(shm), split at the pooled live median:
field impact predicts δ more negative on high-consensus days. (c) hourly: hours agreeing vs disagreeing with the day sign,
signed by sign(Ŝ_h). Placebo: hist must show no pattern beyond its level.

**P4 (field volume).** Regressor = decoded field net (other teams' filled DA MW, our own fill removed) per hour from the
released curves (research/orders_decode/decode.extract_day). krejzac `full_buy` is cap × spread, not a volume, so it
cannot serve here. K̂ = −slope of hourly R_res on crowd net, 20 MW era (2025-05-16..07-30) only. Predict the 60 MW daily
R_res contribution: b_hist − K̂·cov(crowd_D, shm)/var(shm) on 60a and 60f; band from a day bootstrap of K̂.
Also K̂ re-estimated per era (stability) and day-level.

**Decision.** The cap-impact prediction HOLDS if P1 holds, or if P4 holds on both 60a and 60f with K̂ stable
(60 MW K̂ inside the 20 MW 95 % band). Only then P5.

**P5 (fix, only if the prediction holds).** Expected field position net̂_h = cap · φ(Ŝ_h), φ = linear fit of crowd/cap on
Ŝ on the 20 MW era (frozen), clipped to the 20 MW-era 1st/99th percentile of crowd/cap. Impact Î_h = K̂·net̂_h
(€/MWh, sign = direction the field pushes realised − DA). Applied to the current live book (v2rs ladder with conviction
sizing β = 0.10, q = min(cap, 0.1·|Ŝ|/2K), WEAK_S 13, prices off the live anchor) as a pure price-level shift, side and
q unchanged:
- F1: every limit p → p − Î_h.
- F2: every limit p → p − Ī_D (day mean of Î_h over 06–23: the effect is day-level).
- F3: p → p − 0.5·Î_h (half strength).
Re-clear hour by hour on the released curves with our logged orders stripped, realised' = realised − 0.0195·(n_alt −
n_act). Book cap 180 (the live setting) and 60. Report paired daily Δ vs the baseline book, HAC t, ex-top-5, months,
split 20 MW (curves from 05-16) / 60a / 60f (fresh holdout after 2026-08-25). Nothing is fitted on 60 MW data.
Honest gate: history has no teams, so Î ≡ 0 there and t_hist is undefined; Tier A/B cannot be met as written. The
proposed gate for a regime term: F passes on 60a AND 60f (same sign, t ≥ 2 pooled, ex-top-5 > 0 both), and the 180 MW
prediction is checked on the first ≥ 10 settled 180 MW days before any live use. No live change without the user's OK.

**P5 addendum (written after P1–P4 results, before any PnL was computed).** P1 held, so P5 runs. Frozen inputs from
the 20 MW era only: K̂ = 28.3 €/MWh per GW (P4 hourly, primary), φ(Ŝ) = a + b·Ŝ fit of crowd/cap on Ŝ_h (20 MW,
hours 06–23). Field cap = the game cap of the delivery day (20 or 60 on the re-clear days; our own book cap is separate).
Two variants were added before any PnL: F4 = F1 without the constant a (direction part only, because the constant is a
long price tilt, not an impact of direction); F1d = F1 with the day-level 20 MW K̂ (39.7/GW, P4b) as a sensitivity.
Baseline = current bot (β 0.10 conviction sizing, WEAK_S 13 on all days, prices off the logged anchor, which already
holds whatever D̂ bias / HB14 was live). Primary book cap 180, secondary 60.

## RESULTS
(appended below after running)

Data: hist 13188 h, 20 MW 5064 h, 60 MW 10752 h (to 2026-10-21); decoded field 2025-05-16..2026-10-11. No settled
180 MW day exists (krejzac to 2026-10-22, logged sim days to 2026-11-17, all cap 60). Full numbers: out_causal.txt, out_fix.txt.

**P1 HOLDS.** Daily slope R_res|shm: hist +0.079 (n 549), 20 MW −0.131 (211), 60a −0.628 (386), 60f −0.638 (56).
κ̂ = 0.0105 /MW [0.0065, 0.0145]. Predicted b_60 = −0.550 [−0.764, −0.335]: 60a and 60f both inside (z −0.67/−0.61).
Sensitivity: without July 2025 κ̂ 0.0099, b̂_60 −0.517 (inside); anchor b0 = 0 gives b̂_60 −0.39 (worse fit).
Day slope y|shm: hist 0.850, 20 0.647, 60a 0.328, 60f 0.136; fundamentals part (y − R)|shm stays 0.77–0.96 in all eras,
so the whole decay is in R_res.
**180 MW prediction:** b̂_180 = −1.81 [−2.49, −1.12] if the field scales with the cap → y|shm ≈ 0.78 − 1.81 ≈ −1.0
(the sign-following day book would lose at the day level). If the field stays at its 60 MW size: −0.63.
Frozen checker: check180.py (verdict once ≥ 10 settled 180 MW days with Ŝ exist).

**P2 (hourly).** Pooled: 20 MW −0.134 → b̂_60 −0.496 [−0.674, −0.336]; observed 60a −0.618, 60f −0.671, inside.
Within-day: b̂_60 −0.403 [−0.579, −0.206]; observed −0.595 / −0.724, outside (stronger than predicted).

**P3 (where it sits).** δ by |shm| tercile (low/mid/high): 20 MW −0.18/−3.23/−6.86; 60a +0.07/−9.27/−19.27;
60f −1.49/−10.05/−18.19. Monotone in |shm|, 60/20 ratio ≈ 3. Consensus: high-consensus δ 20 −5.63, 60a −15.85,
60f −16.54 vs low-consensus −0.68/−2.50/−1.64; hist placebo coefficient −1.2 (t −0.5). Hourly sign(Ŝ_h)·R:
agree/disagree 20 −3.64/−2.01, 60a −12.29/−7.21, 60f −12.33/−9.01, hist +0.55/+0.23. Pattern as predicted.

**P4 (field volume).** Field net sd 154 → 465 → 466 MW; crowd|Ŝ 5.7 → 15.9 → 15.1 MW/€ (corr 0.68/0.73/0.62).
Hourly K̂ 20 MW 28.3/GW [18.2, 36.4]; 60a 33.1, 60f 34.4 (stable, inside). The daily prediction from the hourly K̂
under-predicts (60a −0.383 vs −0.620, outside), so P4 as written fails on the day level; day-level K̂ 42.8/36.8/40.8.
Mediation R_D ~ shm + crowd_D: b_shm −0.033 (20), −0.047 (60a), −0.124 (60f); K 39.7 (t 4.5), 35.1 (t 19),
37.2 (t 14.8)/GW: the field position absorbs almost all of the shm effect. Within 60 MW dose-response: days with a
low field response slope −0.30, high field response −0.96.
**Decision: the cap/field-impact prediction HOLDS (P1 on both 60a and 60f, K̂ stable).**

**P5 (fix, current bot β 0.10, re-cleared, 395 days / 7002 h, all 60 MW — logs hold no 10-order books before).**
Baseline cap 180: 60a +5169 €/d (t 2.59), 60f +5238 (t 1.52). Paired Δ vs baseline, cap 180, all 60 MW days:
F1 −256 (t −0.76, 60f −63); F2 −30 (t −0.10, 60f +317 t 0.63); F3 −77 (t −0.52); F4 −167 (t −0.84, 60f −354 t −1.31);
F1d −303 (t −0.60; 60a −464, 60f +918 t 0.87). Cap 60: same signs. **All KILL.** A price-level shift does not help:
the impact is already priced into where the field clears, and moving our limits only trades fill size against price.
Honest gate: Tier A/B are unattainable for a regime term (no teams in history → t_hist undefined). Proposed gate:
pass on 60a AND 60f (same sign, pooled t ≥ 2, ex-top-5 > 0 both) plus the frozen 180 MW check above before any live
use. Nothing here meets it. No live change proposed; if check180 says SCALES, escalate to the user with the numbers.
