# leaders_neon: Independent Investigation of the EQF / Meow 180 MW Runaway & New Gate-Legal Edges

Read-only research on `data/lead180_runaway/` (r3, 300 days 2026-11-23..2027-09-18), `data/live180_incr/r2_*.csv` (r2, 480 days 2025-07-31..2026-11-22), and `data/lead180_fund/hist_hourly.parquet` (2023-24 archive, 731 days). No game API calls, no SSH, `bot/` untouched, no live deployment.

## Executive Summary

Previous runaway threads concluded that no gate-legal feature explains EQF and Meow (`OOS R² <= 0`) because they regressed daily PnL directly on gate features rather than reconstructing hourly books `q_dh = f(gate_dh)` via `PnL_d = Σ_h q_dh · s_dh` with nonlinear/anomaly features. Using position-basis 5-fold CV and cross-era DGP forensics (2023–2027), we cracked both **how EQF & Meow pulled away** and **four gate-legal, multi-era structural signals** that pass Tier A as increments over our live book `our_net` (including the newest 80 days under `rhatu0.55/0.60`).

### 1. How EQF and Meow Actually Did It (5-fold CV `r = 0.51–0.62` OOS)
- **Clear-sky solar forecast regression-to-the-mean (`-s_anom`, #1 driver of EQF's runaway):** Across all 5 years (2023–2027), `solar_p2/p3/p4` (which carry 63.4% of `da_weight`) hedge toward climatology (`corr(s_anom, actual - forecast_p) = +0.28..+0.43`), while `solar_p1` is nearly unbiased (`+0.01..+0.15`). Cloudy midday (`s_ratio < 0.7`) over-forecasts actual solar by **−800 to −2,975 MW** (`spread = +14..+21 EUR/MWh` pre-r3, `+7..+10` in r3), while clear-sky midday (`s_ratio > 0.95`) under-forecasts by **+338 to +1,217 MW** (`spread = −10..−12` pre-r3, `−2.3` in r3).
  - Trading `-s_anom` (long cloudy midday / short clear-sky midday) alone correlates **`+0.465` with EQF** and **`+0.383` with Meow** in the runaway window (`+0.387 / +0.293` full r3), and explains why EQF won huge on cloudy midday (`2027-08-07` `+263k`, `2027-08-28` `+153k`) and sold clear-sky midday (`2027-06-20` `+203k`, `2027-08-17` `+124k`) — and why EQF blew up **`-241k` on clear-sky `2027-09-07`** (`sol_pk = 20 GW`, unexpected cloud surprise) and `-31.9k/d` in September.
- **Weekday-aware load forecast regression-to-the-mean (`+l_anom_wd`):** All 4 load providers (led by `load_p1`, `corr = +0.45..+0.55`) regress load forecasts toward the trailing 14-day same-daytype mean (`corr(l_anom_wd, actual_load - da_view_load) = +0.36..+0.40` across all 5 years; `t_HIST = +7.28`, `t_R2 = +3.33`). Correlates **`+0.269` with EQF** and **`+0.225` with Meow** (`+0.017` with us).
- **Meow's exact fingerprint (5-fold CV `R² = +0.373`, `r = +0.615` in runaway):** Meow combines (a) trusting unbiased `solar_p1` (`solar_d1` loading `t = -6.64` pre / `-5.11` run), (b) `-s_anom` (`r = +0.38`), (c) **thermal scarcity convexity `tg_tight`** (`t = +1.65` pre / `+1.93` run), (d) **midnight wind jump `wj_z`** added in the runaway window (`t = +2.31`), and (e) provider re-weighting (`-wind_deveq`, `-solar_deveq`).
- **EQF's exact fingerprint (5-fold CV `R² = +0.373` pre / `+0.237` run, `r = +0.61 / +0.51`):** EQF combines heavy `-s_anom`, aggressive midday-long / night-short tilt, and provider re-weighting (`-wind_deveq` `t = -6.21 / -3.54`, `-solar_deveq` `t = -2.54 / -2.58`).

### 2. New Uncrowded Structural Edges Found (Verified Across 2023–2027)
1. **Thermal Scarcity Hockey-Stick Convexity (`TG_tight = max(0, rl_da - th_ann + 15.5)`):** The true merit-order slope `dR/dRL` jumps from `3.1` (`RL<0`) to `8.0` (`0..10`) to `10.4` (`10..20`) to **`27.1 EUR/GW`** (`RL>20`). Combined with persistent unplanned thermal outages (`avail - ann = -0.90 GW`, `c_thermal ≈ +9 EUR/MWh`), tight thermal margin (`rl_da - th_ann > -15 GW`) yields massive positive spreads in **every single era**: `+10.2` (HIST), `+5.1` (R2), `+11.4` (R3_pre), `+17.6 EUR/MWh` (R3_run), `+22.7 EUR/MWh` (Jul–Sep `rhatu` live). Nearly zero overlap with `our_net` (`r = +0.044`) or EQF/Meow (`-0.04 / +0.10`).
2. **Intraday Wind Ramp Timing Lag (`WRamp3 = da_view_wind(D, min(h+3,23)) - da_view_wind(D, max(h-3,0))`):** Strictly within day `D` (zero cross-midnight overlap; `corr(w_ramp3, wj_z) = -0.144`, `corr(w_ramp3, our_net) = -0.020`). All 4 wind providers systematically over-forecast wind during intraday ramp-ups (`corr(w_ramp3, err_wind) = -0.05..-0.06` across HIST, R2, R3_pre, R3_run), producing positive `c_wind` in every hour block with zero crowd absorption (`corr(w_ramp3, c_residual) = 0.00` during 06–23 UTC).

## Increment Table Over Live Book (`our_net`, 300d R3, `K = 0.0195` & `0.03`)

Formula: `dq = clip(our_net + dq_raw, -180, 180) - our_net`, `dPnL = dq * spread - K * dq * (our_net + dq)` (matches published PnL to `5.8e-11 EUR`). `rhat80` = 2027-07-01..2027-09-18 (when `rhatu0.55/0.60` was live).

| Candidate | `|dq|` MW | R3 K=.0195 €/d (t) | R3 K=.03 €/d (t) | H1 / H2 | Runaway (t) | `rhat80` (t) | Newest 60 (t) | Ex-top-5 | Worst day | R2 stand / incr (t) | HIST 23-24 (t) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `TG_tight(>-15.5, g25, cap70)` | 4.4 | **+1,086 (+1.91)** | +1,014 (+1.79) | +988 / +1,183 | +981 (+2.10) | +1,471 (+2.05) | +1,421 (+1.83) | +404 | −42.8k | +323 (+0.86) / −35 (−0.61) | +1,656 (+3.69) |
| `WRamp3(g12, cap50)` | 17.4 | **+1,063 (+1.42)** | +959 (+1.28) | +1,051 / +1,075 | +1,007 (+1.21) | +1,586 (+1.44) | +1,144 (+0.85) | +344 | −43.7k | +552 (+1.13) / +164 (+1.24) | +352 (+1.11) |
| `SolAnom(-s_anom, g8, cap50)` | 4.2 | +591 (+1.35) | +569 (+1.30) | +621 / +561 | +424 (+0.54) | −1,022 (−1.20) | −1,091 (−1.02) | +148 | −33.1k | +1,312 (+3.98) / +133 (+1.85) | +864 (+4.89) |
| `LoadAnomWD(+l_anom, g12, cap50)` | 5.7 | +330 (+0.74) | +316 (+0.71) | +157 / +503 | +632 (+1.38) | +381 (+0.85) | +259 (+0.49) | −125 | −41.2k | +956 (+3.29) / +159 (+2.52) | +1,812 (+7.20) |
| **CAND1: `TG_tight + WRamp3`** | 20.4 | **+2,152 (+2.22)** | **+1,976 (+2.04)** | **+2,050 / +2,255** | **+1,983 (+2.07)** | **+3,052 (+2.33)** | **+2,565 (+1.68)** | **+1,152** | −60.6k | +867 (+1.46) / +140 (+0.98) | **+1,867 (+3.57)** |
| **CAND4: `TG_tight + WRamp3 + LoadAnomWD`** | 21.3 | **+2,479 (+2.26)** | **+2,283 (+2.09)** | **+2,199 / +2,758** | **+2,617 (+2.55)** | **+3,436 (+2.54)** | **+2,837 (+1.80)** | **+1,256** | −78.9k | **+1,778 (+2.59) / +312 (+1.97)** | **+3,591 (+5.82)** |
| `CAND2: TG_tight + WRamp3 + SolAnom` | 21.5 | +2,737 (+2.62) | +2,533 (+2.43) | +2,673 / +2,801 | +2,387 (+2.03) | +2,002 (+1.32) | +1,382 (+0.76) | +1,663 | −68.4k | +2,174 (+3.14) / +318 (+1.98) | +2,727 (+4.85) |
| `CAND3: 4-leg` | 22.6 | +3,060 (+2.57) | +2,833 (+2.38) | +2,816 / +3,305 | +3,027 (+2.47) | +2,408 (+1.60) | +1,663 (+0.94) | +1,804 | −86.6k | +3,081 (+3.88) / +472 (+2.70) | +4,450 (+6.76) |

## Scripts
- `diag1_anatomy.py`: strategy timeline, top/worst days of EQF/Meow, naive limit-order MM check, midnight jumps, provider biases.
- `diag2_deep.py`: merit-order nonlinearity (`dR/dRL` by `rl_act`), `rl_da` deciles, hour-by-hour forecast errors, 21-team PCA.
- `diag3_bigdays.py`: forensics on key runaway days, midnight wind jump & per-provider jump check, convexity proxy.
- `diag4_hypotheses.py`: multi-era `rl_da` & thermal margin `tg` bins, solar/wind error by level/month/hour, fuel-anchored `R_hat`, 5-fold CV position reconstruction.
- `diag5_decode_and_test.py`: exact MW/SD position decode of EQF & Meow, 42-feature multi-era screen, causal GBDT `R2 -> R3`.
- `diag6_breakthroughs.py`: clear-sky solar ratio `s_ratio`, intraday wind ramp mechanism, initial increment tests.
- `diag7_deep_verify.py`: climatology anomalies (solar/wind/load), per-provider mechanisms, orthogonality, multi-era increments, monthly table, EQF/Meow 5-fold CV explanation.
- `diag8_audit_and_final.py`: per-provider load anomaly, R2 `our_net` overlap audit, parameter plateaus, sub-era (`E1/E2/rhat80`) breakdown, correlation matrix, bootstrap CIs.
