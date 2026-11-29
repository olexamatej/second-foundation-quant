# Sunday weak-buy offset

## Preregistration

Freeze the current selector from `a891f1db44fecbf7159bb097f6b79cd8757ace36`. Preserve its active Saturday rule, HB14, beta 0.10, night filter, caps and forecasts. Test one default-off research flag. On Sunday UTC, for an effective spread forecast strictly between zero and the existing `WEAK_S`, suppress only the aggressive tranche's extra offset. The hypothesis is about one paired minimum detectable effect from avoiding sufficiently adverse Sunday buy fills. Compare its baseline with the Saturday and Sunday buy and sell attribution, including volumes and signed realized edge, and verify the weak-buy subset independently of the all-buy figures.

Replay every eligible complete 60 MW Round 2 day in the pinned capture and in the organizer-clock panel. Pair the unchanged selector and flag off and on on identical rows. Check exact default and off-scope order parity, tranche quantity and timestamp targeting, and chronological prefix invariance. Sunday-only curves use the same residual curve and accepted-book parity as the Saturday study, with realized self-impact K of 0.0087, 0.02 and 0.028 EUR/MWh per MW. A Sunday curve gate failure or a mixed impact sign kills the fixed rule. A curve dev pass with positive signs across K and a positive result after removing the five best dates goes to HOLD for independent evidence. Discuss capture, organizer-clock fixed prices, and curve scores separately. This research does not edit the live selector or the reusable ladder.

## Starting attribution

The earlier HB14 attribution run `20261129T022533Z_dev_round2_transfer_incumbent_e4dba9` covered 22 Saturdays and 22 Sundays. It predates conviction sizing and the Saturday offset change. Wrong-side share divides wrong-side filled MWh by all filled MWh on that order side. Net PnL per filled MWh includes both winning and losing fills.

| Day and side | Offered MWh | Filled MWh | Fill rate | Wrong-side share | Net EUR/filled MWh |
| --- | ---: | ---: | ---: | ---: | ---: |
| Saturday buys | 11,617.63 | 5,811.15 | 50.0% | 51.9% | +1.10 |
| Sunday buys | 9,929.17 | 4,689.45 | 47.2% | 71.4% | −25.32 |
| Saturday sells | 10,812.87 | 7,872.12 | 72.8% | 30.4% | +18.03 |
| Sunday sells | 12,243.18 | 9,424.86 | 77.0% | 46.5% | +9.34 |

In that sample Sunday had worse wrong-side exposure on buys and sells. The weak-buy scope is measured separately using the frozen selector's effective spread when its ladder actually builds a product.

## Full fixed-price replay

The current selector resolves to `v2rs-kguard-nosolar-thermal-nuc-h13-nonight-b0.1-hb14-sat-weak-buy0`. The pinned 60 MW panel runs from July 31, 2025 through November 4, 2026 UTC. The strict VM capture uses publication and capture observation cutoffs. The wider panel uses the organizer's product-end clock and appends only later complete captured dates whose sources agree on the overlapping prices and game history revision.

| Panel | Eligible days / Sundays | Reference | Flag off | Flag on | Δ EUR/all days | Δ EUR/Sunday |
| --- | ---: | --- | --- | --- | ---: | ---: |
| VM capture | 231 / 33 | `20261129T025200Z_dev_round2_sunday_incumbent_a0fe24` | `20261129T025221Z_dev_round2_sunday_weak_buy_9c243e` | `20261129T025242Z_dev_round2_sunday_weak_buy_d32dee` | −10.10 | −70.72 |
| Organizer clock | 462 / 66 | `20261129T025200Z_dev_round2_sunday_incumbent_722739` | `20261129T025220Z_dev_round2_sunday_weak_buy_b8eab8` | `20261129T025241Z_dev_round2_sunday_weak_buy_274938` | −19.81 | −138.69 |

Flag-off runs were identical. The first panel changed 27 filled hours and the second 59. Both results were confined to Sundays.

```text
GATE[dev]: FAIL vs 20261129T025200Z_dev_round2_sunday_incumbent_a0fe24 | raw_Δ=-10.1029 | trimmed_Δ=+0.0000 | boot_p5=-26.8650 | DM(lag=4) p=0.4578 | risk_adj_Δ=+0.9318 | tail_Δ=+64.1688 | cvar_ok=True(info)
VERDICT: t=-0.74 vs req=1.65 (deflate n=1) | shrink_Δ=-26.0621 (tried #2) | MDE=33.7711  <- NOISE: t below required, do not chase
GATE[dev]: FAIL vs 20261129T025200Z_dev_round2_sunday_incumbent_722739 | raw_Δ=-19.8124 | trimmed_Δ=+0.0000 | boot_p5=-43.6275 | DM(lag=5) p=0.1543 | risk_adj_Δ=-16.3301 | tail_Δ=-13.7611 | cvar_ok=True(info)
VERDICT: t=-1.43 vs req=1.65 (deflate n=1) | shrink_Δ=-36.1437 (tried #2) | MDE=34.5121  <- NOISE: t below required, do not chase
```

