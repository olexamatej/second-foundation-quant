# Holiday load adjustment PnL replay

Freeze the five dates from the retrospective load benchmark before scoring PnL: 2026-04-03, 2026-04-06, 2026-05-01, 2026-05-15 and 2026-11-17. Apply its exact −334.5436 MW correction to the pinned production demand estimate. Propagate the change through the pinned structural spread sensitivity while retaining the production auction-price center, order ladder and original gate limits. The control uses the same pinned forecast and ladder with the flag off.

Admit dates only when the official accepted book reproduces published receipts and the control reproduces the pinned selector book. Re-clear the replacement book on the recorded auction curve after removing the official team orders. Stress incremental settlement self-impact at 0.0087, 0.02 and 0.028 EUR/MWh per MW. Use 0.02 as the primary scenario. Report daily paired PnL, paired t, cap, coverage, month signs and the result without the best day.

Keep the correction in shadow only if the primary dev gate passes, it gains at all three impact settings, and the gain stays positive without the best day. Otherwise retire the tested PnL path. This sample cannot support a live change because the dates were selected using the load outcomes and the five-day sample cannot survive the mandatory top-five exclusion.

## Result

The replay admitted all five dates and all 120 delivery hours. The original books reproduced the observed auction and fill receipts, and the unadjusted forecast reproduced the pinned ladder. All five days had 60 MW caps on each side. The pinned selector was `e8c7c4e6`.

| Incremental settlement K (EUR/MWh per MW) | Control PnL | Corrected PnL | Total paired gain | Paired t | Gain without best day |
|---:|---:|---:|---:|---:|---:|
| 0.0087 | €64,827.90 | €67,626.30 | +€2,798.40 | 0.09 | −€14,346.71 |
| 0.02 | €64,860.94 | €67,318.24 | +€2,457.30 | 0.08 | −€14,582.00 |
| 0.028 | €64,884.33 | €67,100.13 | +€2,215.81 | 0.07 | −€14,748.57 |

At the primary K of 0.02, the daily deltas were +€17,039.29 on Apr 3, +€3,027.68 on Apr 6, +€3,572.31 on May 1, −€20,812.61 on May 15, and −€369.38 on Nov 17. April gained, while May and November lost. The gate failed at all three K values. Retire the tested trading path and retain the five dates as a load-forecast diagnostic.

Evidence: [K = 0.0087](../../runs/summary/20261129T035508Z_dev_grid_thermal_demand_pinned_ladder_demand_d9221f.json), [K = 0.02](../../runs/summary/20261129T035509Z_dev_grid_thermal_demand_pinned_ladder_demand_a8efe4.json), [K = 0.028](../../runs/summary/20261129T035509Z_dev_grid_thermal_demand_pinned_ladder_demand_5afefb.json).
