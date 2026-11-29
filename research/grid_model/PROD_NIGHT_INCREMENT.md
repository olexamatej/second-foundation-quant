# Night jump size on the updated EW5 production ladder

## Decision before scoring

Pin the production selector at 2a9c2b4 (EW5, NEL sizing, 8–44 price offsets). Compare the published selector with one change, increasing the existing overnight jump coefficient from 40 to 60 MW per z-score and preserving its gates and all other behavior. This increment was nominated on an older book. Use every newly settled 180 MW date from August 30 to September 18, 2027 inclusive, 20 dates reserved while the September 19 delivery was open. Earlier Round 3 dates can identify code and establish history and descriptive performance. Gate the paired PnL against the pinned baseline on the fresh dates at incremental settlement impact 0.02. Use the released curves, the native submissions as the settlement impact anchor, all three required K values, both tail trims and the ordinary production shipping criteria. Verify which parts of the new book the parameter actually changes. Any live-revision uncertainty must be kept distinct from the comparison of two pinned recipes.

The VM writer log verifies the runtime switch on September 11. The deployed selector and MM helper both match the pinned Git blobs. Only September 11–18 in the original 20-day freeze were actually submitted with EW5. Before observing any candidate PnL, the September 26 opening made another seven settled EW5 days available. For the separate submission-anchored audit use September 11–25 (15 dates) and expose September 19–25 as its later slice. The pinned-revision replay retains the original September 18 cutoff.

## Decision

Keep the existing 40 MW/z overnight wind coefficient. On the actual EW5 submissions from September 11–25 the 60 MW/z change lost between €67.14 and €65.19 per day at K = 0.02 (paired t approximately −0.05). All 15 dates passed native receipt parity. September 11–18 gained €1,005–€1,008/day, but September 19–25 lost €1,292/day. All 90 overnight product hours were covered. The original daytime orders were reused.

| Candidate minus native, EUR/day | Pinned EW5 on 300 Round 3 days | Pinned EW5 on 20 reserved days | Actual EW5 on 15 deployment days |
|---|---:|---:|---:|
| K = 0.0087 | +142 | +1,006 | +87 to +89 |
| K = 0.02 | −42 | +803 | −67 to −65 |
| K = 0.028 | −172 | +660 | −176 to −174 |
| K = 0.02, remove five best paired days | −344 | −1,046 | −2,435 |
| K = 0.02, remove five worst paired days | +362 | +2,382 | +2,356 to +2,359 |
| K = 0.02, remove both tails | +61 | +398 | +44 |

The original 20-day source replay compared like-for-like strategies and included 12 days before EW5 went live. On the eight deployment days within it, 186 of 192 reconstructed hourly books matched the submitted orders in full. The 15-day test uses the actual accepted book and the writer's aligned pre-submit telemetry. The trace had an empty round identifier. It was joined through the writer's accepted round and revision, strategy, delivery date, unique full product grid and submission timestamp. The production code and opening briefs recover the change in the overnight position. Since the writer logs the final quote to cents, multiple pre-rounding centers can yield the same accepted book. Re-clearing all feasible rounded alternatives gives the stated PnL range. Both endpoints give the same decision.

The full 300-day replay won eight calendar months and lost three at K = 0.02, t = −0.13. The 15 deployment dates all fell in September and their aggregate was negative. [Source replay on 300 days](prod_night_all.json) · [20 reserved days](prod_night_new.json) · [Accepted submission replay](prod_night_live_eval.json) · [Daily matching audit](prod_night_live_audit.json) · [Deployed source hashes](prod_night_deployment.json)

## Registered midpoint

Test exactly 50 MW/z versus the same 40 MW/z EW5 baseline on actual accepted books. September 11–25 is the previously inspected comparison. Freeze September 26–October 17 inclusive as a separate later window: the pinned writer telemetry observed during the prior audit ended October 17. Score all eligible dates with matching writer, pre-submit trace, receipts and curves, and publish any exclusions. Use K = 0.02 as primary, the existing K stresses and the same five-day trims. Compare the midpoint with 60 on the common September 11–25 dates. Daily paired differences are re-cleared independently for each setting. The production shipping gates still apply.

Also re-clear the fixed 50 MW/z candidate in the existing pinned-production 300-day and 20-day source replays for comparability with the previous scorecard. Treat both as previously examined windows.

## Midpoint result on accepted EW5 orders

Keep 40 MW/z. The 50 MW/z candidate passed the receipt and writer matching checks on every one of the 37 requested 180 MW delivery dates. Every native control reproduced the submitted PnL exactly. The range on later dates comes from the exchange rounding the accepted price ladder to cents. Each endpoint below uses its own ranked daily differences.

| 50 minus 40, EUR per retained day | September 11–25 (15) | September 26–October 17 (22 fresh) | Both windows (37) |
|---|---:|---:|---:|
| K = 0.0087 | −277 | +407 to +442 | +130 to +151 |
| K = 0.02 | −368 | +367 to +400 | +69 to +89 |
| K = 0.028 | −433 | +338 to +371 | +25 to +45 |
| K = 0.02, paired t | −0.44 | 1.24 to 1.29 | 0.15 to 0.20 |
| K = 0.02, remove five worst days | +1,262 | +751 to +794 | +716 to +740 |
| K = 0.02, remove five best days | −1,808 | −242 | −568 to −559 |
| K = 0.02, remove five from each end | +14 | +49 | +81 to +92 |

The fresh window gained in both partial calendar months. Across the full 37 dates, September lost and October gained at K = 0.02. The fresh test misses the required paired t of 2.5 and loses money after removing its five best days. On the same 15 dates previously tested at 60 MW/z, 50 earned €301–€303/day less than 60. These are comparisons of the actual accepted EW5 books re-cleared at each coefficient. [First 15 days](prod_midpoint_old.json) · [Fresh 22 days](prod_midpoint_new.json) · [Fresh receipt and telemetry audit](prod_midpoint_new_audit.json)

## Midpoint result on the pinned EW5 source replay

The source replay compared the same two EW5 recipes on 300 Round 3 dates through September 18, including the previously reserved final 20 dates. Its 40 MW/z daily baseline reproduced the prior 60-versus-40 study at every tested K.

| 50 minus 40, EUR per retained day | 300 days | Last 20 of those days |
|---|---:|---:|
| K = 0.0087 | +81 | +389 |
| K = 0.02 | −19 | +276 |
| K = 0.028 | −89 | +196 |
| K = 0.02, paired t | −0.10 | 0.45 |
| K = 0.02, remove five worst days | +230 | +1,293 |
| K = 0.02, remove five best days | −198 | −799 |
| K = 0.02, remove five from each end | +52 | +189 |
| K = 0.02, positive / negative calendar months | 8 / 3 | 1 / 1 |

Both windows failed the dev gate at each prescribed impact coefficient. [Full 300-day source replay](prod_midpoint_pinned_all.json) · [20-day source replay](prod_midpoint_pinned_new.json)

As a wider sensitivity check on the same 300 dates at K = 0.02, removing the 50 worst paired days produces +€865/day for 50 versus 40, and removing the 50 best produces −€847/day. Removing 50 from each end gives +€50/day over the middle 200. For 60 versus 40 those figures are +€1,506, −€1,436 and +€150/day respectively. All removals use each candidate's own daily differences, ranked after settlement.
