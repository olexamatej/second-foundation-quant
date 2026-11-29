# Physical upgrades on fixed production execution

**Deployment decision.** Keep the 180 MW production night book. Across 91 fresh delivery days the clean price-center substitution gained 49 EUR/day with paired t = 0.38, below the required 2.5. Both physical candidates also failed their production comparisons. [Latest paired execution evidence](night_r3_clean_da.json)

## Protocol frozen before the new capture

Use original Round 2 opening briefs and released outcomes. Train chronologically from July 31, 2025. Warm up for 262 days, screen the following 238 days through December 12, 2026, and reserve December 13, 2026 through February 23, 2027 for a single forward assessment. The last date allows an extra delivery day to settle before capture. All first 500 days have informed earlier research choices.

Compare one candidate per target against the frozen clean estimate and the pinned production estimate on paired negative daily mean absolute error. Thermal corrects production total availability using mature derating and changes in announced nuclear and non-nuclear outages. Demand corrects the four-provider mean using provider deviations and paired issue-time revisions. Both use mature labels only. Require a passing dev gate against both controls before substituting a candidate into the combined book. Freeze substitutions on the 238 days. Publish fresh accuracy for both candidates regardless of screening.

Pin the production policy at e8c7c4e61f0017a078771e08acc1069e11e25410. Compare its original book, production execution around the clean auction price with native spread, and independently accepted physical substitutions. Use the same products, volume limits, gate inputs and clearing curves. Inspect nominal production PnL, delivered team receipts separately, and sensitivity to combined self-impact of 0.0087, 0.02, and 0.028 EUR/MWh per MW, where comparable. Report paired uncertainty and concentrated wins. This is offline research on the dev ledger.

## Round 3 addendum before scoring

The organizer uses one game ID across the phases. Original opening limits identify November 23, 2026 as the switch from 60 MW to 180 MW per side. The last 20 days of the first 500 were already inspected at 180 MW. Require each candidate to pass both controls on the original 238-day screen and the 218-day 60 MW subset ending November 22. The known 20 days alone cannot qualify a component. At the user's Round 3 update, the active delivery was March 14, 2027. Add the 18 released days February 24 through March 13 to the previously registered 73. Evaluate all 91 fresh 180 MW days on identical books and show both disjoint portions. The original model and all choices stay fixed across the boundary.

## Decision on the 91 new 180 MW days

Retain production estimates for thermal availability and demand. Keep the clean day-ahead estimate available as a price forecast. The evidence falls short of switching the trading price center.

| Daily mean absolute error | Original clean | Upgraded | Pinned production | Paired t, upgraded versus pinned |
|---|---:|---:|---:|---:|
| Total thermal availability, MW | 764.98 | 578.97 | 573.66 | −0.60 |
| Demand, MW | 857.07 | 840.08 | 835.05 | −0.28 |
| Day-ahead price, EUR/MWh | 7.08 | Same clean forecast | 16.71 | +13.85 |

Thermal's mature derating correction closed most of the old gap. The simpler production estimate still had the smallest error. On the last 18 days both physical challengers had slightly smaller errors than production, with t of 0.67 for thermal and 0.28 for demand. Neither qualified on the earlier 60 MW screen. See the [frozen screening](r2_upgrades.json), [91-day physical results](r3_all_upgrades.json), [18-day supplement](r3_latest_upgrades.json), and [auction forecast comparison](r3_auction.json).

| Incremental settlement impact | Accepted team receipts, EUR/day | Pinned ladder, EUR/day | Clean price center on pinned ladder, EUR/day | Change vs pinned, EUR/day | Paired t |
|---|---:|---:|---:|---:|---:|
| 0 | −594 | −423 | +244 | +667 | 1.30 |
| 0.0087 | −594 | −686 | −38 | +649 | 1.27 |
| 0.0200 | −594 | −1,029 | −404 | +625 | 1.23 |
| 0.0280 | −594 | −1,271 | −663 | +608 | 1.20 |

