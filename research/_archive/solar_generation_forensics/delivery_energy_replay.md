# Forecasting the delivery day’s solar energy error

## Registered test

This experiment replaces the two fixed solar overlays with a fitted daily-energy model. It predicts the error in the native solar head’s delivery-day total using the forecast runs available at auction close. The native hourly shape is retained.

- The model uses native daily energy relative to installed capacity, the four opening provider totals relative to native, and each provider’s change from the 9-hour run to opening, also relative to native. It fits a relative daily error with ridge regression weighted by squared native energy, so the loss is in absolute MWh.
- Fit only on complete matched live releases between 2025-08-01 and 2026-02-07 observed before the first scored opening. Choose among ridge penalties 0.05, 0.20 and 0.80 using four expanding chronological folds within training. The comparator uses the same train-only weighted relative-error intercept without provider information.
- Score the same full-feed 74-day dev window, 2026-02-10 through 2026-04-24 at recorded prices, with the reference selector from `afb739c`. Apply the fitted daily miss in proportion to each hour’s projected nonnegative native solar forecast, through the native solar-to-spread coefficient at order construction. The hourly profile, native day-ahead price anchor, auction constraints and state update paths are shared across all arms.
- Start with the perfect daily-energy ceiling and require at least 5% of native-to-perfect-actions headroom. The causal variant needs lower daily MWh RMSE than the native forecast and constant-bias comparator, flag-off parity, and a paired dev PASS. A trading claim also requires independent validation and the live curve and capacity checks. The 74-day development window has already been inspected in earlier solar comparisons.

[Implementation](../../../sf_harness/strategies/solar_energy_ridge.py) · [Prior timing test](provider_timing_replay.md)

## Physical and oracle screens

There were 163 matched earlier training days and all 74 scored days had solar labels. Chronological training folds selected 0.80. Daily MWh RMSE was **20,507** for native, **20,467** for the constant relative bias and **20,026** for the ridge, a **2.35%** reduction from native.

The pinned selector includes the newer HB14 per-UTC-hour day-ahead price bias. This accounts for the change in reference fills and PnL from the previous provider-timing experiment. All daily-energy comparisons use the same HB14 reference.

The native run `20261129T023105Z_dev_bot_active_89dd30` made €7,898.88/day. Perfect daily energy `20261129T023109Z_dev_solar_daily_energy_oracle_6796ed` made €17,356.52/day in the same recorded-price replay. The **€9,457.64/day** oracle gain captured **16.4%** of the action headroom. Both runs share data fingerprint `810285c218975423`.

## Trading decision

**KILL this specification as a trading input.** Flag-off `20261129T023252Z_dev_solar_daily_energy_ridge_18c3cc` is identical to native in every daily score, hourly fill and hourly PnL record. The causal ridge `20261129T023255Z_dev_solar_daily_energy_ridge_b31671` passed the causality probe and added **€1,507.96/day** at recorded prices. Both binding gate checks failed.

- All of the €111,589 total delta came from daylight. Realised wind-shortfall hours contributed €20,991 and the other hours €90,598. The wind label is retrospective.
- Filled positions changed in 199 products and PnL in 53 of the 74 days. Monthly totals were +€85,652 in February, +€39,454 in March and −€13,517 in April. Mean PnL delta fell from +€2,657/day in the first half to +€359/day in the second.
- The five best days account for 131% of the net gain. Removing them reduced the result to **−€502/day**. Perfect daily energy retained **+€4,013/day** after dropping its five best days. The 2.35% physical RMSE reduction is distinct from evidence of a deployable PnL gain.
- The comparison reused inspected dates and the actual 60 MW game cap. It contains no independent validation, 180 MW evidence or auction re-clearing.

```text
GATE[dev]: FAIL vs 20261129T023105Z_dev_bot_active_89dd30 | raw_Δ=+1507.9618 | trimmed_Δ=+454.4338 | boot_p5=-27.7619 | DM(lag=3) p=0.1381 | risk_adj_Δ=+1379.6462 | tail_Δ=-2266.0808 | cvar_ok=False(info)
VERDICT: t=1.50 vs req=1.67 (deflate n=1) | shrink_Δ=+1507.9618 (tried #1) | MDE=2503.2447  <- NOISE: t below required, do not chase
```
