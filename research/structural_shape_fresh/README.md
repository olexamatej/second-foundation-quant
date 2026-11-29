# Structural spread and hour selection on fresh captured days

Registered before new strategy scores. The earlier direct-ridge study ended on 2025-10-27. Freeze 2025-10-28 to 2026-03-22 inclusive, market_full/dev, reference selector at 8b774cb, its complete gate-available warm-up and genuine captured hourly caps. The unit of inference is a UTC delivery day. Confirm branch availability using every previously seen, unvoided release for the same game and history revision under the native adapter, including earlier versions of the prior day. Audit missing briefs and the last day represented on the worker. Retrospectively fetched briefs or later-published morning settlements cannot establish availability at opening. Separate absence of the full path from absence of feed extras.

**Hypothesis.** The standardized structural term in the final ridge adds economically useful within-day spread timing after conditioning on the fitted daily mean and the entire direct path. On matched 60 MW full-path days retaining its shape should improve centered alignment, flip-hour correctness and native-minus-flat PnL by at least one paired daily MDE. Pre-specified slices are actual cap, positive/negative D−2 trailing reference, UTC 08–16/other hours, calendar month, extras, native/fallback and positive/negative realized mean spread (hindsight). The two regime signs need actual treatment exposure. A gate-calculated 60 MW effect may be informative without resolving the 180 MW question.

**Comparison.** Start with the native control, verify full-path versus fallback counts, feed availability and non-calendar overlaps on the actual scorer input. If any full-path 60 MW day is present, run a flag-off parity check and one treatment against this control. On full-path books only subtract the structural contribution minus its 24-hour mean immediately before the native ladder, after the native forecast/state updates. Freeze every trained head, weights and standardization, direct terms including calendar, lag/drift and nuclear adjustment, DA store and limits logic, order slots, caps, feeds, warm-up and causality probe. The realized and forecast means are computed separately. Untreated fallback orders must remain identical. If there are zero eligible days, record HOLD for lack of exposure and stop before the flag-on job. Do not substitute a fallback-only or synthetic 180 MW result.

**Evidence and decision.** Check identical fingerprints, rounds and forecast means, raw centered association, right/wrong side changes, intended MW and fills. Report precise-null bounds when estimable, 7-day block intervals, positive/negative months and removal of the five most favorable days. Require consistent signs across spread regimes and a dev gate supporting removal to recommend it even for further testing. Hold on thin or missing regimes or concentration. For a trading claim require fresh matched 60/180 MW released curves, strip our original accepted orders and verify add-back clearing and fills, re-clear the entire alternative ladder, and separate clearing-price movement from settlement self-impact at combined K 0.0087, 0.02 and 0.028. Require paired daily t ≥ 2.5, nonnegative archive sign check, all three Ks and drop-best-five survival. Observed-price replay is only the first screen.


For the conditional re-clear, require round-matched official curves and complete own-order settlement. Reject a day if reinserting our recorded book fails to reproduce any observed DA price to €0.011/MWh or any tranche fill to 0.0016 MW. Re-clear the full ladder on the stripped curve. Also report the curve-only result. For the nominal combined-K stress use the repo's 0.0087 DA reference slope and settlement residual slopes 0, 0.0113 and 0.0193, applied to alternative signed fills minus actual signed fills. The model uses the measured nonlinear DA move in place of the reference DA slope. Label those three calibrations nominal combined K rather than claiming each hour's exact clearing slope equals the reference.


### Curve input correction before verification replay

The first flat run completed the registered observed-price comparison and rejected 13 curve hours on a strict-increase input check. These are adjacent identical published prices. Keep the original matched dates, books, period scores, fill/DA tolerances and decision rule. At an equal price use the last cumulative supply step (asks at or below the limit) and the first cumulative demand step (bids at or above it). Count whether either counterfactual clears at a collapsed price. Verify unchanged observed-price actions and scores against the original flat run before reporting any re-cleared EUR.

## Decision and verified runs

**HOLD the cross-regime claim and leave the reference in place.** The within-day structural contribution improved hourly direction and PnL on both exposed 60 MW days. Removing it failed the dev gate. The two dates share the same regime and account for the entire difference.

| Run | ID | Verified outcome |
|---|---|---|
| Pinned native control | 20261129T010342Z_dev_structural_native_control_71bd0d | Native orders matched the independent selector call |
| Flag-off parity | 20261129T011252Z_dev_structural_shape_fresh_02a33b | IDENTICAL to control |
| Flatten structural shape on the full 60 MW path | 20261129T012308Z_dev_structural_shape_fresh_5562e3 | FAIL / NOISE vs control |
| Tied-price curve verification | 20261129T013053Z_dev_structural_shape_fresh_8d2889 | IDENTICAL observed orders, fills and daily scores to the flat run |

