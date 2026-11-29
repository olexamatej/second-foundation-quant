# Does a high opening wind outlook predict a signed MW miss?

## Registered comparison

Use the opening brief's DA wind blend divided by its installed wind MW. Train on the same April 1–June 28, 2025 dev dates as the previous wind study. Score February 10–April 24, 2026 UTC, the next available dates after its winter block. These dates are new to this wind line, but overlap other teams' research. Filter by matched captured opening, settled nonvoid release, finite complete feed and capacity, and train releases known at the first test opening. Verify the latest providers against the brief. The capacity input comes from the opening. Earlier vintages for the baseline are reconstructed by issue time, so record that receipt cannot be established from the backfill.

Freeze the native full-extras wind imbalance at 8b774cb, the direct and structural spread fits and every order parameter. Compare native, an unconditional training residual mean (primary control), the identical flag-off control, and one nonlinear correction. Compute the training 80th percentile of forecast capacity factor. Let x = max(0, capacity factor − threshold). Use exactly the control's intercept and fit one signed coefficient to (actual wind − native absolute forecast − intercept) on x by least squares. No threshold or coefficient selection on the test panel. A negative slope contradicts the proposed upward-bias mechanism even if prediction improves. No winsorization.

Primary score is the mean hourly squared error per UTC delivery day. Support for a high-wind upward correction requires a positive slope, clean dev gate vs the bias control, lower all-hour and exposed-hour MSE vs both controls, a positive paired 95% lower bound vs the bias control under four-day block resampling, and positive gain after dropping the five best days. Require at least 20 exposed days and 100 exposed hours. KILL this correction if the gate fails, HOLD an undercovered panel. As a mechanism check estimate the exposed mean signed native residual and separate above-provider, inside and below events plus rising/falling ramps, monthly signs and level/shape error. Measure the perfect positive correction ceiling on exposed hours. Report unaffected-hour parity and actual generation as a fraction of installed capacity. A pass opens a separate frozen spread mapping diagnostic, then a curve re-clear; the physical test itself scores no orders.

Pre-score coverage was 89 training and 74 test opening days, with all expected test dates available. Gate-feature fixture SHA-256 f850c48eec6b93e4b7df7516f07ca08c85202fedb52390738bd00666528503b3. Use research.wind_high_capacity.prepare with the pinned early-maximum training fixture, then submit native and bias followed by off and on with the bias run as baseline.

## Subsequent conditioning diagnostic

After the fresh physical decision, freeze a descriptive native-only scorecard on the 59 summer, 71 winter and 74 subsequent days. Use the same training 80th percentile and installed capacity. Cross-tab high opening forecast against high realised wind using that identical physical threshold. For each panel report the native signed MW error and the DA blend's signed error and RMSE on the two marginal groups, their overlap, and the two discordant cells. Estimate the mean signed error among gate-high hours with day-block intervals, drawing whole days and recomputing the ratio of error sum to hours. Also report how much of the native vs DA physical MSE difference was earned in each group. Verify identical hourly native predictions against the two saved native controls. This diagnoses selection and shared bias; it cannot overturn the failed primary gate.

## Attribution of the existing native wind head

The conditioning scorecard suggested that native already reduces provider underprediction. Compare the same pinned native predictions with (a) the opening DA blend alone, zero imbalance, and (b) that blend plus a constant mean actual-minus-blend MW fitted once on the same 89 released training days. The primary paired physical gate is native versus (b); (a) separates the raw improvement from the increment above unconditional bias. Use exactly the same 204 dev days. Require a clean gate and positive gain in each panel and after dropping five best days before attributing physical value beyond a constant bias. This follow-up reuses the diagnostic windows and is an attribution of the incumbent, without a new policy claim.

## Physical decision

**KILL the extra high-wind uplift.** The training hinge started at 30.485% of installed capacity and added 99.03 MW per further ten percentage points, on top of a +22.40 MW constant. February 10–April 24 covered 1,776 hours on 74 days. It changed 633 hours on 56 days and left the other 1,143 hours at the bias control. RMSE was 2,298.68 MW native, 2,298.76 MW with constant bias, and 2,304.18 MW with the added hinge. Mean daily MSE gain against bias was −24,929 MW², four-day block 95% interval [−82,277,+35,481]. Removing the five best days gave −58,035 MW². Both halves lost. Two months lost and one won. Relative to bias, daily-level RMS rose 1,770.68→1,771.04 MW, and demeaned hourly-shape RMS rose 1,465.95→1,473.99 MW. No claim on ramp timing from the shape metric alone.

In gate-high hours the native residual (actual minus forecast) averaged −228 MW, including −233 on 306 rising-ramp hours and −223 on 327 falling-ramp hours. Above all providers it averaged +1,830 MW (269 hours), below all providers −3,582 MW (147), and inside the range −507 MW (217). The high forecast selects both error directions. Fixing only positive residuals with hindsight on those hours would save 697,137 MW² averaged over all hours; selecting them before delivery is the missing capability.

| Arm | Remote dev run |
|---|---|
| Native | 20261129T014402Z_dev_full_feed_native_wind_7ff4c4 |
| Constant bias | 20261129T014402Z_dev_constant_wind_bias_a52361 |
| Flag off vs bias, identical | 20261129T014453Z_dev_high_capacity_wind_13134d |
| High-wind hinge vs bias | 20261129T014454Z_dev_high_capacity_wind_b0ab73 |
| Native conditioning scorecard | 20261129T014635Z_dev_full_feed_native_wind_a3b98a |

Primary gate output:

