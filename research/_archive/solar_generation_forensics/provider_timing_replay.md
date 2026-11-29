# Provider 4’s incremental solar timing

## Registered test

The opening provider curves share a daylight envelope. Provider 4 carries more variation within the day. The native v2 model already sees hourly provider deviations, so the comparison starts with the native solar head. The feature asks whether shifting its predicted energy toward provider 4's relative timing improves the forecast.

Use the 74 production-feed dev days from 2026-02-10 through 2026-04-24 with the previously tested market, caps, state warm-up, native spread path, and observed-price fill model. The source selector is pinned to `35becad`. Reusing these dates makes the mechanism comparison consistent and provides no independent deployment validation.

1. Reconstruct the native structural solar head from the opening outlook and the captured feed window. Project its power to nonnegative output on the union of the opening providers' daylight support.
2. Scale provider 4's profile to the native projected daily MWh. Its difference from the projected native curve has zero daily sum. Fit a single convex coefficient by least squares of hourly shape errors on matching complete live delivery days from 2025-08-01 through 2026-02-07. Training releases must have been observed by the first scored opening.
3. Apply the weighted zero-sum change only at the book using the fitted native solar-to-final-spread coefficient. Keep the native day-ahead price anchor, price bounds, order placement logic, and model state. The spread adjustment sums to zero per day.
4. Screen a perfect timing oracle first. Use the realised normalized shape with the same native projected daily MWh, without fitting an extra parameter. Require at least 5% of the native-to-perfect-actions headroom. The causal version additionally needs a positive gain on physical shape RMSE, exact flag-off parity, and a paired PASS. Leave it off on FAIL or NOISE.

[Implementation](../../../sf_harness/strategies/solar_provider_shape.py) · [Previous morning experiment](morning_replay.md)

## Physical and oracle screens

The fit used 163 correctly matched and gate-released training days, yielding a provider 4 weight of 0.3844. All 74 replay days had matched realised solar. Hourly timing RMSE at the same daily MWh declined from **983.72 to 968.08 MW**, a **1.6%** reduction. This metric uses daily-energy-normalized realised profiles as scoring targets.

The native run `20261129T022506Z_dev_bot_active_313e06` reproduced the previous 74-day replay's €5,478.06/day. The perfect timing oracle `20261129T022508Z_dev_solar_provider4_shape_oracle_337c57` made €13,456.14/day at recorded prices. Its **+€7,978.08/day** was **13.2%** of native-to-perfect-actions headroom and passed the registered ceiling screen. Matching data fingerprint `53d88d64d2a7768b`.

Two initial screen attempts stopped before scoring. The final adapter matches indexed round IDs through opening receipts and delegates gate feature construction to the actual bot, which handles overlapping cached outage inputs.

## Trading decision

**KILL this fixed timing correction for trading.** All causal runs passed the causality probe. Flag-off run `20261129T022638Z_dev_solar_provider4_shape_c9554f` reproduced every daily score and all hourly settlement fills and PnL records. Flag-on run `20261129T022637Z_dev_solar_provider4_shape_1f351a` raised recorded-price PnL by **€599.14/day**, but printed FAIL / NOISE and was fragile to its most favorable days.

- Filled positions changed in 156 hours and daily PnL in 53 of 74 days. The gain occurred during daylight.
- Calendar-month totals were positive in February, March, and April by €3,595, €21,567, and €19,175 respectively. Removing the five best days reduced the gain to **−€77.75/day**. Those days explain 112% of the net gain.
- Retrospectively, hours with realised wind more than 1 GW below every opening provider contributed €37,194 of the €44,337 gain. The remaining hours contributed €7,142. The wind shortfall label uses an outcome and supplies no gate-time entry rule.
- The perfect timing oracle retained **+€5,503/day** after removing its five best days. The real forecast gained a small amount of physical accuracy but earned too little of that timing headroom to support trading. The same 74 dates were used to compare the prior morning hypothesis. No 180 MW, re-cleared, or independent validation is represented.

Both solar overlays failed their dev screens. Further iteration should move to a different forecast family for delivery-day solar residuals, rather than adjusting either overlay's coefficient.

```text
GATE[dev]: FAIL vs 20261129T022506Z_dev_bot_active_313e06 | raw_Δ=+599.1419 | trimmed_Δ=+359.4270 | boot_p5=-147.1756 | DM(lag=3) p=0.168 | risk_adj_Δ=+738.3374 | tail_Δ=+3218.5902 | cvar_ok=True(info)
VERDICT: t=1.39 vs req=1.67 (deflate n=1) | shrink_Δ=+599.1419 (tried #1) | MDE=1070.9066  <- NOISE: t below required, do not chase
```
