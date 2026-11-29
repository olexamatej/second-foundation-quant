# Predicting the fills and payoff of a capacity-neutral move

## Pre-registered comparison

The previous learner rarely moved volume on the latest price ladders and never changed a net fill over its 15 reserved days. This study forecasts the change in executed MWh for each permitted move directly from the submitted limits. It pairs this prediction with settlement conditional on where the move fills. The reference is the team's actual book each day. We use all 280 settled Round 3 delivery dates through August 29, 2027. The 263 dates through August 12 have already been studied. The 17 dates August 13–29 inclusive are reserved for the forward decision, frozen while the August 30 delivery was open.

Use each fully matured 180 MW day's paired same-hour errors in the clean auction and settlement forecasts to simulate today's prices. Include only D−2 and earlier days whose entire delivery has finished before the gate. Cross the original and modified quotes against each simulated auction price and estimate the signed change in net fill. For each scenario calculate the resulting change in exposure times settlement minus auction, less K times the exposure change times the full resulting signed position, as the settlement adjustment applies to every resulting MWh. K is fixed at 0.02 when choosing actions. Preserve the within-scenario association between fill and spread. Use the same four fixed side-capacity transfers as the preceding study, roughly one average tranche moved among the side's existing quote levels. Choose the highest positive estimated incremental EUR or keep the native book. Do not tune a cutoff. Historical price errors approximate uncertainty in the price-taking forecast. Exact replay on the released curves charges the actual modeled change in day-ahead clearing price and the incremental settlement impact.

Keep only on a dev gate pass. Use paired daily differences from the native receipts, all four impact levels and trims of the five best and worst days. Examine signed fill error versus zero and predicted versus realized payoff conditional on incremental execution. Report the number of days at the frozen cutoff, native receipt parity, the number of changed hourly fills, and the contribution of each stage. The full sample is descriptive and fresh data control the decision. The existing live promotion criteria apply.

Two controls were specified before scoring. First, retain today's clean spread scenarios but cross the orders at the historical same-hour auction prices themselves. This removes today's auction estimate from fill localization. Second, retain the clean auction crossings but value the average extra fill at the unconditional scenario-average spread, keeping the impact calculation fixed. Comparing the joint forecast with each control isolates the crossing forecast and the fill–spread dependence, respectively.

## Forward replay

The original books quoted ten limits on each side and used 179.995 MW per side in all 408 products. All receipts paired. At K = 0.02 the joint forecast chose a transfer in 383 hours and changed the net fill in 226. It forecast 1,917.10 MWh of absolute net-fill change across those hours and realized 1,923.74 MWh. Across all four available moves the joint forecast's mean absolute signed fill error was 1.14 MWh, compared with 2.77 MWh for crossings at unadjusted historical DA prices and 2.57 MWh for predicting zero. The paired daily fill-error gate versus zero passed at t = 8.28. [Forecast diagnostic](tranche_forecast_diag.json)

Against the as-played book, the joint forecast gained €161.02/day (t = 0.36). Pairing the fill and spread in each scenario gained €776.48/day versus valuing the average fill at an unconditional spread (t = 2.34). Replacing the clean auction crossings with historical prices while retaining current spread scenarios earned €362.94/day versus production. The joint model trailed this control by €201.91/day (t = −0.29). All PnL comparisons use K = 0.02. [Forward policy runs](tranche_forecast_new.json)

| Actual selected transfer | Hours | Predicted gain in EUR | Realized gain in EUR |
|---|---:|---:|---:|
| Buys toward more aggressive prices | 84 | +1,136 | +4,893 |
| Buys toward more passive prices | 85 | +3,691 | −5,297 |
| Sells toward more aggressive prices | 125 | +4,282 | −938 |
| Sells toward more passive prices | 89 | +1,240 | +4,079 |

The table sums the saved hourly artifact for run 20261129T043608Z_dev_grid_actual_books_tranche_forecast_9fd9aa by action ID. The model predicted €10,349 and realized €2,737 above production. Positions valued at the original spread gained €3,085. Day-ahead re-clearing cost €80 and incremental settlement impact cost €268. The largest wrong call was reducing buy aggressiveness.

Among the 247 hours with a profitable fill-changing move in hindsight, the model assigned a nonpositive payoff to the best move in 106 hours. The gap between the selected and best move in these hours totaled €84,847. In another eight hours it gave the best move positive value but chose another action, leaving €994. No missed best move in these groups had zero predicted incremental fill. The best hourly move or hold with realized outcomes would have earned €88,579 over the 17 days. This measures opportunity within the registered action set only. [Opportunity attribution](tranche_forecast_diag.json)

## Decision on all settled dates at registration

All 280 Round 3 days, November 23, 2026 through August 29, 2027, cleared the coverage audit. At K = 0.02 the joint order policy lost €102.57/day to the actual book (paired t = −0.92), with four positive and six negative calendar months. Equalizing historical conditional spreads to their unconditional average cost another €144.19/day (paired t = 2.37 in favor of conditioning). The historical crossing control gained €83.26/day versus the original book (t = 1.17). Neither policy passed the PnL gate against the original book. The 17 fresh days are included in the full 280. [Full-window runs](tranche_forecast_all.json)

| Joint policy, EUR/day above production | All 280 days | Fresh 17 days |
|---|---:|---:|
| K = 0.0087 | −100.64 | +169.94 |
| K = 0.02 | −102.57 | +161.02 |
| K = 0.028 | −103.93 | +154.71 |
| K = 0.02, remove five best paired days | −198.0 | −616.4 |
| K = 0.02, remove five worst paired days | +62.4 | +994.1 |
| K = 0.02, remove both tails | −31.7 | +256.5 |

Keep the native orders. The clean auction forecast improves incremental fill accuracy on the fresh window. Preserving the dependence between fill and settlement improves on the unconditional payoff control in both comparisons. The remaining error in choosing profitable exposure points to the conditional settlement model.
