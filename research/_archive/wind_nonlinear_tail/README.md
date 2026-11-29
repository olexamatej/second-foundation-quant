# Can the gate outlook identify shared upside misses?

Registered before scoring. The prior provider-envelope bound applies to convex averages. A signed correction to the full-extras native wind forecast at 8b774cb can extrapolate above the highest provider. The question is whether gate inputs predict when it should, and whether correcting then improves expected wind MW. Prior nearest-neighbour work vetoed downside SELLs, and the earlier-maximum study used one scalar revision. This study fits a single nonlinear model.

Reuse the two previously pinned physical dev datasets. Train once on the April 1–June 28, 2025 candidates from wind_early_max, requiring the training day to have ended by the first test gate and the release to be recorded before the first opening capture across both panels. Freeze for July 1–August 28, 2025 (59 days) and December 1, 2025–February 9, 2026 (71 days). These are disjoint dates with the same training fit, retrospectively inspected for other wind hypotheses, and backfilled provider vintages. They are not fresh live confirmation. Do not tune on either panel.

Use 64 day-bootstrap decision trees, seed 20261202. Each draws complete training days with replacement; limit tree depth to three and require 96 training rows per leaf. Gini splits predict actual above the maximum of the four latest hourly forecasts. Predictors are the DA wind level, distance up/down from DA to the latest provider extrema, signed blended revision, provider revision agreement and signed hourly DA ramp. In each leaf shrink empirical exceedance rate and mean signed native MW residual with 48 pseudo-hours at the train-wide means. Average across trees. Add the predicted signed residual to native wind. Outputs may exceed the provider band. Correcting from all labelled training hours includes the cost of false alarms. No live labels, prices or order information enter prediction. Freeze all spread and execution parameters.

Compare independent native, flag off (must be identical), constant training residual bias, and the one nonlinear flag. Primary is paired daily mean hourly squared error on all hours. Require improved error versus both controls in both date blocks, and a clean dev gate against native. Also require a pooled positive 95% lower bound versus constant bias using 4-day block resampling within each panel (10,000 samples, seed 20261202), positive improvement after excluding the five best days, and improvement on realised above-band hours for the proposed upside mechanism. Independently verify probability skill with Brier loss versus constant training prevalence and within-panel AUC; the event mechanism requires better Brier loss and AUC above 0.5 in both panels. Report level/shape, exposed above/below/inside counts, predicted uplift and high-risk-bin frequency. Technical mismatch invalidates scoring. FAIL/NOISE or adverse overall physical error is KILL for this version. If only one endpoint succeeds, distinguish event timing from MW correction and withhold any trading conclusion. No orders, select, holdout or local eval.

## Subsequent probability attribution

After the primary fit and before computing a native-margin probability score, register a diagnostic-only comparator. With the native point forecast fixed, take the empirical distribution of its signed errors on the same released training days. For each test hour, estimate the probability of exceeding the upper provider as the training fraction of residuals exceeding (upper provider − native absolute forecast). This is the native margin and training residual distribution, with no feature tuning. Compare Brier loss, AUC, highest-quintile incidence and paired uncertainty with the frozen forest on exactly the same saved events. Require native artifact parity. This exploratory comparator cannot rescue the primary physical decision.

## Decision from the remote dev runs

KILL the nonlinear MW correction. Across 3,120 hours on 130 days, native / constant-bias / tree-corrected RMSE were 2,195.47 / 2,193.50 / 2,203.09 MW. July–August values were 1,923.41 / 1,922.73 / 1,923.54 MW. December–February values were 2,398.17 / 2,395.33 / 2,410.86 MW. The native gate failed, t = −0.85 versus 1.66, NOISE. The paired 95% interval for MSE improvement against native was [−105,096, +39,118] MW² and against constant bias [−113,916, +27,914] MW². Daily bias RMS rose from 1,776.94 to 1,779.65 MW and demeaned hourly shape RMS from 1,289.41 to 1,298.64 MW. Shape includes timing and amplitude. This test did not identify a change in ramp timing separately.

Actual wind exceeded all four providers in 1,171 hours (107 days), fell below all four in 853 (89 days), and lay inside the band in 1,096 (119 days). Hour slices are exclusive while days overlap. Above-band MSE improved by 129,234 MW², but below-band and inside-band MSE worsened by 130,192 and 132,276 MW² respectively. Of 1,695 hours with an upward adjustment, 1,033 ended inside or below the band. The native forecast itself exceeded the top provider in 492 hours, rising to 600 with the correction.

| Dev panel | Above all providers | Actual exceedance in top fifth by trees | Top fifth by native margin | AUC trees / margin | Brier score trees / margin / prevalence |
|---|---:|---:|---:|---:|---:|
| Jul–Aug, 59 days | 32.1% | 45.1% (284 h) | 40.7% | 0.609 / 0.565 | 0.211 / 0.222 / 0.218 |
| Dec–Feb, 71 days | 42.1% | 47.2% (341 h) | 57.9% | 0.561 / 0.599 | 0.244 / 0.251 / 0.251 |

The top fifth uses each panel's distribution of predicted risk; these are ranking diagnostics, not thresholds selected before the gate. HOLD the probability interpretation. The tree probabilities beat the training prevalence in both panels on Brier point estimates. Their pooled Brier gain was 0.00695 (95% interval −0.00193 to +0.01927) against prevalence and 0.00838 (−0.00329 to +0.02307) against the simple margin. Ranking reversed across seasons relative to the margin. Both rankers used the same hours, and these periods overlap the earlier maximum and winter envelope studies. There is no verified trading result here. The above-band event measures a shared provider underestimate, which can occur at any absolute generation level.

### Run records

All five causality-checked Eval Hub dev runs used fingerprint d717799aa9b0a8ff. Native, flag-off and margin had identical hourly MW forecasts. The Hub transfer exposes named summaries and artifacts. The scratch ledger command returned no rows because the Hub pull does not transfer the ledger. The leaderboard, paired diagnose and per-period artifact checks used the pulled runs.

| Arm | Run |
|---|---|
| Native full-feed wind head | 20261129T013051Z_dev_full_feed_native_wind_4ec568 |
| Flag off | 20261129T013140Z_dev_nonlinear_wind_tail_dd5e3d |
| Constant fitted training bias (+22.4 MW) | 20261129T013139Z_dev_training_wind_bias_881fdf |
| Nonlinear correction | 20261129T013131Z_dev_nonlinear_wind_tail_762e5a |
| Native margin, unchanged physical predictions | 20261129T013304Z_dev_full_feed_native_wind_00b997 |

### Next question

Does the native forecast systematically underestimate **MW** when the opening outlook itself implies high wind? Use one gate input, the DA blend divided by installed wind capacity, with one positive-part linear term above the training 80th percentile. Fit its signed MW coefficient on released training residuals, with an identical unconditional bias intercept in the control. Retain raw native as a secondary reference. Freeze dates, population, spread model (including direct wind features), caps, limit logic and impact. On new gate-captured dev dates, score all-hour paired MW MSE first, then high predicted capacity factor and its complement, both ramp signs, daily bias and demeaned shape. Report days and hours and the overlap of these slices with realised above-provider events. Stop if the paired MW gate fails or all-hour and high-regime error fail to improve over the bias control. Only a physical pass justifies scoring the unchanged €/MWh mapping and running a separate matched auction re-clear for economics. Confirm forecast receipt at the gate on that panel before claiming live applicability.