```
GATE[dev]: FAIL vs 20261129T014402Z_dev_constant_wind_bias_a52361 | raw_Δ=-24929.3926 | trimmed_Δ=-10186.5119 | boot_p5=-71457.9231 | DM(lag=3) p=0.4026 | risk_adj_Δ=-59448.0510 | tail_Δ=-169175.4198 | cvar_ok=True(info)
VERDICT: t=-0.84 vs req=1.67 (deflate n=1) | shrink_Δ=-24929.3926 (tried #1) | MDE=73705.8904  <- NOISE: t below required, do not chase
```

## The selection effect across 204 dev days

Signed MW error is actual minus the native forecast. Use the same 30.485% capacity threshold for the opening DA outlook and for the realised outcome. Brackets give 95% day-block intervals. Columns overlap within each panel; all three date panels are disjoint. The first two were previously examined for other wind hypotheses.

| UTC panel | Gate-high hours | Native bias in gate-high hours, MW | Realised-high hours | Native bias in realised-high hours, MW | Both high | Realised high only | Opening high only |
|---|---:|---:|---:|---:|---:|---:|---:|
| Jul 1–Aug 28 2025 | 177 | +96 [−884,+1,142] | 315 | +2,308 [+1,538,+2,852] | 131 | 184 | 46 |
| Dec 1 2025–Feb 9 2026 | 886 | +264 [−324,+881] | 1,030 | +1,427 [+959,+1,835] | 752 | 278 | 134 |
| Feb 10–Apr 24 2026 | 633 | −228 [−923,+394] | 770 | +1,444 [+918,+1,914] | 498 | 272 | 135 |

The model systematically underpredicts in the hindsight selection. All three intervals for the gate-identified group include zero, and the point estimates change sign. In the latest panel, native underpredicted by 2,894 MW on the 272 upside surprises and overpredicted by 3,474 MW on the 135 false alarms. An automatic high-wind uplift would miss all 272 upside surprises and raise all 135 false alarms. These are retrospective groups for diagnosis. The two native controls and the pooled native scorecard matched on every timestamp, label and hourly prediction. The physical and pooled fingerprints were aad202127a7ffab3 and 45775ab2e6d41755. All evaluated arms passed the causality check. Hub pulls transfer named summaries and artifacts; the local scratch ledger was empty. Leaderboard and paired diagnose operated on the transferred runs.

## The native wind head earns its complexity

**KEEP the existing physical wind forecast as the research control.** On the same 204 dev days (4,896 hours), native improves hourly RMSE by 101.0 MW against the provider blend plus its training bias of +577.45 MW. Mean squared error drops 8.47%. Native improved in each panel and on 64.7% of days. Dropping its best five days retained +268,683 MW² of mean daily MSE improvement. The second half of the panel was weaker than the first. This comparison establishes the incremental value of the whole full-feed wind head over the fitted bias. Individual features and PnL are outside that claim.

| Window | DA blend RMSE, MW | DA plus bias | Pinned native |
|---|---:|---:|---:|
| Jul–Aug 2025 | 2,084.50 | 2,020.54 | 1,923.41 |
| Dec 2025–Feb 9 2026 | 2,639.69 | 2,529.90 | 2,398.17 |
| Feb 10–Apr 24 2026 | 2,436.10 | 2,372.27 | 2,298.68 |
| Pooled | 2,415.48 | 2,334.47 | 2,233.46 |

Raw DA run 20261129T014814Z_dev_raw_wind_DA_ae6623, bias control 20261129T014809Z_dev_unconditional_DA_bias_96d1b4, native vs bias 20261129T014908Z_dev_full_feed_native_wind_4e8dda. Raw DA vs native also passed in paired diagnose (t=3.16 vs 1.65). The paired native predicted exactly the same hourly values as the previously saved native controls.

```
GATE[dev]: PASS vs 20261129T014809Z_dev_unconditional_DA_bias_96d1b4 | raw_Δ=+461428.9218 | trimmed_Δ=+315262.3443 | boot_p5=+270207.5942 | DM(lag=4) p=0.001015 | risk_adj_Δ=+796476.2596 | tail_Δ=+3888784.2402 | cvar_ok=True(info)
VERDICT: t=3.33 vs req=1.65 (deflate n=1) | shrink_Δ=+461428.9218 (tried #1) | MDE=344041.3256
```

## Application to the pinned selector

At 8b774cb, bot/strategy.py lines 16–28 and 48–61 select the all-hours kguard/no-solar/thermal-nuclear V2RS policy with fuel and daily wind level disabled. FINDINGS.md lines 93–109 describe the older fuel/no-solar parent, the hourly downside SELL veto and a separate daily wind-level rollout. The native model already uses DA capacity factor and its square, provider deviations and optional revisions (bot/_v2_core.py lines 29–50). It estimates hourly actual minus DA in GW. Noon D−1 selects the model, with an alternate fit when extras are incomplete (bot/strategy_v2.py lines 39–89). The structural coefficient maps GW to €/MWh, then the final ridge combines it with direct wind-related features such as provider deviations, thermal headroom and capacity factor (bot/_v2_core.py lines 130–154, bot/_v1_core.py lines 29–63). The ladder can change side, intended MW and tranche limits as the spread moves (bot/strategy_v2rs.py lines 33–59). All runs here stop at physical MW. A € or fill claim would require its own matched experiment and a live-curve re-clear.

One possible next input is the signed difference between the last and first quarter-hour of the opening, DA-weighted wind path within each delivery hour. The feed builder averages all four quarter-hours (bot/features.py lines 57–64). Four spot-checked raw daily feed files had distinct values within hours; verify issue and arrival provenance and full coverage before use. Target gate-low hours that later cross the frozen high-wind threshold, and compare against the pinned native across **all** gate-low hours, retaining the correct low calls and matching the hourly forecast level and between-hour ramp. The earlier one-slope ramp experiment used differences between hourly means. First check if the quarter-hour feature adds information after those controls; there is no performance evidence for it yet.
