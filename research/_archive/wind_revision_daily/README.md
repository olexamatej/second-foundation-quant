# Daily mean of the wind revision on later delivery days

Registered before scoring. The day-mean wind revision could introduce a bias without improving the daily forecast despite the revision's useful hourly shape. On the all-hours 8b774cb full-feature native wind head, subtract only the 24-hour mean fitted wind_rev contribution in MW. Gate sees the entire forecast day. All hourly deviations, direct spread features, the structural and final mappings and every other input stay fixed. No refit. The unit of inference is a UTC delivery day.

Use all eligible rounds from 2025-11-24 through 2026-02-09 inclusive, the end of the local forecast backfill. Before looking at errors, the public round API pinned 71 of 78 days (Dec 1–Feb 9), SHA-256 b18b48a6c9feea974d79be0881ac3dad140251a249c302b845dd5bfdf832d783. All date, round, active game, revision and release keys must match on the worker. Require 24 opening products, complete actual wind, both exact forecast issuances, late run agreement within 0.1 MW, and the corrected notice publication window. Later-retrieved forecast rows establish issuance only. Distinguish opening briefs recorded before settlement availability. No delivery-day overlap with the August–November attribution, but this is retrospective, with a shared archive fit and possible overlap with other strategy research.

Primary endpoint is squared daily mean wind error in MW². Require native/off artifact parity and invariant within-day error shape to 1e−6 MW. Report muted-minus-native daily level RMSE, paired native loss minus muted loss, 95% moving-day-block interval (4 consecutive days, 10,000 samples, seed 20261130), ex-five-best for the proposed change, month signs, positive/negative revision contribution days, and gate PASS. Support removal for further research only if gate passes cleanly, the interval is positive, removing its five best days still helps, and both full calendar months improve. If removal loses in both full months and fails the gate, KILL removal on this cohort. Otherwise HOLD. Do not change window, features or thresholds after scoring.

Secondary, diagnostic only: reconstruct the full-extras core V2 spread before lag, drift, thermal overlay and ladder, with the pinned direct features and gate-known spread history. Compare its daily mean to observed settlement minus DA in €/MWh, with/without the frozen native coefficient times the primary MW shift. Report coverage, the mechanical price shift and daily spread error separately. There is no simulated order or fill and no price-coefficient fitting. Causal price history is furnished by the pinned replay loader. Missing matched spreads cannot invalidate physical coverage or be used to pick days.

## Follow-up diagnostic registered after the daily-mean test

On the same pinned 71 days, quantify the mathematical limit on reweighting the four latest hourly wind forecasts with nonnegative weights summing to one. Keep the native prediction artifact unchanged and add scoring diagnostics only. The oracle may choose weights separately in every hour after observing the truth. For hourly total error project actual onto [provider minimum, provider maximum]. For daily level project mean actual onto [mean minimum, mean maximum]. For shape give the oracle a free constant per day and minimize squared distance from this constant to the feasible hourly error intervals [actual−maximum, actual−minimum]. Solve the monotone first-order condition by bisection. These are separate best cases; their level and shape optima need not be simultaneously attainable. Benchmark each against the corresponding error of the fixed DA provider blend. Report ranges, coverage, positive/negative tails, month consistency and an aggregate floor per endpoint. If the oracle still incurs at least half the DA blend's total MSE in each full month, rule out fixing a majority of that error by convex reweighting alone. This diagnostic says nothing about signed/extrapolating models' attainable error. Require the original native artifact and scores to reproduce.

## Verified daily-mean result

HOLD. The muted forecast reduced daily level error in December and increased it in January and the nine February days. Neither a repeatable bias correction nor a replicated benefit from muting meets the registered rule. Flag-off matched all 1,704 hourly predictions. All three runs used fingerprint b8aa4a0099056c25, passed causality, and matched the public round and release pin. Fixture SHA-256 06ff0d3e89ab56f130ba1a5bcf44052384cdd5d2c538cba9d3e4b377d230eb33. The initial attempt failed before scoring because the round ID was read from the nested brief; the successful arms verified it from the replay snapshot at the matched gate. The earliest seven days had no matching opening outlook. For all later 71, the index recorded the brief before the matched release. The early provider issue was subsequently backfilled.

