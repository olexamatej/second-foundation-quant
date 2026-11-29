# sf_ideas/provider_blend: recency-weighted provider estimate of ê_tech

Hypothesis: the simulator's DA blend weights are fixed, but which provider run is most accurate drifts over
time. A recency-weighted estimate of actual from the provider runs should give a better ê_tech = actual_hat − blend.

## What v2 does today (read from `bot/_v2_core.py`, `bot/strategy_v2r.py`)
- ê_tech (solar, wind, load, thermal) comes from a ridge (λ = 50, standardised columns) on the
  `{tech}_{provider}_vs_da` features (provider run − blend, 4 providers × 3 techs), hour dummies, DA cf, cf²,
  thermal announced, and the feed extras. **It is fully pooled: every finished row before the cutoff has equal weight.**
- History: refit at every gate (expanding window from 2023-01-01). Live: `cutoff = min(gate, t_end)`, so every
  live day uses **one fit frozen at 2024-12-31**.
- Ŝ = final ridge on [v1 features, s_struct], s_struct = c0 + Σ c_tech·ê_tech, then the v2r lag-1 overlay, then
  the v2rb drift.

## Pre-registered scheme (written 2026-11-29 ~00:08 UTC, before any result)
**ONE scheme: exponential-decay row weights in the four imbalance ridges.**
- Same features, same λ = 50. Row weight w = 0.5^(age_days / HL), age measured from the cutoff, max weight 1.
  The standardisation (μ, sd) and the normal equations use w. c, the final ridge and the overlays stay pooled.
- Plug into Ŝ additively: Ŝ' = Ŝ_A + b·(s_struct_decay − s_struct_pooled), where b is the raw-unit coefficient
  of s_struct in the pooled final ridge at that cutoff. Only the ê part of Ŝ changes.
- **HL chosen on 2023-07..2023-12 only**, from {14, 30, 60, 120} days, by the MSE of s_struct against the realised
  spread (walk-forward, daily refit at the gate). This is a forecasting metric, not PnL. If pooled (HL = ∞) has a
  lower MSE than every HL on 2023 H2 → KILL without a PnL run.
- Evaluate with the chosen HL: `research/sf60_diag/rollback/hist180.py` engine (550 d, 180 MW/10,
  K 0.0087/0.02/0.028, drop-top-5, months +/−) and the live replay.

## Decision rule
- **SHIP** only if history Δ > 0 at all three K with t ≥ 2.5, drop-top-5 > 0, **and** live Δ ≥ 0.
- Otherwise **KILL**. No second HL, no second scheme.

## Result (run 2026-11-29 ~00:15 UTC)
`compute.py --select`, 2023-07..12 walk-forward (4,416 h, refit at every gate, extras on):

| ê model | MSE(s_struct − spread) |
|---|---|
| **pooled (v2 today)** | **1,969.4** |
| HL 120 d | 1,986.8 |
| HL 60 d | 2,022.6 |
| HL 30 d | 2,096.0 |
| HL 14 d | 2,213.9 |

MSE rises steadily as the half-life gets shorter. Every recency weighting forecasts worse than pooling.

Diagnostic only, run after the verdict (not decision evidence): the same comparison on 2024 gives the same ordering.
| window | pooled | HL 120 | HL 60 | HL 30 | HL 14 |
|---|---|---|---|---|---|
| 2024-01..06 (4,368 h) | **2,819** | 2,829 | 2,848 | 2,898 | 3,043 |
| 2024-07..12 (4,404 h) | **2,562** | 2,582 | 2,626 | 2,702 | 2,823 |

## Verdict: **KILL** (pre-registered rule: pooled beats every HL on 2023 H2)
No PnL run, no live replay, nothing to change in `bot/`. The hist180 / live harnesses were not run, because the
pre-registered rule stops before them.
- The ridge already sees each provider's deviation from the blend (`{tech}_{p}_vs_da`), so "which provider to
  trust" is already learned. Giving recent days more weight only adds estimation noise. Provider skill does not
  drift fast enough to pay for the smaller effective sample.
- Live check not possible in the time box anyway: the live caches (`/tmp/sr`, `/tmp/sfx/rollback`,
  `research/sim_realised/out/live_h.parquet`) hold the blend and the actuals, but not the per-provider runs.
- Side fact worth knowing: live v2 uses one ê fit frozen at 2024-12-31 (`cutoff = min(gate, t_end)`). A recency
  scheme would need a live-actuals ingestion path first. Given the history result, that path is not worth building
  for this idea.

## Files
`compute.py` (walk-forward weighted ridge, `--select` = the pre-registered HL selection; without it, writes ΔŜ per
hour to `out/`, which is not committed).
