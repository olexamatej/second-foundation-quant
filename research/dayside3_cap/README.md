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
