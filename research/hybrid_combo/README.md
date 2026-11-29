# Hybrid spread forecast: production + clean-room pieces

Analysis research on saved OOS per-hour predictions (not a gated harness run; no number here is a gate claim).
Written BEFORE any number was computed. Results are appended below.

## Data
331 test days 2025-10-01..2026-08-27 (7,944 h). Production `prod_extras1.parquet` (e_solar/e_wind/e_load/e_thermal, GW, vs production DA blend; s_struct = c . e with
history c = [-1.40, -19.47, -19.13, 21.23, -10.76] (const, solar, wind, load, thermal; recovered exactly by OLS of s_struct on the e's)); clean room `oos_preds.parquet` (drop=none: zS zW zD zT, GW vs
auction blend); realised fundamentals `cleanroom/data/r2/hourly.parquet`. Realised surprises for coefficient fitting, all defined vs production blend so every fold can use all R2 days since 2025-07-31:
rS=(solar-solar_da), rW=(wind-wind_da), rD=(demand-load_da), rT=min(thermal_avail-announced,0), GW.

## Walk-forward protocol
Test month m (11 months). Everything fitted on R2 days strictly before the first day of m (expanding, monthly refit, first fold uses 2025-07-31..2025-09-30). No test-day information used.
Coefficient refit ("c refit") = OLS of the realised spread on the four realised surprises (rS,rW,rD,rT), intercept estimated then DROPPED at prediction (clean-room rule (a)), applied to predicted surprises.
Shrinkage ("beta") = slope through origin of realised surprise on predicted surprise per technology, training hours only, clipped [0,1]; beta=1 for a technology with < 500 training hours of that predictor.

## Candidates (7)
1. prod s_struct as is (history c).
2. prod e's with c refit walk-forward on R2.
3. per-tech best-of: S = clean-room zS, D = clean-room zD, T = prod e_thermal, W = 0.5*(zW + prod e_wind recentred by expanding train mean of (e_wind - rW) bias); c refit on R2 as above.
4. (3) with each predicted surprise multiplied by its beta (training-fold reliability).
5. 50/50 of (3) and prod s_struct (candidate 1).
6. Sizing test: best of 1-5 by net PnL (60 MW, K=0.0195) scored with sign sizing (q=cap) vs proportional (q=min(cap,|S|/2K)) at each K.
7. (3) with intercept re-estimated each fold as mean(train spread - c.z_pred) instead of dropped.
References (not candidates): prod s_final (live forecast), clean-room spread_a.

## Metrics
MSE skill vs 0, correlation, sign hit rate (nonzero forecast), frictionless 60 MW sign PnL, net PnL with q=min(cap,|S|/(2K)), cost K q^2 per hour, K in {0.0195,0.066,0.085} (sizing K = cost K), cap 60 and 180.
Daily sums; Newey-West t (lag 7); months +/-; mean after dropping top-5 days; paired daily-difference t vs candidate 1 and vs prod s_final.

## Decision rule (pre-registered)
Recommend the candidate with the highest net daily PnL at K=0.066 averaged over cap 60/180 among those with paired t >= 2 vs s_final at K=0.0195 and K=0.066 at 60 MW (else
the one with the highest t vs s_final, flagged as "not significant"); ties (|t diff|<1 between candidates) go to the simpler recipe. Candidate 6 chooses the sizing rule.

---
# Results (analysis.py, sizing_out.py; csv in out/: results, paired, sizing, fold_coefs)
Net EUR/day, proportional sizing q=min(cap,|S|/2K), cost K q^2, K = sizing K = cost K. t = Newey-West lag 7 on daily PnL; "t vs sF" = paired daily difference vs prod s_final (same K, same sizing).

| cand | skill % | corr | hit % | frictionless sign 60 | net 60 K.0195 (t vs sF) | net 60 K.066 (t vs sF) | net 180 K.0195 (t vs sF) | net 180 K.066 (t vs sF) | months +/- (60, K.066) | ex-top5 60 K.066 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 prod s_struct | -0.32 | .136 | 54.6 | 8884 | 7245 (2.93) | 4213 (3.28) | 13831 (3.20) | 539 (4.54) | 8/3 | 2481 |
| 2 prod e, c refit R2 | +0.30 | .134 | 54.6 | 9108 | 7210 (2.94) | 4253 (3.33) | 13985 (3.25) | 1485 (4.87) | 8/3 | 2532 |
| 3 hybrid best-of, c refit | -0.34 | .149 | 54.8 | 8571 | 7036 (2.16) | 3846 (2.38) | 12760 (2.31) | 1439 (3.63) | 6/5 | 2211 |
| 4 (3)+shrink | +0.12 | .142 | 54.7 | 8043 | 6626 (1.85) | 3547 (2.08) | 11803 (2.01) | 1771 (3.71) | 7/4 | 1891 |
| 5 50/50 (3)+(1) | +0.57 | .150 | 54.7 | 8923 | 7300 (2.75) | 4689 (3.43) | 15258 (3.34) | 2611 (5.02) | 7/4 | 3097 |
| 7 (3)+refit intercept | -1.17 | .136 | 54.0 | 6844 | 5302 (1.18) | 2507 (1.44) | 8669 (1.40) | -1069 (2.51) | 5/6 | 797 |
| ref prod s_final | -6.51 | .085 | 52.1 | 4537 | 2990 | -85 | 1043 | -11700 | 5/6 | -1843 |
| ref clean-room spread_a | -0.24 | .148 | 54.7 | 7660 | 6366 (1.89) | 3238 (2.00) | 11049 (1.98) | 689 (3.30) | 7/4 | 1466 |

Paired vs candidate 1 (60 MW, K .0195 / .066): C2 t -0.11/+0.18; C3 -0.14/-0.27; C4 -0.39/-0.47; C5 +0.06/+0.61; C7 -1.3/-1.2. At 180 MW K .066/.085: C2 +1.90/+2.44, C5 +1.34/+1.53.
Nothing beats prod s_struct at |t| >= 2 except C2 at 180 MW with high K (t 1.9-2.4, the only >2 hit among 21 paired tests, so weak evidence).

Findings
- The loss is in the layers after s_struct (ridge on trailing spreads + drift shift): every candidate beats s_final at t 2-5 (K .066, 180 MW).
- Swapping in clean-room zS/zD (C3) does not help (corr .149 vs .136 but PnL -3%); low solar beta in fold 1-2 (0.05-0.5) shows the clean-room solar is poorly aligned with production's blend-defined target early on. Shrinkage (C4) and intercept refit (C7) hurt.
- 50/50 with prod (C5) has the best raw net at 180 MW/K .066 (+2.6k vs +1.5k) and best ex-top-5, but not significantly different from C1/C2 (t 0.6, 1.3).
- Sizing (C6, best by pre-reg = C5, also C2): proportional beats sign sizing at K .066/.085 (180 MW sign sizing is -24k/day, prop +2.6k); at K .0195 sign vs prop is a wash at 60 MW (7.4k vs 7.2k), prop better at 180 (14.0k vs 12.2k). Use proportional.
- At K .066 the 180 MW phase earns ~0 to 1.5k/day vs 13-14k at K .0195: self-impact K, not forecast, dominates the 180 MW result.

# Recommended recipe (candidate 2; chosen by the pre-registered rule: all of 1,2,3,5 pass t>=2 vs s_final at both K; differences among them are below t 1, so the simplest, prod pieces only, wins)
Optional upside: candidate 5 (see below), not required.
1. Keep production's four ridge imbalance predictions e_solar, e_wind, e_load, e_thermal (GW vs production DA view, unchanged).
2. S_struct = c_S e_solar + c_W e_wind + c_D e_load + c_T e_thermal, NO intercept (not c0 = -1.40).
3. Refit c monthly (first day of each month, expanding window since 2025-07-31, all days strictly before): OLS of the realised hourly spread on the four realised surprises
   rS=(solar-solar_da)/1e3, rW=(wind-wind_da)/1e3, rD=(demand-load_da)/1e3, rT=min(thermal_avail-announced,0)/1e3 (intercept fitted, then dropped). Result converges to roughly
   c = (-17.5, -17.0, +19, -9) EUR/MWh per GW (fold table: out/fold_coefs.csv; history c was -19.5, -19.1, +21.2, -10.8).
4. Final S-hat = S_struct. Remove the trailing-spread ridge and the drift shift from the sizing forecast (they cost ~4k/day at 60 MW sign-equivalent in this replay, t 3).
5. No shrinkage. Size proportionally: q = min(cap, |S|/(2K_size)) with sign(S) as side; K_size >= 0.066 is the safer choice at 180 MW (net PnL positive at both K .0195 and .066, ~1.5k vs 540 at K .066 for history-c; sign sizing at 180 MW loses -24k/day if K=.066).
Optional candidate 5: S = 0.5*S_struct(c refit, above) + 0.5*S_hybrid where S_hybrid = c . [zS_cr, 0.5*(zW_cr + e_wind - bias_w), zD_cr, e_thermal] with bias_w = expanding train mean of (e_wind - rW);
   gives +1.1k/day more at 180 MW K .066 but needs the clean-room solar/demand pipeline live and is not significantly better (t 0.6 vs C1; (3) alone is not better than C1).
Caveats: prod replay uses 2023-24-only ridge fits (live ridge may differ); c fit on training days overlaps the clean-room blends differently; one test period; 7 candidates + 21 paired comparisons, no multiplicity correction; crowding of self-impact K not modelled.
Saved per-hour predictions: out/recipe_hourly.parquet (recipe_S = candidate 2; plus prod_s_final, hybrid_c3, blend_c5, cr_spread_a, e_*).