## Weak buys under the frozen selector

Order attribution on the 462-day organizer-clock panel applies beta 0.10 and the already enabled Saturday rule. A weak buy requires the effective ladder spread forecast to be positive and below `WEAK_S`. The other-buy group covers the remaining buy orders. All fill diagnostics in this table use recorded prices.

| Day and order group | Offered MWh | Filled MWh | Fill rate | Wrong-side share | Net EUR/filled MWh |
| --- | ---: | ---: | ---: | ---: | ---: |
| Saturday all buys | 19,998.444 | 16,674.637 | 83.4% | 57.1% | −4.42 |
| Saturday weak buys | 4,325.194 | 2,803.046 | 64.8% | 49.9% | +2.89 |
| Saturday other buys | 15,673.250 | 13,871.591 | 88.5% | 58.6% | −5.90 |
| Saturday sells | 17,856.002 | 15,231.369 | 85.3% | 35.2% | +12.79 |
| Sunday all buys | 17,265.852 | 14,551.320 | 84.3% | 48.7% | −1.12 |
| Sunday weak buys | 5,672.592 | 4,164.169 | 73.4% | 52.3% | +8.42 |
| Sunday other buys | 11,593.260 | 10,387.151 | 89.6% | 47.3% | −4.94 |
| Sunday sells | 18,040.786 | 15,526.673 | 86.1% | 36.1% | +18.61 |

Weak buys were profitable on the broader organizer-clock panel even though 52.3% of their filled volume was on the wrong side. The 231-day strict capture gives −€12.17/MWh for Sunday weak buys, compared with +€12.61/MWh for Saturday weak buys. An effective HB14 correction reached 9 of the 201 eligible Sunday weak-buy products in the strict capture and 351 of 352 on the organizer clock. The two clocks give different estimates of available lagged settlement coverage. The organizer-clock panel includes all 231 captured dates, so its 462-day estimate and the strict capture estimate overlap.

The marginal fills removed by the flag tell the same story on both panels. On the strict capture, it removed 142.733 profitable MWh worth €5,063.94 and 67.897 losing MWh worth €2,730.18 in avoided losses. On the organizer clock, it removed 291.557 profitable MWh worth €17,932.40 and 133.784 losing MWh worth €8,779.07. Respectively, 201 and 352 product books changed and the altered fills fell on 19 and 31 Sundays. For both panels the VM matched the hand-rebuilt aggressive tranches, preserved the passive tranches and all Saturday orders, and verified exact off-state books, forecasts, quantities and chronological prefixes.

## Released-curve comparison

The VM fetched organizer curves and final accepted books for all 66 Sundays. The scorer verified 946 of 1,188 active products against the released clearing price and accepted fills after removing and reinserting the actual book. The matched score covers 65 Sundays from August 3, 2025 through November 1, 2026. Two Sundays had complete 18-hour active coverage. Both hypothetical books use the same residual curves, with realized-price self-impact applied relative to the accepted team's net volume.

The [flag-off run](../../runs/summary/20261129T025406Z_dev_round2_sunday_weak_buy_20aaac.json) and [flag-on run](../../runs/summary/20261129T025429Z_dev_round2_sunday_weak_buy_cdec84.json) share fingerprint `1d6d0629ed5722ed` and identical hours and dates. Net volume and PnL changed in 45 matched hours at the primary coefficient.

| Realized self-impact coefficient, EUR/MWh per MW | Flag-on Δ EUR/scored Sunday |
| --- | ---: |
| 0.0087 | −41.23 |
| 0.02 | −41.22 |
| 0.028 | −41.22 |

```text
GATE[dev]: FAIL vs 20261129T025406Z_dev_round2_sunday_weak_buy_20aaac | raw_Δ=-41.2230 | trimmed_Δ=-38.8630 | boot_p5=-173.9539 | DM(lag=3) p=0.6237 | risk_adj_Δ=-11.6519 | tail_Δ=+205.4504 | cvar_ok=True(info)
VERDICT: t=-0.49 vs req=1.67 (deflate n=1) | shrink_Δ=-41.2230 (tried #1) | MDE=208.1548  <- NOISE: t below required, do not chase
```

Dropping the five best dates leaves −€164.27 per scored Sunday. Six months were positive, seven negative and three flat. The first chronological half lost €147.29 per scored Sunday and the second gained €68.16.

**KILL the Sunday transfer.** The strict capture identifies adverse Sunday weak buys in aggregate. The wider panel with effective HB14 shows positive average weak-buy edge and negative edge for the remaining buys. In both fixed-price panels, the offset change removed more profitable PnL than it saved, and the matched curve comparison lost at every configured impact coefficient. The Sunday rule is scoped to research.
