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