| Arm | Run ID |
|---|---|
| Native | 20261129T011107Z_dev_full_feed_native_wind_83fa81 |
| Flag off | 20261129T011143Z_dev_mute_wind_revision_daily_mean_49f4c3 |
| Mute daily contribution | 20261129T011140Z_dev_mute_wind_revision_daily_mean_b4894d |

    GATE[dev]: FAIL vs 20261129T011107Z_dev_full_feed_native_wind_83fa81 | raw_Δ=-50769.8971 | trimmed_Δ=-1218.7977 | boot_p5=-248399.7581 | DM(lag=3) p=0.6795 | risk_adj_Δ=+4274.3552 | tail_Δ=+512587.2495 | cvar_ok=True(info)
    VERDICT: t=-0.41 vs req=1.67 (deflate n=1) | shrink_Δ=-50769.8971 (tried #1) | MDE=304640.7295  <- NOISE: t below required, do not chase

| Daily level RMS, MW | Native | Muted |
|---|---:|---:|
| December 2025, 31 days | 1,616.17 | 1,594.16 |
| January 2026, 31 days | 2,256.48 | 2,291.45 |
| February 1–9, 9 days | 1,701.75 | 1,729.74 |
| All 71 days | 1,931.50 | 1,944.59 |

Muted-minus-native daily RMS was +13.10 MW. The paired daily MSE gain from removing the term was −50,770 MW², with a 95% block interval of [−294,545, +191,148]. Removal helped on 34/71 days, and gain after dropping its five best days was −190,267 MW². The split-half gains were +84,355 then −189,755 MW². On the 38 positive-contribution days removal increased MSE by 197,426 MW²; on the 33 negative days it reduced it by 118,107 MW². Those slices overlap the monthly groups. Both arms had 1,421.46 MW shape RMS; the maximum hourly variation in the daily treatment shift was 2.3e−13 MW.

The fitted core price mapping was −0.02023 €/MWh per MW. The treatment moved the wind forecast by 189.72 MW and the V2 core spread by 3.84 €/MWh in mean absolute terms. Against realised settlement minus DA on all 71 days, daily mean spread RMS changed from 41.15 to 41.00 €/MWh, and hourly spread RMS changed from 57.43 to 57.32 €/MWh. This secondary error comparison precedes the lag, drift and thermal adjustments. Orders, fills and re-clearing were never scored.

To reproduce, use coverage.py with a temporary manifest path, then submit.py prepare/native/off/muted with a common temporary fixture. Pass --baseline and the native run ID to off and muted. Run python -m research.wind_revision_daily.review on the downloaded directory and native/off/muted IDs. The authenticated worker job records, saved summaries and artifacts, leaderboard and diagnose agree. The downloaded ledger is empty because the Hub pull transfers summaries and artifacts.

## Verified provider-envelope limit

Run 20261129T011325Z_dev_full_feed_native_wind_f012ae added hindsight diagnostics only. The original native timestamps, labels, predictions and daily scores matched exactly ([IDENTICAL], same fingerprint and causality check). A convex blend can select any forecast between the four provider extremes. Even the best choice for each realised hour leaves 1,632 MW total RMSE. Upper misses account for 78.6% of this minimum squared error: actual exceeded all providers in 717 hours on 61 days. Actual was below all four in 387 hours on 44 days, with the remaining 600 hours inside the envelope. Upper- and lower-miss days overlap. This minimum is relative to the provider-only restriction. The native ridge can extrapolate.

| Endpoint | Fixed DA blend RMSE, MW | Best possible provider-only RMSE, MW | Fraction of fixed DA MSE left |
|---|---:|---:|---:|
| Hourly total | 2,640 | 1,632 | 38.2% |
| Daily mean | 2,154 | 1,171 | 29.6% |
| Within-day shape with a free daily offset | 1,525 | 722 | 22.4% |

The total-error floor was 35.1% of DA MSE in December, 39.8% in January and 40.0% in the partial February. Thus the registered claim that at least half the DA error is inaccessible to reweighting failed. The recurrent upper miss is a design target, not an executable trade. A separate empirical coverage check on gate inputs found the previous 03:00 run's highest provider above the 11:00 maximum in 806 of 1,704 hours across 66 days. That identifies hours in which an older run can supply an upper estimate beyond the latest envelope. The incremental physical predictive value of that input remains untested. To reproduce the limit, run submit.py envelope with the same fixture and native baseline.
