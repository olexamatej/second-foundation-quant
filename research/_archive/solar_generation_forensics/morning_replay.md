# Previous morning’s solar miss

## Registered comparison

The gate-time diagnostics motivated one correction to the current full-feed policy. Freeze delivery dates **2026-02-10 through 2026-04-24 UTC**. Use the same captured briefing, historical price state, forecast and outage feeds, native order constraints, order ladder and warm-up in every arm.

The feature is actual solar energy divided by the existing weighted solar forecast energy minus one, summed over the 08:00, 09:00 and 10:00 UTC products of the prior delivery day. All three must have been released in the latest available partial snapshot of the same game and revision, with product end before the D gate and a matching prior opening brief. The market index’s existing same-poll convention allows a release observation up to one second after the briefing was captured. A later complete release cannot supply the input. The candidate takes one fifth of the relative miss and multiplies it by each delivery hour’s opening solar forecast. The fixed solar spread coefficient is applied immediately before order construction. Missing inputs give the native book.

The perfect-information comparison uses the exact realised daily solar miss in place of the estimated miss, on the same receipt-eligible dates. Its outcome measures the available headroom for this correction at recorded market prices. The forecast stores are updated by the unchanged native predictor in every arm.

Start with the production selector and the solar oracle. Require nonzero receipt coverage and an oracle gain of at least 5% of the baseline-to-perfect-actions headroom before testing the causal variant. Require flag-off parity, the causality probe and a paired dev gate for the treatment. A positive screen would still require fresh live curve re-clearing at actual 60 and 180 MW, the archive sign check, all three impact calibrations, removal of the five best days, and counts of positive and negative months. An observed-price replay alone cannot qualify the correction for deployment.

[Strategy and receipt adapter](../../sf_harness/strategies/solar_morning.py) · [Data forensics](README.md#candidate-gate-time-inputs)

## Result

**KILL the fixed morning-persistence correction.** MetaCentrum found the three released morning products on 68 of the 74 replay days, all at the 60 MW cap. All causal runs passed the causality probe. The flag-off run reproduced every daily PnL and each hourly fill and PnL record. The six unexposed days were identical with the flag on.

| Run | ID | Mean EUR/day | Delta vs native |
|---|---|---:|---:|
| Full-feed native | 20261129T021249Z_dev_bot_active_1a1152 | 5,478.06 | |
| Flag off | 20261129T021358Z_dev_solar_morning_9ac27f | 5,478.06 | 0.00 |
| Previous morning correction | 20261129T021400Z_dev_solar_morning_e03739 | 5,195.35 | −282.71 |
| Perfect daily solar miss | 20261129T021251Z_dev_solar_morning_oracle_52958d | 15,166.32 | +9,688.26 |

The treatment gained **€25,438 in February**, then lost **€3,943 in March** and **€42,416 in April**. The mean delta fell from **+€1,116/day** in the first half to **−€1,681/day** in the second. Excluding the five best days gave **−€2,109/day**. The losses were in daylight exposure. The harness attributes **−€42,250** to hours with realised wind more than 1 GW below every opening wind provider, with **+€21,330** on other hours. That is a retrospective attribution, and the regime cannot be used as a gate-time filter on this evidence.

Perfect daily solar information captured **16.1%** of the native-to-perfect-actions headroom at recorded prices. Its gain stayed positive in both halves and after dropping its top five days (**+€4,388/day**). This supports further work on predicting the *delivery day’s* solar miss. The tested fixed previous-morning mapping falls short. There is no 180 MW or curve re-clearing evidence in this comparison.

The first gating attempt exposed an inherited fingerprint of the entire mutable SQLite file. The final runs instead fingerprinted the exact gate contexts, warm-up prices, receipt inputs, released labels and scored rounds. The four final runs share fingerprint `9ce2dfb90968fc89`. The corrected native and oracle reproduced the initial mean scores exactly. The selector was pinned to checkout `911ab7e`. Upstream added a 60 MW order cap, which equals the existing game cap on all scored days.

```text
GATE[dev]: FAIL vs 20261129T021249Z_dev_bot_active_1a1152 | raw_Δ=-282.7102 | trimmed_Δ=-325.0409 | boot_p5=-2038.6832 | DM(lag=3) p=0.7904 | risk_adj_Δ=-757.5330 | tail_Δ=+793.1219 | cvar_ok=False(info)
VERDICT: t=-0.27 vs req=1.67 (deflate n=1) | shrink_Δ=-282.7102 (tried #1) | MDE=2637.8523  <- NOISE: t below required, do not chase
```