All 91 days and 2,184 hours passed the accepted-receipt and pinned order parity checks. At K = 0.02 the price-center change gained EUR 56,851 against the pinned selector, with three positive months and one negative. The mean difference fell to −101 EUR/day after removing the five best relative days. The first 73 days gained 380 EUR/day (t 0.66), and the last 18 gained 1,619 EUR/day (t 1.61). Compared with actual team receipts over all 91, the change gained 190 EUR/day (t 0.07). Round 3 price accuracy has a clear winner. Trading performance remains uncertain. [Paired trading runs](upgrade_execution.json) · [Admission audit](upgrade_execution_audit.json)

K is the incremental real-time price response per MW difference from the actual filled position. The replay independently re-clears the day-ahead auction on each original curve. Actual team PnL comes from receipts. Reconstructed selector results assume the source defaults and the available gate-time history. The combined-K live shipping rule is a different test.

## Reproduce an opening

The VM archive under `/srv/hackathon/apps/market-index/data` contains the new official capture in `grid-r3-upgrade-20270314`, the older 500-day source in `grid-r2-combined-20261213`, and the new forecast tapes in `grid-r3-forward-20270314`. Use `upgrade_inputs.merge(prefix, fresh, dest, stop=date(2027, 3, 14))` to recreate the combined opening and feed directories. The original training archive digest is `bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f`.

The offline entry point accepts a standalone opening with `--brief` or an archived date with `--replay-day`. It takes the model groups from the original study and the physical slot choices from the development runs. On March 13 its independent reconstruction matched all 180 orders and all hourly trading signals exactly. [Cold gate](fixed_gate.json) · [Batch book](upgrade_gate_example.json)

```sh
PYTHONPATH=.:kit OPENBLAS_NUM_THREADS=1 python -m research.grid_model.hybrid_predict \
  --replay-day 2027-03-13 --frozen "$original/frozen.json" --panel "$upgraded/upgrade_panel.parquet" \
  --official "$merged/official" --feeds "$merged/feeds" --archive "$archive" --pinned-repo . \
  --fixed-ladder-choices "$upgraded/upgrade_choices.json" --production-forecasts "$upgraded/upgrade_production.parquet" \
  --fixed-ladder-reference research/grid_model/upgrade_gate_example.json --output gate.json
```

## The team's newer 180 MW selector

The team changed its sizing, midday buy exclusions and hourly shape and wind adjustments in the selector at `9b3d97f`. Replaying that version at its source defaults gave +6,984 EUR/day at incremental settlement K = 0.02. The frozen challenger earned −404 EUR/day and the team's recorded books earned −594 EUR/day. Current code therefore gained EUR 7,388/day against the challenger (t 2.00), or EUR 2,056/day after dropping its five best relative days. The differences were +9,962/day over the first 73 days and −3,050/day over the last 18. Its authors used some of these dates during development. Historical live settings and restart state are unverified, so the receipt and code comparisons answer different questions. [Newer production replay](current_r3.json)

Replacing only the day-ahead price center inside the same `9b3d97f` selector added 44 EUR/day at K = 0.02 (paired t 0.43). Removing its five best differences reduced the result to −100 EUR/day. Two months gained and two lost. The first 73 days gained 92 EUR/day and the final 18 lost 152 EUR/day. All 4,368 product-and-side submitted MW totals matched at the exchange precision of 0.001 MW. The gate replay changed limit prices on every day. [Price-only comparison on the daytime wind-jump selector](current_r3_clean_da.json)

## Deployment decision on the updated night book

Retain production revision `e2fc631`. At incremental settlement K = 0.02 the original selector earned 11,890.46 EUR/day and the same ladder with clean prices earned 11,939.08 EUR/day. The gain of 48.62 EUR/day had paired t = 0.38 against a shipping threshold of 2.5. It became −138.74 EUR/day after removing the top five relative days. Two months gained and two lost. The latest 18 days lost 146.09 EUR/day. Across K = 0, 0.0087, 0.02 and 0.028 the gains ranged from 47 to 54 EUR/day and all four ex-top-five comparisons lost money.

Independent native shadow books matched on all 91 days, and all 4,368 hourly buy/sell volume totals matched to 0.001 MW after the price substitution. Only pricing changed. The paired trading gate failed, so the experiment ended before historical shipping checks or a deployment. [Latest native orders and PnL](night_r3.json) · [Price-only comparison](night_r3_clean_da.json) · [Canonical paired run](../../runs/summary/20261129T035823Z_dev_grid_current_r3_e2fc631_clean_da_f6edc0.json)
