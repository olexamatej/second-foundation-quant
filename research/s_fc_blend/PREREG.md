# s_fc_blend PREREG (written 2026-11-29 06:17 UTC, before any result)

## Prior work (do not redo)
- `research/t_solar_hunt` #3 (8fe96e8): solar per-provider reweight. It used a walk-forward ridge per hour and the best single provider over 60/120 d windows. KILL (R2 +, R3 −).
- `research/rev_provider` (f7c9226, ec80dca): inverse-MSE weights (N 28/56) on the wind/load **revision** jumps. KILL. Wind w56 correlates 0.999 with equal weights.
- Untested: the **level** of the wind/load DA view vs a trailing-accuracy blend, short windows (7/14/28 d), per-hour-of-day weights.

## Signal (gate-legal)
For tech τ ∈ {wind, load, solar} at delivery day D, hour h, `f_i` = provider i's `forecasters_mw`, `dav` = `da_view_mw` (fixed `da_weights`). Trailing absolute error `MAE_i` is computed over delivery days D−N−1..D−2, so every day is settled before the D−1 12:00 gate. If fewer than N/2 days are available, the gap is 0.
`gap_τ = (blend_τ − dav_τ) · spread_per_mw_eur_τ` (EUR/MWh, the sim's own price sensitivity). `G = Σ_τ gap_τ`.
Leg at 180 MW: `q = clip(4 · G, ±60)` MW (R2 60 MW days: q/3). Solar enters only in months 4–9.

| name | blend | window | weights by hour? |
|---|---|---|---|
| **B14h** (primary) | inverse-MAE weights, w_i ∝ 1/MAE_i | 14 d | yes, per hour of day |
| BEST7h | single provider with min MAE | 7 d | yes, per hour of day |
| B28 | inverse-MAE weights, wind + load only (no solar) | 28 d | no, all hours pooled |

## Evaluation
- `spread_per_mw_eur` is constant in the sim (wind −0.0191, solar −0.0195, load +0.0211; r3live std 0). These constants are used in every era, because R2/R3 CSVs lack the column.
- Exact curve re-clear: harness `research/s_c2_reclear` / `rhat_mm_verify`. The leg is a market-order increment over the logged own book, clipped to the cap. k 0.02 is primary; k 0.028 is also reported.
- S26 = 2026-05-06..09-30 (60 MW), S27 = 2027-04-01..09-30 (180 MW), both re-cleared.
- 2028 proxy = 2028-04-20..05-28 (r3live). This window has no curves, so it uses the linear proxy `q·(s − K·(n+q))` with K 0.0195 / 0.03.
- Tier B pass: z = (t_S26 + t_S27)/√2 ≥ 2, both summers > 0, ex-top-5 > 0 in both, placebo (circular day shifts 5..59 by 3) share t ≥ real < 10 %.
- All 3 variants are reported. No window, gain or variant is chosen after looking.
