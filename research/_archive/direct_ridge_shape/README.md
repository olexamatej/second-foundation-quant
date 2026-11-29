# Direct ridge hourly attribution

Pre-registered before submission. The reference is the 8b774cb selector, v2rs-kguard-nosolar-thermal-nuc, including 00–05 UTC. Evaluate only market_full/dev with complete captured delivery days in [2025-04-01, 2025-10-28) UTC, warming the native stores on earlier available gates. History is warm-up, never an extension of the scored live window. Run native, flag-off parity and one default-off flag, flatten_noncalendar_direct. Subtract from the final book spread only the within-day deviation of the final spread ridge's noncalendar direct columns. Preserve its day mean, calendar terms, structural fit, native residual/DA stores, feed branch, constraints and ladder. Keep fallback books intact. Use the standard observed-price score, causal probe and identical input fingerprints. Descriptive slices use the intersection with finite references. Count all fallbacks and missing references separately.

Hypothesis: native minus flat improves centered spread alignment beyond day-only and weekday/hour references, including across the spring-to-summer spread transition. A material effect is at least one paired daily harness MDE. Require consistent spring and later signs, positive paired native gain beyond uncertainty, and positive ex-top-five gain. A precise null that excludes one MDE or a robust advantage to flattening falsifies material incremental shape; a wide interval, missing cohort or single-regime gain leaves the attribution unresolved. For the flattening flag use the standard dev gate. Never infer shipment from observed-price replay.

Day reference is the mean of complete released days in [D−8,D−2], requiring three days. The hour-of-week reference adds the corresponding UTC weekday/hour mean demeaned profile over the preceding eight weeks, requiring four complete matching weekdays through D−2. Compare these and always-short with native day mean, native full spread and flat. Report All, Apr–Jun, Jul–Oct, calendar months, cap, weekend and 08–16 UTC versus remaining hours, positive and negative trailing spread, and post-hoc one-sided days (at least 18 of 24 hours of one sign). Count matched hours/days, feed availability, flips, intended MW and fill changes. Day-block uncertainty and drop-best-five for economics. Size phases and repeated windows on the same hours overlap. Require a full fresh live-curve gate at 60/180 MW for any later policy decision.

Before the paired jobs, an independent physical-wind run showed missing D−1 mornings on its Aug 29–Sep 26 overlap. The planned removal continues to act only on the native V2RS book. Count V2 fallback forecasts separately and reconstruct their actual forecast contributions at their own prediction boundary. They can inform descriptive day/shape accounting. They provide no treatment exposure for the pre-registered flag. Report an unexposed comparison as HOLD. The MetaCentrum input binding checks the documented spool for the live snapshot and requires zero scored archive days.

## Conditional fallback comparison

Approved before scoring the primary ablation. Activate the follow-up if either April–June or July–October has fewer than 20 complete native V2RS days and V2 fallback books exist. In a separate dev eval, set only flatten_fallback_direct. Change the native V2 spread immediately before its fallback ladder by subtracting the within-day deviation of the same noncalendar direct groups; other paths and native prediction stores remain intact. Same control, dates, gate inputs, caps and decision criteria. The 20-day threshold determines whether to run the comparison; the paired uncertainty and gate determine the conclusion.

## Verified dev decision, 2026-11-29 UTC

The reference was the all-hours selector at 8b774cb6822c96e2963fbfbdf4bcc63aaacd08a9. Historical fuel-trailing, wind-level and solar-geometry rollouts, the interim nonight policy and the later H13 policy have different books. The first unguarded remote control (20261129T002335Z_dev_bot_active_8473bf) scored archive data and was excluded. The four runs below scored the identical 210 captured days from 2025-04-01 through 2025-10-27, fingerprint 1887f7a70b2c4cfe. All passed the causality probe. The flag-off run also matched the reference's order tensors exactly. Read the named run summaries for the pre-registered diagnostics and worker logs for the execution ledger.

| Run | Run ID | Comparison with the control |
|---|---|---|
| Native control | 20261129T003406Z_dev_bot_active_76b32d | 210 live days, zero archive days |
| Flags off | 20261129T004201Z_dev_direct_shape_audit_031d81 | IDENTICAL |
| Flatten noncalendar direct shape on full V2RS | 20261129T004847Z_dev_direct_shape_audit_c1f09c | PASS, +22.14 EUR/day, t 1.68 against 1.65, MDE 32.83. HOLD |
| Flatten the same terms on the V2 fallback | 20261129T004849Z_dev_direct_shape_audit_9b1b29 | FAIL / NOISE, +18.54 EUR/day, t 0.05 against 1.65, MDE 843.69. KILL the flattening flag on this panel |

