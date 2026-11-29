# Frozen solar ridge on actual 180 MW auctions

The organizer's briefs put the transition from 60 to 180 MW on **2026-11-23**. Its released outcomes extend through **2026-12-21**, ahead of the open December 22 round. The current selector at `4d42e79` has no separate 60 MW order ceiling. The prior extension stopped on November 3 and therefore had no actual 180 MW exposure.

Replay the 29 settled 180 MW dates with the current selector in all arms. Keep the frozen daily solar fit `39f7f7cf11d8` and the previous energy-to-spread map. Earlier captured gates warm the bot with the native forecast and outage feeds. The latest forecast run must match the captured opening providers. All curve and receipt data are scoring labels, kept outside the strategy.

Start with the original submitted tranches, including unfilled orders, and subtract them from the official cumulative curves. Verify that reinserting those tranches reproduces the recorded auction price and each tranche's fill. Use price tolerance €0.011/MWh and fill tolerance 0.0016 MW. Resolve duplicate price coordinates by keeping inclusive supply at the last step and inclusive demand at the first step. Drop dates whose complete curve, release, or receipt grid cannot be reconciled. Re-clear the full counterfactual books and check the joint ladder with the single-order clearing primitive.

The primary nominal combined K is 0.0200, with 0.0087 and 0.0280 companions. The measured nonlinear day-ahead movement replaces the reference day-ahead slope of 0.0087. Settlement residual slopes are 0, 0.0113 and 0.0193, applied to the difference between hypothetical and observed signed fills. Compare the same recorded dates in every arm. Any shipping decision still needs live paired t ≥2.5, positive performance at all three K values, survival after removing the five best days, and the archive sign check. The test itself uses no live order endpoints.

[Prior 60 MW extension](delivery_energy_full_extension.md) · [Curve replay source](../../../sf_harness/strategies/solar_180_curves.py)

## Coverage and physical forecast

All 29 dates, from November 23 through December 21, passed recorded-market matching and original-book add-back. The final scope is 696 hourly products. The frozen fit ID matched the prior 60 MW comparisons. The opening and settlement context came from captured worker data, with official forecast and outage vintages joined as of the gate.

On this window the physical forecast gain reversed. The native daily energy RMSE was **12,774 MWh**, the constant relative bias comparator **12,811 MWh**, and the frozen ridge **13,343 MWh**. The ridge's 90th-percentile absolute miss rose from **17,168 to 19,193 MWh**. These forecast comparisons use the actual 180 MW dates and are independent of the clearing simulator. A worker with an earlier SQLite snapshot could not see these rounds and was excluded rather than substituted.

## Trading result

**KILL the fixed order correction at 180 MW.** All 696 products passed add-back. The maximum day-ahead discrepancy was €0.00005/MWh and the maximum tranche fill discrepancy was 0.000352 MW. Flag-off matched the native daily scores and every hourly fill and PnL record at all three impact settings. All causal runs passed the leak probe. The baseline filled more than 60 MW in 33 products, compared with 51 with the ridge.

| Nominal combined impact K | Ridge minus native, EUR/day | After dropping five best days |
|---|---:|---:|
| 0.0087 | −285 | −1,442 |
| 0.0200 | −296 | −1,452 |
| 0.0280 | −303 | −1,459 |

Both November and December were negative at all three Ks. At primary K, the rough first/second half means were −€129 and −€474/day. The re-cleared PnL standard deviation rose from €27,257 to €29,643 and the worst-decile mean fell from −€56,156 to −€59,570. The primary gate failed with t = −0.73. The archive sign check is unnecessary for rejecting this specification.

Perfect daily solar energy added **€11,338/day** at primary K and retained **€5,453/day** after dropping the top five. The forecast gap still matters. The frozen ridge’s physical error and market results both reversed in this latest window.

| Arm | Run ID |
|---|---|
| Native | 20261129T031333Z_dev_bot_active_ed2cb4 |
| Flag off | 20261129T031545Z_dev_solar_daily_energy_ridge_f680b4 |
| Flag on | 20261129T031549Z_dev_solar_daily_energy_ridge_f5e9c0 |
| Perfect daily energy | 20261129T031551Z_dev_solar_daily_energy_oracle_dfc3db |

The verified paired data fingerprint is `d7c9fbbe53f5a25f`. The `recleared_K*` metrics and the primary period scores are re-cleared. Inherited `total_PnL`, `daily_pnl_sd_eur`, and aggregate hourly trade metrics refer to recorded-price diagnostic fills.

```text
GATE[dev]: FAIL vs 20261129T031333Z_dev_bot_active_ed2cb4 | raw_Δ=-295.7105 | trimmed_Δ=-320.2364 | boot_p5=-880.1759 | DM(lag=3) p=0.4716 | risk_adj_Δ=-1467.9203 | tail_Δ=-3414.1437 | cvar_ok=False(info)
VERDICT: t=-0.73 vs req=1.70 (deflate n=1) | shrink_Δ=-295.7105 (tried #1) | MDE=1011.7658  <- NOISE: t below required, do not chase
```
