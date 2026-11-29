# t_solar_hunt: a gate-legal solar signal for the "nosolar" book

Research only. Nothing in `bot/` changed, nothing deployed. Data came only from the sf.krejzac.cz mirror (`/tmp/sfk/full_r2|r3|r3_live.csv`, plus `r3_tail.csv` and `load_r2|r3.csv` fetched from the mirror, 2025-07-31..2028-03-16) and the released curves. No game API call was made.

**Verdict: no solar signal passes. All three pre-registered increments are KILL.** Several signals do predict the solar error, with IC up to +0.17. Their IC with the spread is about 0, though, and the R2 edge disappears or flips in R3 at 180 MW. The DA price already contains the predictable part of the solar error. The spread follows only the unpredictable part, which is the −17 €/GW slope from the brief.

## Idea by idea

The screen covers hours 8–15 unless noted. All trailing statistics use days ≤ D-2. The unit position is q = −sig (1 MW per GW of predicted error), and the unit is € per day.

| # | idea | mechanism | legality | number | verdict |
|---|---|---|---|---|---|
| 1 | forecast vintages and revisions | a newer run reveals bias, as in the wind jump | The mirror exposes only the gate run, one value per hour (schema: `forecasters_mw` array[4], `known_at_gate`). Vintages l17/l9/l1 exist only in the game feed. | Already done in `research/rev_solar`: the archive IC is real (−8 €/z, t≈−3, sell on an upward revision), but the increment over the book is KILL in 16/16 cells and flips sign between the R3 halves. Fresh vintages need the game API. | KILL (prior), cannot be extended under the data rule |
| 2 | D-1 nowcast | intraday solar for D-1 morning known at the gate | `diagnostic_nowcast.*` is `known_at_gate`, but it is a "simple forecaster-deviation transform", the same family as p1dev (already killed). `oracle.*` is ex post and illegal. Realised values only from D-2. No intraday solar feed exists. | — | no legal data |
| 3 | per-provider re-weighting | walk-forward ridge per hour with or without intercept, best single provider, windows of 60 and 120 days | legal (lag 2) | IC(se) +0.05..+0.11 but IC(spread) −0.02..+0.05. rw_int_60: R2 +47 t2.98, R3 −28 t−1.43. All 6 variants are R2 + / R3 −. | KILL |
| 4 | shape and shoulders | DA shape vs the trailing 14-day realised shape relative to noon | legal | Shoulder errors are smaller (1.9–2.2 GW vs 3.0 at the level) and only slightly more predictable (IC 0.12 vs 0.09), with the same −16 €/GW slope. The shape signal has the wrong sign: 8–17 unit −23 t−2.65, R2 t−2.0, R3 t−1.8. | KILL as designed; the flipped sign went to increment C1 → KILL |
| 5 | clear-sky envelope | forecast/envelope ratio r, envelope = trailing 30-day max per hour, lag 2 | legal | **The skew hypothesis is reversed.** At r ≥ 0.8 the error is +0.8..+1.7 GW (realised above DA), stable in both eras: providers shrink clear days toward climatology. But the spread does not follow in R3: in R3 summer at r 0.8–0.9 the spread is +17.8 and the book is already −36..−180 MW there. Bin-mean signal: R2 +42 t3.79, R3 −7 t−0.56, newest 60 −53. Fixed "saturation" prior: R2 t−3.25. | KILL |
| 6 | cross-variable | frontal weather couples wind, solar and load errors | same-day errors are ex post; gate-legal proxies are the jump z, the wind DA anomaly and provider dispersion | same-day corr(se, wind err) −0.11..+0.05 and corr(se, load err) −0.10..+0.05 by era and season. Gate proxies: \|r\| ≤ 0.09. The sim's solar errors look independent of wind and load. | KILL |

## Pre-registered increments (written in `incr.py` before any increment result)

- G = 40 MW/GW × cap/180, |dq| ≤ G, |q0+dq| ≤ cap. The increment is added on top of `team.net_energy_mwh`.
- C1 SHAPE_FLIP: dq = +G·shape, hours 8–17. The sign comes from the R2 screen, so R3 is out of sample.
- C2 ENV: dq = −G·envsig (expanding bin mean of the error by r, net of the overall bias), hours 8–15.
- C3 RW: dq = −G·rw_int_60, hours 8–15.

Exact re-clear (curves 2026-05-06..2027-12-19, live book stripped, then re-added with a market order dq), Δ €/d:

| cfg | ALL | R2 (60 MW) | R3 (180 MW) | newest 60 | ex-top-5 | worst | months + | z_comb |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C1 SHAPE_FLIP | +342 t1.66 | −6 t−0.05 | +808 t1.76 | −1020 t−1.55 | +127 | −31.9k | 19/29 | 1.20 |
| C2 ENV | +94 t0.43 | +125 t1.65 | +52 t0.10 | −2454 t−2.39 | −69 | −50.7k | 12/29 | 1.24 |
| C3 RW | −236 t−0.79 | +172 t1.34 | −783 t−1.15 | −928 t−1.08 | −486 | −54.3k | 12/29 | 0.13 |

Linear proxy over all days to 2028-03-16 (K 0.0195; K 0.03 is within 5 %):

| cfg | ALL | R2 | R3 | newest 60 | z_comb | placebo (20 circular day shifts) |
|---|---:|---:|---:|---:|---:|---|
| C1 | +284 t1.42 | −9 | +576 t1.49 | −50 | 1.00 | real +284 vs placebo −218 ± 111, rank 0/20 |
| C2 | −79 | +143 t1.90 | −300 | −1888 | 0.86 | rank 8/20 |
| C3 | −279 | +187 | −745 | +558 | 0.06 | rank 9/20 |

Tier A fails for all three: no config is positive in every era with a positive newest 60. Tier B fails for all three: z_comb ≤ 1.24. C1 is the only one that beats its placebo, but its R2 is flat. A midday increment loses about −200 €/d on average when its timing is random (placebo mean), so the "edge" is about +500 €/d over random timing, only in R3, with t 1.8. Not enough.

## Proposal

Nothing to deploy. If someone wants to keep watching, C1 is the only candidate (rollback: remove the leg). Re-test it after game summer 2028, when the curves extend that far.

## Risks and what was not tested

- Vintage revisions (idea 1) cannot be extended past 2027-07-01 without the game API.
- The envelope uses realised values, not a geometric clear sky (`bot/solar_geometry` was not used). A geometric envelope would drop the 30-day lag, which matters in spring.
- The increments are scored against the actual live net. In R3 that net includes other legs that already lean short on high-solar hours (−36..−180 MW at r ≥ 0.8). The solar information may already be partly in the book through S_hat, the hour-shape tilt or the crowd.
- The newest 60 days are winter (Jan–Mar 2028) with little solar, so they say little about solar.

Files: `panel.py` → `screen.py` (idea 3) → `screen2.py` (ideas 4–6) → `incr.py proxy|reclear`. Outputs are in `out_*.txt`.
