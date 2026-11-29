# Earlier provider maximum and shared wind underprediction

Registered before fitting or scoring. Test one gate-known input x = max(0, max_i wind_i at 03:00 UTC − max_i wind_i at 11:00 UTC), MW. Average each provider's four quarters first, then take the maximum. Both issues precede D−1 noon. The target is realised wind minus the pinned full-feed native wind prediction (DA blend plus the native imbalance ridge). One no-intercept coefficient from training minimises squared residual error, beta = sum(x * residual) / sum(x²). Leave its sign unrestricted so an opposite relationship is visible. If x is zero, the correction is exactly zero. No threshold search, refit, wick/decay adjustment or weight selection. Freeze the 8b774cb full-feature native head, all existing revisions, the spread mapping, other heads and the order policy. Compare physical MW only. Feed backfills establish original issuance; opening receipt of both issues remains unverified.

Training candidates are Apr 1–Jun 28, 2025 UTC. Include complete matched releases only when the entire training day ended by the earliest test gate AND its release was recorded by the earliest test opening capture. Use a fixed coefficient for the entire Jul 1–Aug 28 test. Require at least 30 eligible training days, 24 days in each test month and at least 10 days with positive x. The source manifest contains 89 training candidates and 59 test days; its SHA-256 is b7fad9026aac808eba29813350bce42c597403015a084d28a45db472a51698aa. Dates were chosen by coverage and split before inspecting the candidate's errors. Testing has no delivery-date overlap with the later envelope/ramp/revision panels that motivated the idea, but other strategy research has seen parts of this history. This is retrospective dev research, not prospective confirmation.

Primary is paired daily mean hourly squared wind error on all hours. Verify native/off artifact identity, causal probe, exact zero adjustment when x=0, and meaningful activation. The native scorer also reports a hindsight ceiling for an arbitrary positive correction on exposed hours. The candidate remains gate-only. Report total, daily-level and within-day shape RMSE; exposed/unexposed and realised above/inside/below bands; exposed–above overlap; steep-ramp overlaps; and positive x magnitude. Separately audit the held-test association of x with the unmodified native residual after controlling for day means, signed blended revision, DA blend and latest provider range. The association is diagnostic and never fits the tested forecast.

Support the stated upside mechanism only with positive training coefficient, positive held-test conditional slope, clean dev PASS, positive gain in both test months and in exposed-above hours, positive gain excluding five best days and positive lower paired moving-day-block interval (four consecutive days, 10,000 samples, seed 20261201). KILL the correction on NOISE or adverse overall gain. If it predicts the opposite sign and passes, record the distinction and HOLD the stated mechanism. Coverage/causality/parity failure invalidates the comparison. No local eval, orders, select or holdout.

## Verified result

KILL the single frozen correction. All 89 candidate training days had settled before the first evaluation opening under both clocks. The feature was positive on 1,049 training hours. Its fitted slope was −0.1689 MW per MW, opposite to the hypothesized upward adjustment. The test was a retrospective calendar window unseen by this fitted coefficient. It precedes the cohort that suggested the hypothesis and overlaps some earlier research on other policies.

| Remote dev arm | Run ID |
|---|---|
| Native | 20261129T012020Z_dev_full_feed_native_wind_9796ca |
| Flag off | 20261129T012110Z_dev_wind_previous_maximum_580805 |
| Flag on | 20261129T012104Z_dev_wind_previous_maximum_b3ae02 |

All arms passed causality and had fingerprint 087a3e1473cd440d. The fixture SHA-256 was 72a51da086fa46368f5a4663b7aba2d2fe1275c0151bb14c8a47fdcd64d3a3a5. Flag-off reproduced all 1,416 timestamps, labels and predictions. Active on 739 hours across 55 of 59 dates (median positive gap 282 MW); all 677 inactive predictions remained identical. The unconstrained treatment moved predictions by 35.66 MW in mean absolute terms over all hours. The hindsight ceiling for arbitrary correctly timed positive corrections on exposed hours was 1,077,844 MW² in all-hour MSE gain; this upper bound knows the outcome.

    GATE[dev]: FAIL vs 20261129T012020Z_dev_full_feed_native_wind_9796ca | raw_Δ=-9830.6096 | trimmed_Δ=+771.3065 | boot_p5=-34706.9000 | DM(lag=3) p=0.549 | risk_adj_Δ=-32036.8840 | tail_Δ=-141547.9986 | cvar_ok=True(info)
    VERDICT: t=-0.60 vs req=1.67 (deflate n=1) | shrink_Δ=-9830.6096 (tried #1) | MDE=40611.4706  <- NOISE: t below required, do not chase

| RMS wind error (MW) | Native | Correction |
|---|---:|---:|
| All test hours | 1,923.41 | 1,925.96 |
| Daily mean | 1,570.90 | 1,572.01 |
| Within-day shape | 1,109.85 | 1,112.72 |
| July (31 days) | 2,137.66 | 2,145.17 |
| August 1–28 (28 days) | 1,654.15 | 1,649.64 |

Mean daily gain was −9,831 MW² (paired 95% block interval −41,350 to +20,734); 31/59 days improved and gain after dropping the five best was −26,050 MW². The older maximum exceeded the latest maximum in 222 of 454 realised above-all hours. Above-all events occurred in 30.0% of exposed hours versus 34.3% of unexposed hours. Among exposed hours the fitted downward correction increased MSE by 279,156 MW² on 222 above-all hours (35 days), reduced it by 162,915 on 264 below-all hours (41 days), and reduced it by 19,932 on 253 inside-band hours (41 days). The steep-ramp slice overlaps 188 exposed hours, including 61 exposed above-all hours.

On the test data the pre-specified conditional residual slope was +0.285 after removing day means and controlling for DA level, blended revision and latest provider range. Exploratory four-day block intervals from the saved native artifact and nominal fixture were [−0.330,+0.903] for the conditional slope and [−0.535,+0.723] for the directly comparable unadjusted test slope of +0.095. These are descriptive estimates; the candidate always used its original training slope. The gap failed as a standalone correction on this out-of-sample replay. Separate receipt of the early issue at the original opening remains unverified. Price mapping and execution were frozen. No orders, fills, spread error or re-clearing were evaluated.

Reproduction: run the cohort module with a temporary manifest path; use submit.py prepare with a fixture path and --cohort, followed by native/off/on with that fixture and --baseline for off/on. Run python -m research.wind_early_max.review with the pulled directory and the three IDs above, optionally passing --fixture for the exploratory slope intervals. The Hub job records, saved summaries and artifacts, leaderboard and diagnose corroborate the numbers. The local ledger command on the pulled folder is empty because pull exports summaries and artifacts only.
