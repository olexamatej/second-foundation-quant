# runaway_wind_err: can a gate-time forecast of the wind error explain EQF/Meow? Verdict: KILL

Data: `data/lead180_runaway/` (Lufy VM, r3 180 MW, 2026-11-23..2027-09-18). Script: `step1.py` (cache `data/runaway_wind_err/pred.parquet`).
Target: hourly wind error `err = actual - da_view`. Check: `c_wind = spread_per_mw*err` (corr 1.0000, spm about -0.019 EUR/MWh per MW).
Model: walk-forward ridge, refit for each day D on days <= D-2 only, with a 32-day warm-up. Features (all known at the gate): provider minus da_view (p1..p4), provider dispersion,
da_view level, da_view hourly ramp, D-1 mean DA, per-hour trailing 14-day error bias lagged 2 days. Vintage/revision features are not possible because the VM has no revision history.

## Step 1: predictability and the leaders
- The wind error is somewhat predictable OOS: hourly R2 0.069 (corr 0.28), day-mean corr 0.29.
- corr(day PnL, realised day c_wind / **predicted** c_wind):
  | window | n | EQF | Meow | us |
  |---|---:|---:|---:|---:|
  | all | 268 | -0.24 / -0.05 | -0.14 / -0.03 | -0.03 / 0.02 |
  | pre 05-15 | 141 | -0.22 / 0.01 | -0.18 / 0.01 | -0.04 / 0.07 |
  | since 05-15 | 127 | -0.24 / -0.13 | -0.09 / -0.08 | -0.02 / 0.02 |
- Walk-forward OOS R2 of day PnL on predicted c_wind is EQF -0.005 and Meow -0.003.
- Reading: EQF's link to the realised wind component (-0.24, not the preliminary -0.47) holds before and after the runaway alike. That fits a standing net-short book that gains when wind comes in above forecast, not a gate-time forecast of the wind error. A gate-legal wind-error forecast explains about 0 % of their day PnL.

## Quick overlay check (r3-only: forecasts exist only in r3)
q_h = clip(a*pred_c_wind_h, ±80), added to the live `our_net` with a 180 cap. Increment net of impact K*(new^2 - old^2):
| a (MW per EUR) | K | mean/day | t | ex-top-5 | worst day | newest 60 |
|---|---|---:|---:|---:|---:|---:|
| 5 | 0.0195 | 1205 | 0.38 | -1469 | -202396 | 4714 |
| 5 | 0.03 | 491 | 0.16 | -2179 | -202795 | 4231 |
| 10 | 0.0195 | 1085 | 0.30 | -1796 | -206355 | 6460 |
| 10 | 0.03 | 128 | 0.04 | -2748 | -206805 | 5815 |
The monthly signs alternate (Dec -22k, Mar +12k, May -11k, Jun +10k, Aug -8k, Sep +17k). The overlay fails Tier A and Tier B, and there is no hist test (r3-only). There is also no way to check its overlap with the live 80/40 revision jump (no revision data).
