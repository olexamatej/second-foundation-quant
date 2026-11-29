# HB14 on fresh single-writer rounds

Pre-registration before scoring, 2026-11-29. Reference code 662072a. Use the first fixed 30 delivery dates, 2026-08-10 through 2026-09-08 inclusive, after the VM writer stopped. Only settled 60 MW game rounds with the H13 no-night selector and its all-hours global-bias control qualify. Anchor the control to the final accepted book. Require original gate-time forecast inputs or validated exact reconstruction, matched round and revision, gate-available historical DA (including the warm-up), and the released auction curve. Reproduce each control order to the cent and 0.001 MW and actual add-back price/fills to market precision. Resolve ties against actual fills. Report every missing date and reason. Do not infer missing forecasts from eventual prices. Do not convert missing evidence into a zero-effect run.

Only change HOUR_DAYS from 0 to 14. Use the same gate, trailing forecasts, release revision, hours, sides, intended size, tranches, caps and strategy fallbacks. Per UTC hour use prior DA minus the bot's original DA forecast over 14 days ending one delivery hour before or at the gate, with production sample and fallback rules. Re-clear each hourly book against the released auction net of the team's accepted orders. Score paired daily EUR at combined K 0.0087, 0.02 (primary), and 0.028. Dev only. No orders.

Expect at least one paired MDE at primary K. Support requires midpoint-K dev PASS without WORSE/NOISE, fresh daily paired t >= 2.5 at primary K, positive mean at every K and positive sum after dropping the five best days. Require at least 20 fully verified days for a decision. Report monthly signs, spread sign regimes and changed fills and PnL on midday buys (10–15 UTC) and evening sells (16–23 UTC). These side/hour slices are disjoint and overlap the date/regime slices. Prior history is a sign check and the older re-clear is context. HOLD on insufficient coverage, failed receipt parity, missing published curves, or absence of support in the predicted slices. A valid adverse result rules out this implementation on this window. No parameter search, select, holdout, or production changes.

## Standard market_full control

The saved [pinned control](../../../runs/summary/20261129T022634Z_dev_bot_active_512ac9.json) and [receipt check](../../../runs/summary/20261129T023151Z_dev_bot_active_a2d596.json) both contain all 30 dates from August 10 through September 8, 30 live days, zero archive days, identical fingerprint 9111413a9e0c2a1b and a passing causality check. The all-flags-off scores are IDENTICAL. In the scoring step, each hour's sorted (side, limit in cents, tranche size in 0.001 MW) tuples were hashed and compared against the organizer's final non-voided results for the same source round. All 30 receipts were revision 1.

The standard control matches 0 of 540 active hourly books and every one of the 180 empty overnight books. No standard-replay PnL estimate qualifies for this comparison. The VM writer's last recorded DA forecast is for August 8. The second reconstruction uses provider issue times, outage publication times, and prior-morning partial settlements from the opening poll. It must meet the same receipt requirement. The separate selector change in commit 1b2ef60 enables the hourly policy. It was not part of these experiment records.

## Fresh baseline decision — HOLD

[Full-feed control](../../../runs/summary/20261129T024822Z_dev_bot_active_0c95d1.json) and [auction add-back verification](../../../runs/summary/20261129T025200Z_dev_bot_active_385f78.json) each contain 30 live days, zero archive days, August 10 through September 8 inclusive, fingerprint 0ac348b468c470f4 and a passing causality check. Forecasts and historical forecast errors were rebuilt from gate-eligible forecast vintages, outage notices, and the original indexers' opening-poll D−1 morning settlements. All 30 latest provider vintages matched the opening outlook at 0.1 MW precision. All 30 dates had usable morning data. Each final team receipt was revision 1 and covered the 18 intended hours.

Side agreed on 522/540 active hours. Side and tranche sizes both agreed in 459. Across those 459 hours, the median of the hourly mean absolute limit differences was 1.218 EUR/MWh. No active hourly book matched to the cent, so zero days cleared the pre-registered 20-day minimum. On the actual orders, removing the team and adding back its whole book reproduced the clearing price and individual fills on all 720 hours and 5,360 tranches. Maximum errors were 0.000050 EUR/MWh and 0.000509 MW. The actual books had 58 midday buy hours across 15 days and 169 evening sell hours across 27 days. Both slices occurred on 12 days. Sixteen dates had positive mean spread and fourteen negative. No exact-policy incremental PnL or t-statistic is identified. The two controls passed the all-flags-off IDENTICAL check. The separate later fixed-price study in cf4a27a uses another delivery window.

