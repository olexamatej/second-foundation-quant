# Sizing orders from the clean forecasts

## Registered rule

Use the team's actual submitted book as the baseline. Retain each order's limit and side. Project today's auction and settlement jointly using the clean forecasts and the paired forecast errors for the same UTC product hour on mature 180 MW days. A historical day can enter after its complete delivery has ended by the gate and it is D−2 or older. Among scenarios where this order would clear, count those where its side earns a positive settlement-minus-auction spread; count ties as half a win. Estimate the probability as (wins + 0.5)/(fills + 1), the Jeffreys binomial estimate. Multiply the original MW by twice that probability, so even odds or no filling scenarios retain the original size. Scale down orders proportionally when the gate's per-product side capacity binds and respect executable quantity precision. No thresholds are selected on outcomes.

Compare against the original receipts, using the actual released clearing curve for changed orders, under incremental RT impact K of 0, 0.0087, 0.02 and 0.028. The 208 previously examined days from November 23, 2026 through June 18, 2027 are development evidence. At registration the open delivery was July 6. Reserve every one of the 17 subsequent settled days, June 19 through July 5 inclusive, for a distinct forward result. Report all dates, the effect of trimming the five largest and smallest paired differences, and actual exposure changes. Apply the existing shipping requirements before any production change.

Before scoring, freeze a second sizing rule for a direct economic comparison. Use exactly the same filling scenarios and limits. Replace the win count with signed margin in EUR/MWh, using size factor 1 + sum(margin)/(sum(abs(margin)) + mean(abs(margin))). One neutral observation of average absolute magnitude provides the same shrinkage toward one as in the probability rule. Zero or empty denominator leaves size unchanged. This assigns greater weight to a large gain or loss. Compare against the unmodified book and against probability sizing. Treat the two related tests as one family when interpreting a possible win.

The new archive contains 120 two-sided product hours on five of the 17 days. Report the price-sizing differences on those days separately because the prior spread study had no two-sided product hours in its forward window. This subgroup is descriptive.

## Decision

Keep the submitted sizes. At incremental settlement impact K = 0.02 both sizing overlays gained on the 208 previously studied days and lost on the 17 reserved days. The average original book earned 21,564 EUR/day on the reserved dates; probability sizing earned 18,867 and payoff sizing earned 19,079. The reserved-period paired t statistics were −2.85 and −2.57. Both rules lost at all four impact assumptions and in both calendar months represented. [Forward runs](price_sizing_new.json) · [All 225 settled days](price_sizing_all.json)

| Difference versus original order sizes, EUR/day | Initial 208 days | Reserved 17 days | Reserved, trim best and worst 5 | All 225 days |
|---|---:|---:|---:|---:|
| Probability of profit conditional on filling | +579 | −2,698 | −1,460 | +331 |
| Payoff weighted by gain and loss magnitude | +655 | −2,486 | −1,446 | +418 |

All 5,400 product hours on the 225 days passed receipt parity, with the original and each counterfactual using the same market curves. Across all dates both variants won six calendar months and lost three; their full-period paired t statistics were 1.03 and 1.18. On the five newly captured two-sided trading days the respective differences averaged −3,614 and −2,396 EUR/day; on the other 12, −2,316 and −2,523.

The more favorable payoff-sizing variant changed 4,221 of 4,982 order sizes and altered filled MWh in 367 of 408 new product hours. The fill direction never needed to change for this outcome. Hours where it reduced absolute filled MWh accounted for −42,349 EUR of the PnL change; hours where it increased absolute filled MWh gained 93 EUR. Total gross fills fell by 535 MWh. Re-clearing and incremental settlement impact together improved its relative outcome by about 784 EUR, insufficient to offset −43,041 EUR from the changed positions at the native spread. [Payoff attribution](size_payoff_attribution.json) · [Probability attribution](size_prob_attribution.json)
