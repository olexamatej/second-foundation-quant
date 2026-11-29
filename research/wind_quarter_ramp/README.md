# Within-hour wind ramp and surprise high generation

## Registration

Use the checked-in all-hours selector at 8b774cb, its full-feed native wind head, and the identical 89 released training days / 204 dev days from wind_high_capacity. Train April 1–June 28, 2025 and score July 1–August 28, December 1–February 9 and February 10–April 24. The three evaluation blocks are disjoint but already inspected for different wind mechanisms. Only the within-hour input is new. Freeze the 80th training percentile of DA wind divided by installed capacity (about 30.485%). Gate-low means at or below that threshold. Realised-high uses the same threshold only in diagnostics.

Use only the four wind providers' D−1 11:00 UTC issue (one hour before gate). For each hourly product, compute the DA-weighted MW forecast at :45 minus :00. Require all four quarter-hours from each provider and exact dates, and match their hourly means to the pinned opening provider forecasts within 0.1 MW. Issue timestamp and opening mean agreement support reconstruction; retrospective files do not prove receipt of subhourly data by the writer. Fail on missing input. Check there is within-hour variation before scoring. No label or price in the fixture preparation.

On training gate-low hours regress the quarter-hour difference on an intercept, hourly DA MW, and the signed between-hour DA ramp (centered hourly differences within day, one-sided endpoints). Carry that fit forward. Regress the signed native residual in MW on the remaining quarter-hour signal with no intercept. Apply just this slope times the residualized signal on every gate-low test hour, zero otherwise. No hyperparameter search. Native, flag off and flag on use exactly the same loaded data and native predictions. Spread coefficients, direct features, other forecasts, order and fill policy stay frozen. The earlier hour-to-hour ramp study did not include this feature.

Primary score per UTC day is the sum of squared errors on every gate-low hour divided by 24, zero on days with no eligible hours. This weights each eligible hour equally and preserves all dates for paired inference. Also report ordinary gate-low and all-hour RMSE, high-hour identity, signed residual and squared error in surprise high and correct low hours, plus positive/negative signal, rising/falling hourly ramp, daily level and demeaned hourly shape. Slice days overlap. Start with native and the perfect-correction hindsight ceiling on gate-low upside misses. Stop if there is no headroom or quarter-hour residual variance. Require native/flag-off parity and causality. Support requires clean pooled dev PASS, day-block 95% gain interval above zero (four consecutive days resampled within each panel), positive gain after removing the five best days, positive surprise-high gain and nonnegative gate-low gain in each panel. A gate failure kills this implementation. Fewer than 100 gate-low hours or 20 exposed days per panel makes the result inconclusive. A pass warrants separate spread attribution, not trading permission. No local eval or test, select, holdout or orders.

## Input and baseline checks

The pinned gate cohort (SHA-256 0f742d97e34adef8faffe9da2411fdab8513c6c2f5fc2edea42d09ac5fa870b6) and the gate-only quarter-hour fixture (063cade6fbc3ec235b924cb14084f0f983e8dc3635a9c25e2c4a29cd925aa9f0) matched 89 training and 204 evaluation dates. The input audit checked four unique time points for each of four providers on each of 7,032 hours, with every provider hourly mean agreeing with the frozen opening provider data. The native run then matched the earlier native labels, predictions and timestamps at all 4,896 evaluation hours. Training and test gate-low residualized ramp RMS were 778.73 and 867.22 MW. The perfect positive correction on the 734 surprise hours would save 1,747,756 MW² averaged over all evaluation hours. It uses realised wind and is only a headroom check.

To reproduce, prepare the gate inputs with `python -m research.wind_quarter_ramp.prepare COHORT QUARTERS`, using the combined gate-only fixture from research/wind_high_capacity. Submit the control through `python research/wind_quarter_ramp/submit.py native COHORT QUARTERS`; use the returned native run ID with the same command for `off` and `on`, adding `--baseline RUN_ID`. The submitter builds a scoped remote bundle. The outcome audit uses only the transferred summaries and artifacts. Run `python -m research.wind_quarter_ramp.review NEW_RUNS PRIOR_RUNS NATIVE OFF ON` for the hourly parity and score checks.

## Decision

**KILL the train-fitted within-hour correction.** The incremental effect was small and adverse across all three evaluation periods. In the 3,200 gate-low hours, native RMSE was 2,135.47 MW and the corrected RMSE was 2,135.87 MW. Of these, 734 hours on 121 days turned out high and 2,466 on 174 days remained low. The correction worsened RMSE in both groups. The mean absolute forecast change was 9.30 MW per eligible hour. The average native underprediction in the target surprise group was 2,935.90 MW and became 2,935.99 MW. All 1,696 gate-high predictions were identical.

| Eligible slice | Hours | Days | Native RMSE, MW | Corrected RMSE, MW |
|---|---:|---:|---:|---:|
| Summer | 1,239 | 59 | 1,855.54 | 1,856.13 |
| Winter | 818 | 64 | 2,362.63 | 2,362.99 |
| Spring | 1,143 | 71 | 2,245.00 | 2,245.25 |
| Surprise high, all panels | 734 | 121 | 3,415.69 | 3,416.02 |
| Correct low, all panels | 2,466 | 174 | 1,563.63 | 1,564.12 |

The seasonal rows partition gate-low hours. The last two rows partition the same hours by realised outcome; their day counts overlap. Removing the five most favorable days left a mean daily loss of 1,650 MW². Both halves lost. The registered four-day block interval for mean daily improvement was [−2,048, −153] MW² on the fixed 24-hour denominator. The all-hour daily level RMS rose 1,774.63→1,774.77 MW and demeaned shape RMS rose 1,356.10→1,356.32 MW.

The training slope was −14.6 MW per extra 1,000 MW of within-hour rise after controlling for hourly DA level and ramp. A post-run attribution from the saved hourly predictions showed residual slopes of approximately +146, +46 and +41 MW per 1,000 MW in the three evaluation blocks. This sign reversal explains the loss, concentrated on positive within-hour signals. Those three descriptive estimates reuse the evaluation outcomes. No alternative coefficient was selected or scored. Reversing the sign would require a new hypothesis and untouched dates. The older test panels overlap other wind research. No spread, order, fill or auction re-clear was scored.

| Arm | Run ID |
|---|---|
| Independent native | 20261129T020803Z_dev_full_feed_native_wind_baf733 |
| Flag off, identical | 20261129T020902Z_dev_quarter_ramp_wind_658ff2 |
| Flag on | 20261129T020905Z_dev_quarter_ramp_wind_a30d51 |

All three remote dev runs passed the causality probe and used fingerprint 2c5f998dd6a22cc7. Leaderboard, paired diagnose, per-hour parity, mask counts and independent reconstruction of each daily score agreed. The failover Hub exposes the summary and artifact downloads. Its ledger does not transfer with them, so the scratch ledger command returned no rows.

```
GATE[dev]: FAIL vs 20261129T020803Z_dev_full_feed_native_wind_baf733 | raw_Δ=-1101.1545 | trimmed_Δ=-940.5761 | boot_p5=-1823.4677 | DM(lag=4) p=0.0208 | risk_adj_Δ=-1551.0416 | tail_Δ=-1384.5024 | cvar_ok=True(info)
VERDICT: t=-2.33 vs req=1.65 (deflate n=1) | shrink_Δ=-1101.1545 (tried #1) | MDE=1175.1027  <- WORSE: significantly worse than baseline
```