All 5,040 products had both gate-known reference forecasts. The full forecast reached the book on 7 days (4 spring and 3 later, including only 2 at 60 MW). V2 supplied the other 203. Zero days had the structural extras. The native and flattened forecasts retained the same daily means, component fits and DA forecasts. No side, size or fill changed on the untreated branch. Counts above describe captured opening briefs and release timing.

| Scored hours | Reference hit | Model day-mean hit | Always short | Trailing day | Hour-of-week | Centered spread correlation | Within-day rank correlation |
|---|---:|---:|---:|---:|---:|---:|---:|
| Apr–Jun, 2,184 | 57.42% | 56.96% | 60.26% | 56.23% | 54.30% | +0.150 | +0.136 |
| Jul–Oct 27, 2,856 | 50.18% | 50.95% | 49.16% | 47.06% | 48.67% | −0.001 | −0.007 |
| All, 5,040 | 53.31% | 53.55% | 53.97% | 51.03% | 51.11% | +0.062 | +0.055 |

Across all days 79.92% of hourly signs agreed with the forecast day mean. Hourly shape got 499 of 1,012 reversals right. The day mean accounts for 60.01% of the raw forecast sum of squares. The structural term accounts for 73.49% of the level and 90.35% of the shape under signed inner-product accounting. Provider dispersion contributes +18.66% of shape while clock, system/CF and signed provider contrasts offset some of it. These terms reuse related inputs. Executed PnL decomposes into EUR 229,466 from daily mean position times daily mean spread and EUR 163,002 from intraday position/spread deviations. Both terms depend on the limit book and fills.

Full branch removal changed 9 sides (all spring, original right on 2), 15 signed intended hourly MW values and 22 signed fills. Removing it gained 22.14 EUR/day on the full panel, but lost 4.05 EUR/day without its five best days, with 3 positive, 1 negative and 3 zero months. Fallback removal changed 337 sides (original right on 185), 753 intended hourly MW values and 864 signed fills. In the original-minus-flat direction the difference was +474.76 EUR/day in spring, −395.77 later, −554.57 at 60 MW, −342.34 after dropping the original's best five days, and −18.54 overall (95% seven-day moving-block interval −697.74 to +611.37, 5 positive and 2 negative months). The all-panel interval excludes a benefit as large as one paired MDE for retaining the fallback shape. The two periods have opposite economic signs. Sparse full-branch exposure prevents a comparable inference for a normally fed V2RS book.

The sample contains 121 days at 20 MW, 89 at 60 MW and zero at 180 MW. Caps, periods and feed paths overlap. The primary open question is whether the dominant structural term adds useful hourly timing on adequately captured fresh 60/180 MW days. Freeze the reference and flatten only the demeaned final structural contribution, with matched feeds, stores, calendar/direct terms and limits logic. Require full-branch exposure in both regimes, all-hour forecast alignment and paired live-curve evidence under the repository shipping gate. These recorded-price experiments establish no counterfactual clearing price.

### Worker gate output

```text
GATE[dev]: PASS vs 20261129T003406Z_dev_bot_active_76b32d | raw_Δ=+22.1447 | trimmed_Δ=+0.0000 | boot_p5=+2.3441 | DM(lag=4) p=0.09504 | risk_adj_Δ=+22.6077 | tail_Δ=+8.5652 | cvar_ok=True(info)
VERDICT: t=1.68 vs req=1.65 (deflate n=1) | shrink_Δ=+22.1447 (tried #1) | MDE=32.8313
GATE[dev]: FAIL vs 20261129T003406Z_dev_bot_active_76b32d | raw_Δ=+18.5367 | trimmed_Δ=-233.7912 | boot_p5=-494.1000 | DM(lag=4) p=0.9565 | risk_adj_Δ=+131.6956 | tail_Δ=+1672.4195 | cvar_ok=True(info)
VERDICT: t=0.05 vs req=1.65 (deflate n=1) | shrink_Δ=+18.5367 (tried #1) | MDE=843.6878  <- NOISE: t below required, do not chase
```
