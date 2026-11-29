# Learning when to change the production book

## Decision fixed before scoring

Use every settled 180 MW date from November 23, 2026 through July 28, 2027. Dates through July 5 (225 days) are development data. The open delivery at registration was July 29. July 6 through July 28 (23 days) are reserved for forward comparison. No fitting on current or future labels. Retain the actual team's book unless one supported local change improves its modeled PnL.

The alternatives at each hour add or remove one average submitted tranche from one side. Preserve original limits and resize that side proportionally within its published capacity. Learn four separate marginal values from completed historical auctions re-cleared with the original inputs, as incremental EUR relative to holding the submitted book. Train at fixed incremental settlement impact K = 0.02. Model target is incremental EUR per changed offered MW. Use whole 180 MW days through D−2, only when the day has ended by the current gate. Fit on actionable observations. Rank by predicted total incremental EUR among actions whose predicted value clears 1.96 estimated standard errors. When none qualifies, hold. This threshold is a fixed conservative action rule, not a simultaneous confidence guarantee.

Compare nested gate inputs: (1) submitted book characteristics and time of day, (2) the distance from the side's limit to the frozen auction price estimate, (3) the clean settlement-minus-auction forecast. Use standardized ridge with unit penalty and day-cluster uncertainty. No hyperparameter or order-size sweep. Use native receipt parity, all four incremental impact scenarios, ex-top-five and symmetric tail trims. Compare each arm with unchanged orders, and each added forecast against its immediate precursor. Positive PnL alone cannot establish incremental value for the information. Apply the team's live shipping gates before any production change.

## Why the earlier sizing rule cut profitable buys

The diagnostic reconstructs the earlier probability-of-profit rule on June 19 through July 5, before applying cap allocation or rounding. Fill rates are weighted by submitted MWh. Expected and realized payoffs are weighted by the original filled MWh. This second weighting compares forecasts and outcomes on precisely the exposure that earned the money. [Calibration evidence](sizing_calibration.json)

| Buys grouped by recommendation | Predicted fill | Actual fill | Predicted win on fills | Actual win on fills | Expected margin | Realized margin |
|---|---:|---:|---:|---:|---:|---:|
| Reduce | 65.7% | 65.9% | 44.7% | 76.8% | −€5.34/MWh | +€57.01/MWh |
| Increase | 33.1% | 30.0% | 53.0% | 64.1% | +€2.77/MWh | +€25.57/MWh |

The 6,007 MWh of original fills in the reduce group earned more per MWh than the increase group. Cap allocation explains little of this reversal. Among orders actually cut after caps and rounding, the respective expected and realized margins were −€4.81 and +€53.50/MWh. Agreement on the group's aggregate filling rate does not establish order-level calibration.

## Marginal size decision

All 248 days passed receipt parity. At incremental impact K = 0.02, daily uplift over the submitted book on all days was +€21.94 for book-only, −€0.49 with the auction forecast and −€2.76 with the settlement spread added. On the 23 reserved days, the respective total gains were −€0.001, +€0.592, and +€0.480. All gates failed. The auction variant changed 201 hourly books and 26 net fills. The final variant changed 151 books and 23 net fills. Both sides of all 552 original books already offered 179.995 of the allowed 180 MW. Source is the verified original orders from the July 6–28 capture. The nominal option to increase size had just 0.005 MW of remaining capacity per side. [All days](marginal_all.json) · [23-day comparison](marginal_new.json)

On the earlier buys marked for reduction, the model expected €19.16/MWh day-ahead and €13.82/MWh at settlement, conditional on filling. Realized prices on the same filled exposure averaged €20.78 and €77.80. Settlement accounted for +€63.98/MWh of the +€62.35/MWh margin error, while auction price contributed −€1.63/MWh. [Price error attribution](sizing_calibration.json)

## Fixed-capacity reallocation, registered before scoring

The next action moves one average native tranche between the passive and aggressive halves of the same side's limit levels. Preserve side totals in 0.001 MW ticks, maintain original quote prices and retain the opposite side. Fit counterfactual euro gain per MW transferred one way under K = 0.02. Use the same four actions, day maturity, nested features, conservative support rule and original-book benchmark. The July 6–28 books showed the capacity constraint. Those dates therefore join development. The open delivery was August 13 at registration. Freeze July 29 through August 12 inclusive as 15 previously unexamined forward days, and score all 263 dates separately. Favor a forecast input only if it improves on both its predecessor and the actual book. Use the existing shipping gates. No sweeps on the reserved window.

At K = 0.02, measure the maximum gain available if one could choose the most profitable of the four permitted moves or hold after seeing each hour's outcome. This hindsight diagnostic separates the size of the opportunity within the fixed ladder from the learner's ability to identify it before the gate.

## Fixed-capacity decision

All 263 dates and 6,312 hourly products passed the audit against the team's actual submitted orders. The separate forward run used all 15 reserved days (360 hours) with 248 prior days available for chronological training. The original books on every forward product had ten distinct buy and ten distinct sell limits. Each side offered 179.995 MW. [All 263 days](allocation_all.json) · [15 forward days](allocation_new.json)

| Reallocation policy | All 263 days, EUR/day | Paired t | Remove best 5 | Remove worst 5 | Remove both tails | Reserved 15 days, EUR/day |
|---|---:|---:|---:|---:|---:|---:|
| Book only | −33.67 | −1.63 | −61.84 | +13.76 | −14.04 | 0.00 |
| Add auction estimate | −36.67 | −1.76 | −65.52 | +10.54 | −17.95 | 0.00 |
| Add settlement spread | −40.60 | −1.85 | −62.51 | +6.53 | −14.88 | 0.00 |

Each figure compares with the original book, using K = 0.02. All three policies lost on the full window at K = 0, 0.0087, 0.02, and 0.028. The full model's average deltas at those four K values were −€38.85, −€39.61, −€40.60 and −€41.30/day. Its full-window monthly counts were two positive, five negative and three flat (within €0.000001); fresh results were flat in both months. Adding the auction signal cost €3.01/day against book-only. Adding the settlement signal cost another €3.93/day against the auction arm. No variant met the live shipping criteria.

On the reserved dates the auction variant moved a cumulative 233.987 MW across the price ladders in 13 hourly books. Adding settlement moved 161.991 MW in nine. Neither changed a single hourly net fill. The book-only learner chose to hold all 360 times. Trimming either or both tails leaves the forward comparison flat to the cent.

The opportunity set was economically substantial. With hindsight the best of precisely the same four actions or hold gained €5,855.47/day above the original book on the reserved dates. Actual submitted books averaged €2,072.20/day. The hindsight result is an optimistic ceiling that uses realized prices at every hour. The agent choosing actions before gate closure failed to identify the price levels where a volume transfer would affect fills and payoff. Aggregate auction-price accuracy and a signed hourly spread did not resolve that choice in either test.
