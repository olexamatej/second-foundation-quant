# Does the solar energy ridge add risk?

## Original replay

The original matched 74-day HB14 replay had a daily PnL standard deviation of **€36,772** for native and **€37,031** for the ridge. The variance ratio was **1.014**, with a descriptive paired seven-day moving-block 95% interval of **0.935–1.105**. The data do not distinguish a small increase from a small reduction in overall PnL variance.

| Downside measure | Native | Ridge |
|---|---:|---:|
| Days with negative PnL | 27 | 25 |
| Downside RMS, EUR/day | 22,572 | 23,100 |
| Mean PnL in the worst 10% of days, EUR/day | −54,355 | −56,850 |

The model had fewer losing days and somewhat larger downside on the days it lost. Its positive mean delta on these dates depended on its most profitable days. Lower solar forecast RMSE on this panel alone does not establish better trading returns.

## Frozen later-period test

Fit exactly the original 2025-08-01 through 2026-02-07 model using the original first scored opening as its release cutoff. Retain its normalizers, ridge penalty and HB14 price anchor. Rerun the original test once to verify the same score and record forecast and error standard deviations directly from the harness. Use the same fitted model on the independent delivery window 2026-04-25 through 2026-06-24. These dates were used in earlier descriptive solar forensics, but their PnL was excluded from the development of this model.

Recover each date's read-only forecast and outage vintages from the organizer. For the economic replay use only the worker’s captured, current opening briefs and released outcomes. Match the latest pre-gate forecast to the opening values in each hour for all providers and technologies within 0.1 MW. Reject insufficient overlap instead of substituting retrospective gate histories. Evaluate paired daily PnL at recorded prices and distinguish variability from downside risk. No position changes or live deployment are part of this test.

## Forecast variability and errors

All 61 later dates had verified openings, matching latest pre-gate provider runs and matched realised solar. Both windows use the same frozen model fingerprint `39f7f7cf11d8` and 163 training dates. The scorer rerun reproduced the original baseline PnL and all three original physical RMSE values.

| Metric, MWh per delivery day | Original native | Original ridge | Later native | Later ridge |
|---|---:|---:|---:|---:|
| Standard deviation of forecasts | 19,982 | 22,080 | 25,688 | 30,808 |
| Standard deviation of forecast errors | 20,529 | 20,004 | 32,176 | 31,653 |
| Forecast RMSE | 20,507 | 20,026 | 31,930 | 31,409 |
| 90th percentile absolute error | 31,750 | 31,602 | 55,465 | 49,858 |

The ridge’s output varies more from day to day and its errors vary less. On the later dates, the sample forecast variance was 44% higher, error variance was 3% lower, RMSE improved 1.63% and the 90th-percentile absolute miss fell 10.1%. A constant relative bias gave 31,968 MWh later RMSE. Forecast variability is an output property. Error variability measures closeness to realised generation.

Physical and variance metrics are in `20261129T024611Z_dev_bot_active_79a305` and `20261129T024616Z_dev_bot_active_9a6dc5`. The later perfect-energy oracle `20261129T024616Z_dev_solar_daily_energy_oracle_5c532a` gained **€22,930/day** at recorded prices, clearing the economic headroom screen.

## Later trading result

**Keep the ridge out of live order decisions.** The 61 dates are distinct from the 74 prior scored dates, and all used the actual 60 MW cap. At recorded prices the ridge made €7,369.97/day versus €8,570.61/day for HB14. The paired dev delta was **−€1,200.65/day**, with t = −0.53 and a FAIL / NOISE verdict. The flag-off run reproduced every daily score and hourly fill and PnL record, and causal runs passed the causality probe.

| Downside and variability, EUR/day unless specified | Later native | Later ridge |
|---|---:|---:|
| Daily PnL standard deviation | 35,439 | 37,973 |
| Days with negative PnL | 25 | 25 |
| Downside RMS | 17,339 | 20,500 |
| Mean PnL in worst 10% | −43,964 | −51,061 |

The later sample PnL variance ratio was **1.148**, with a descriptive paired seven-day moving-block 95% interval of **0.938–1.496**. There is insufficient evidence to conclude that overall PnL variance increased, despite higher measured downside. The paired 95% interval for mean delta was **−€5,221 to +€3,012/day**.

The first and second halves gave **+€3,152/day** and **−€5,699/day**. April 25–30 and May were positive, while June through the 24th lost €123,351 relative to native. Excluding the five best days gave **−€4,190/day**. The later data support the ridge as a parallel solar forecast and fail to validate its fixed translation into orders. There is no 180 MW or re-cleared evidence.

- Native `20261129T024616Z_dev_bot_active_9a6dc5`
- Flag-off `20261129T024747Z_dev_solar_daily_energy_ridge_abe69f`
- Flag-on `20261129T024758Z_dev_solar_daily_energy_ridge_3c7e14`
- Matched later data fingerprint `572bb5ebc29403c0`

```text
GATE[dev]: FAIL vs 20261129T024616Z_dev_bot_active_9a6dc5 | raw_Δ=-1200.6464 | trimmed_Δ=-845.1419 | boot_p5=-4964.8859 | DM(lag=3) p=0.6001 | risk_adj_Δ=-2457.4534 | tail_Δ=+6350.1076 | cvar_ok=False(info)
VERDICT: t=-0.53 vs req=1.67 (deflate n=1) | shrink_Δ=-1200.6464 (tried #1) | MDE=5671.7129  <- NOISE: t below required, do not chase
```

[Previous experiment](delivery_energy_replay.md) · [Replay implementation](../../../sf_harness/strategies/solar_energy_ridge.py)