All four MetaCentrum dev runs passed the causality probe on fingerprint 93b42519d19eaaff. They cover the same 118 captured dates and 2,832 products. The worker ledger, dev leaderboard and paired diagnose outputs agree. On the dated public release index 146 settled days were visible. November 3–30 lacked captured opening briefs. Official GETs for those round IDs returned 60 MW caps, but cannot establish first-seen history. The remaining 118 date IDs match the scored set. The latest-release-only dashboard view missed both eligible mornings. The native adapter checks earlier release versions as well.

Only December 22 and March 10 contained the requisite 12 published morning hours and reached the full forecast. Both had negative gate-known trailing references and positive realized daily mean spreads. Captured forecast/notice extras, full-path negative realized days, full-path positive trailing days and observed 180 MW days all had zero coverage. The 116 V2 fallback days matched order for order in every arm. The same 48 exposed hours make up every economic comparison below.

| Reference minus flattened, EUR | Recorded prices | Re-cleared, nominal K 0.0087 | Re-cleared, nominal K 0.0200 | Re-cleared, nominal K 0.0280 |
|---|---:|---:|---:|---:|
| 2025-12-22 | 30,384.10 | 30,351.58 | 30,604.20 | 30,783.06 |
| 2026-03-10 | 65,383.48 | 65,397.24 | 65,672.03 | 65,866.56 |
| Mean per exposed day | 47,883.79 | 47,874.41 | 48,138.12 | 48,324.81 |

The 0.0087 column is also the curve-only calculation with recorded settlement. All three use the measured clearing movement and fills with the settlement treatment registered above. Add-back passed for all 48 products and all 352 original tranches. Maximum price error was 0.000048 EUR/MWh, and maximum absolute error in filled MW was zero at reported precision. Thirteen hours had tied published price coordinates. Neither alternative book cleared at a collapsed tick. Re-clearing verifies the observed advantage on these two auctions.

The ablation preserved each forecast's day mean. Native and flat disagreed on 19 sides. Native was correct on 17, with 8 of 10 in December and 9 of 9 in March. Native hit 22/48 overall, flat 7/48, own day mean and trailing mean each 10/48, and hour-of-week 21/48. Within-day spread correlation was +0.407 for the reference, −0.515 flat and −0.048 for hour-of-week. Signed intended MW changed on 29 hours and signed filled MWh on 31. The 08–16 UTC slice had 6/8 correct native flips and the remaining hours had 11/11. These are hour slices within the same two dates.

Across all 118 dates, native minus flat at observed prices was +811.59 EUR/day. The seven-observed-day moving-block interval was [0, 2177.28] EUR/day and removing the five best dates leaves zero. Counts by calendar month were 2 positive, 0 negative and 4 flat. The gate below uses the opposite sign, flat minus native. A two-day exposed sample cannot supply an informative day-level interval or the required live t. A history sign check would not resolve the missing live regimes or capacity coverage.

Both gate-known benchmarks were available on 116 of 118 days. On those identical 2,784 hours the reference hit 48.74%, its own day mean 48.28%, trailing day 45.62%, hour-of-week 47.02%, and always short 51.08%. The reference sided with its day mean on 2,045/2,784 hours. Its 376 correct reversals out of 739 contrast with its strong flip selection on the two treated days. The centered reference/hour-of-week correlations were +0.068/−0.004. This joint-reference subset includes the two exposed days and 114 fallback days. It differs from the 116-day fallback slice.

Next evidence needed is prospectively captured gate histories in the opposite spread regime and at actual 180 MW. Reuse the frozen contrast and add-back checks. The current evidence does not justify a new parameter search.

```text
GATE[dev]: FAIL vs 20261129T010342Z_dev_structural_native_control_71bd0d | raw_Δ=-811.5896 | trimmed_Δ=+0.0000 | boot_p5=-1919.7842 | DM(lag=4) p=0.1715 | risk_adj_Δ=-1363.5666 | tail_Δ=+0.0000 | cvar_ok=False(info)
VERDICT: t=-1.38 vs req=1.66 (deflate n=1) | shrink_Δ=-811.5896 (tried #1) | MDE=1467.3119  <- NOISE: t below required, do not chase
```