## Pre-registered conditional PnL estimate

Requested after the exact control decision, before inspecting any conditional PnL. Same 30 dates, data and source revisions. Use the official accepted book as the economic baseline. At the gate, run the pinned model with the reconstructed forecast cache and HOUR_DAYS=14. Record the signed difference between that UTC hour's trailing DA forecast error and the existing global correction wherever the live code actually uses the correction. Use zero when the correction falls back. In the scorer only, add the resulting EUR/MWh amount to each accepted limit, round to cents and clip to the original bounds. Keep orders already at either bound fixed because their unrounded prices are unavailable. Freeze all actual sides, quantities, product hours and tranches. This estimates the value of the reconstructed correction on actual exposure. The originating writer's raw forecasts and the fraction of a cent below each rounded quote remain unknown.

Primary metric is paired EUR/day re-cleared against the same stripped curves, with realised price adjusted by minus 0.02 times the change from actual net MW. Also report K_RT 0.0087 and 0.028, total, paired t and interval, ex-best-five, months and regime signs, and the two pre-defined hour/side slices. Verify actual add-back again. An economic dev gate applies only to this conditional policy. An estimated gain supports forward shadowing. It does not supersede the exact-policy HOLD.

## Conditional estimate — positive, dev gate FAIL / NOISE

[Official accepted-book control](../../../runs/summary/20261129T025508Z_dev_hb14_receipt_control_0ed865.json), [default-off parity](../../../runs/summary/20261129T025538Z_dev_hb14_conditional_754db0.json) and [HB14 price-shift run](../../../runs/summary/20261129T025536Z_dev_hb14_conditional_f8d38e.json) each cover all 30 dates, August 10–September 8 inclusive, with 30 live days, zero archive days, fingerprint 2830905b07c6ec64 and causality checked. The job-specific worker ledgers record success. The saved-summary leaderboard and paired artifact diagnose confirm the comparison. Default-off is IDENTICAL to the control. The primary gate and verdict are reproduced below.

```text
GATE[dev]: FAIL vs 20261129T025508Z_dev_hb14_receipt_control_0ed865 | raw_Δ=+2069.5481 | trimmed_Δ=+2158.8672 | boot_p5=-131.0796 | DM(lag=3) p=0.1173 | risk_adj_Δ=+1096.4501 | tail_Δ=+1475.1548 | cvar_ok=True(info)
VERDICT: t=1.61 vs req=1.70 (deflate n=1) | shrink_Δ=+2069.5481 (tried #1) | MDE=3200.4942  <- NOISE: t below required, do not chase
```

| Realised impact K, €/MWh per MW | Mean paired Δ, €/day | Total Δ, € | Δ excluding five best days, €/remaining day |
|---:|---:|---:|---:|
| 0.0087 | +2,149 | +64,482 | −743 |
| 0.0200 | +2,070 | +62,086 | −822 |
| 0.0280 | +2,013 | +60,391 | −878 |

At K 0.02, accepted-book control averaged −1,283 €/day and the repriced book +787 €/day. Daily wins were 15/30. The unadjusted paired daily t is 1.22, with a 95% Student interval of −1,395 to +5,534 €/day. The harness serial-dependence-adjusted statistic above is 1.61. Two partial months were positive and none negative. August contributed +41,994 € over 22 days and September +20,093 € over eight. Removing the five best days leaves −20,551 € over the remaining 25.

All 5,360 quoted limits moved. Net fills changed in 189 of the 540 active hours. Midday buys added 985 MWh and +19,134 €. Evening sells added 3,325 MWh and +24,357 €. Together these disjoint hours account for 70% of the gain. Their daily samples overlap on 12 dates. Positive-average-spread days averaged +3,742 €/day (16 dates), negative-average-spread days +158 €/day (14 dates). These hindsight slices overlap the execution slices. No regime-specific gate or 180 MW estimate was run.

Decision: HOLD the exact-policy attribution. The conditional estimate supports the proposed fill mechanism and fails the economic dev gate. No deployment or size increase follows from this test. For a transfer test, capture both limit books from the same writer state before the gate, then re-clear them on later settled curves.
