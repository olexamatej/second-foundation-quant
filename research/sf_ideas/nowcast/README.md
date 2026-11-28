# sf_ideas/nowcast: persistence nowcast of the per-tech imbalance residual as an Ŝ overlay

Read-only. Nothing in `bot/` is edited or deployed.

## Step 0: does v2 already use lagged per-tech errors? (checked before any fit)
No. `bot/_v2_core.imbalance_features` uses only gate-time forecasts: provider runs minus DA blend, DA CF and CF²,
hour dummies, thermal announced, and the extras (run revision, returning outages). There is no realised
`wind_mw/solar_mw/demand_mw`. `bot/wind_level.py` uses analog days' errors (settled archive days, matched on the
forecast level), not D−1's own error. `_v2rb_core.shift` uses spread residuals ≤ D−2 only. So the hypothesis is not
already in the book.

**Prior art: `research/sf60_h1` (FAIL).** It tested provider-error persistence (actual − forecaster mean, mean over
D−1 00–10 etc.) as an OLS overlay on the live proxy. All arms had t < 1.3 and negative ex-top-5. This study differs
in three ways only: (a) the error is the residual of v2's own imbalance ridge, r = (actual − DA view) − ê_v2, i.e. only
the part Ŝ does not already carry; (b) the predictor is the latest gate-legal hours; (c) the loading decays with lead
time, with a single decay parameter per tech, not hour by hour. The prior is therefore weak.

## Gate-legal data
Gate = D−1 12:00 UTC. The brief releases D−1 00–11 (`research/hour_block`, `research/shadow_eval`). To be safe the
predictor uses D−1 hours 08–10 only (hour 10 ends at 11:00, ≤ gate − 1 h).

## Pre-registered model (written 2026-11-28, before any result)
For tech ∈ {wind, solar, load}:
- r_tech(D,h) = e_tech(D,h) − ê_tech(D,h), with ê from `v2.fitted` at each month's first gate (out of sample, the same
  scheme as `bot/wind_level.settled_days`), in GW.
- x_tech(D) = mean r_tech(D−1, 08..10). For solar, skip if the D−1 08–10 hours are dark (never in practice).
- r̂_tech(D,h) = a_tech · ρ_tech^(lead), lead = (24 + h) − 9 hours (h=0 → 15 h, h=23 → 38 h).
- a, ρ fitted by least squares on 2023-07-01..2023-12-31 only (grid ρ ∈ {0.80,…,0.99}, a closed-form). Frozen after.
- Overlay: Ŝ' = Ŝ_A + Σ_tech c_tech · r̂_tech, with c_tech the structural coefficients from the same month's
  `v2.fitted` (€/MWh per GW, ≈ −19.5 wind, −19 solar, +21 load). A tech whose fitted a·ρ^15 has |·| < 0.01 GW drops out.
- Side/size/limits: unchanged live book (A = `v2rs0.0195_20_0.5`), only Ŝ changes.

## Evaluation and decision rule (fixed before looking)
1. **Screen (history, 2024 only, out of sample for φ):** corr(c·r̂, spread − Ŝ_A) and its t. Reported, not decisive.
2. **History gate:** `research/sizing/evaluate.py` engine (same as `research/sf60_diag/rollback/hist180.py`),
   2023-07..2024-12, 180 MW/10, K_real ∈ {0.0087, 0.02, 0.028}, paired against the A files of that harness.
   Report Δ €/day, t, drop-top-5, months +/−, and the 2024-only Δ (out of sample for φ).
3. **Live:** `research/sf60_diag/rollback/live.py` engine incl. the 35 actual 60 MW days.

**SHIP** only if history Δ > 0 at all three K with t ≥ 2.5, drop-top-5 > 0 at all K, **and** live Δ ≥ 0 at 180 MW
projection and on the 60 MW days. **Otherwise KILL.** If the history gate fails, the live step is not needed for the
verdict and is skipped for the time box (stated as such).

## Result (run 2026-11-28): **KILL**
Fit on 2023 H2 (`fit_out.txt`). ρ = 0.99 for all three techs, which is the edge of the pre-registered grid, so the
error barely decays over 15–38 h. In GW, r̂ = a·ρ^lead·x:
| tech | a | a·ρ^15 | a·ρ^38 | corr(r̂, r) 2023H2 (in) | corr(r̂, r) 2024 (oos) |
|---|---|---|---|---|---|
| solar | +0.105 | +0.090 | +0.072 | +0.09 | +0.15 |
| wind | +0.216 | +0.186 | +0.147 | +0.18 | +0.18 |
| load | +0.241 | +0.207 | +0.164 | +0.10 | +0.20 |

The residual persistence is real and holds out of sample. It does not reach the spread residual, though: corr(overlay,
spread − Ŝ_A) is only +0.04 (2023H2) and +0.05 (2024), with sd(overlay) of 7 €/MWh. The 2024 sign hit goes from 0.596
to 0.595 and 10 % of hours flip side. This matches sf60_h1, where the residual's day-D wind error is the driver, and only
≤ 0.2 of that error is persistent. Wind's +0.18 corr carries ~3 % of the residual variance.

History gate (`hist.sh` → `table.py`, `hist_out.txt`). This is the research/sizing engine with the rollback harness's
A sizer, 2023-07..2024-12, 180 MW/10, paired against `research/sf60_diag/rollback/out/hist/kr*/A_180_10.csv`. The
parity re-run of A with the original rec gives max |Δ| 0.0 €.
| K_real | A €/d | Δ €/d | t | drop-top-5 | months +/− | 2024-only Δ (t) |
|---|---|---|---|---|---|---|
| 0.0087 | 39,130 | +990 | 0.64 | −371 | 11/7 | +653 (0.33) |
| 0.02 | 33,461 | +577 | 0.37 | −777 | 11/7 | +260 (0.13) |
| 0.028 | 29,448 | +284 | 0.18 | −1,066 | 11/7 | −17 (−0.01) |

Verdict: the pre-registered rule needs t ≥ 2.5 and a positive drop-top-5 at every K, and this fails both by a wide
margin. **KILL.** As pre-registered, the live replay (`rollback/live.py`) was skipped because it cannot change the
verdict. It would also need live OOS ridge residuals that the shadow_eval engine does not carry. No bot diff.

## Reproduce
```
.venv/bin/python -I research/sf_ideas/nowcast/nowcast.py   # fit_out.txt, out/rec_nowcast.parquet
research/sf_ideas/nowcast/hist.sh                           # out/hist/kr*/A_180_10.csv (~10 s)
.venv/bin/python -I research/sf_ideas/nowcast/table.py      # hist_out.txt
```
`out/` is not committed.
