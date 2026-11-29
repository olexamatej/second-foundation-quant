# Which components lag the production model?

The comparison uses 107 fresh Round 2 delivery days from 2026-08-28 through 2026-12-12. The pinned reconstruction uses selector `e8c7c4e6`, with the same original forecasts and constraints supplied to each model at the gate. All 107 days passed both auction parity checks. [Full replay](extension.json) · [Selector provenance](production_provenance.json)

## Forecast accuracy

Each row compares daily mean absolute errors for the same target and hours. A positive relative error means the new component lagged production. Positive paired t favors production. Raw errors for MW and prices have different units.

| Target | Units | New MAE | Production MAE | Relative error | Paired t | Evidence |
|---|---|---:|---:|---:|---:|---|
| Total thermal availability | MW | 625.29 | 489.42 | +27.8% | +6.06 | [Paired run](../../runs/summary/20261129T032421Z_dev_grid_total_thermal_143b6b.json) |
| Demand | MW | 926.74 | 881.32 | +5.2% | +2.79 | [Paired run](../../runs/summary/20261129T031952Z_dev_grid_extension_demand_mw_8e1b8b.json) |
| Wind | MW | 1,671.52 | 1,657.05 | +0.9% | +0.41 | [Paired run](../../runs/summary/20261129T031952Z_dev_grid_extension_wind_mw_24a931.json) |
| Solar | MW | 889.74 | 897.13 | -0.8% | -0.32 | [Paired run](../../runs/summary/20261129T031952Z_dev_grid_extension_solar_mw_1de224.json) |
| Day-ahead price | EUR/MWh | 5.60 | 13.94 | -59.8% | -18.23 | [Paired run](../../runs/summary/20261129T031953Z_dev_grid_extension_da_5d6f31.json) |
| Settlement price | EUR/MWh | 40.50 | 45.95 | -11.9% | -4.05 | [Paired run](../../runs/summary/20261129T031953Z_dev_grid_extension_settlement_2c27e1.json) |

**Total thermal availability is the largest measured physical weakness.** Summing the estimated nuclear offer and the remaining thermal capacity gave 625 MW error, against 489 MW for the production model that directly corrects announced total capacity. The production selector has no separate output for nuclear offers or non-nuclear availability. Consequently this comparison can identify the aggregate gap but cannot assign it to one plant class. The frozen auction-price path did not select the thermal term, so this forecast gap by itself does not account for the trading loss. [Thermal reconstruction](thermal_compare.json)

**Demand is the second clear gap.** On these dates the opening-ensemble forecast averaged 45 MW more error than the production demand forecast. Production also had lower wind error, but its 14 MW advantage was small relative to day-to-day variation. Solar was close. The new auction and settlement forecasts were better on absolute price error. [Physical and price runs](extension.json) · [Demand explanations](LOAD.md)

## Trading outcome

At incremental settlement impact K = 0.02, the combined book earned −€4,110/day versus +€541/day for the fixed production selector, a paired difference of −€4,651/day (t = −0.63). The all-new book earned +€1,522/day; its gain over the actual team was inconclusive. The combined book led pinned production by €823/day on 87 days at 60 MW, then trailed by €28,463/day on 20 days at 180 MW. The phase split shows where the money was lost. Volume limits and market conditions both changed over time. [Forward results](FORWARD.md)

### Where the 180 MW difference arose

Per 180 MW day, the €28,463 difference against the pinned production selector comprised **€14,788 from different net positions at the observed market spread**, **€2,733 from the day-ahead auction re-clear**, and **€10,943 from the assumed incremental RT impact**. At the observed spreads, hours where only the combined book filled cost €11,077/day; €8,200/day of that occurred at 00:00–05:59 UTC when the pinned policy abstains. Opposing-direction positions cost another €7,178/day. On hours when both books took the same side in different sizes, the combined book gained €2,970/day. These are non-overlapping position buckets except for the overnight subset, and the RT effect is a simulation assumption. [Matched hourly attribution](prod_gap.json)

On the full fresh window the all-new and pinned spread forecasts had sign accuracy of 55.1% and 49.2% respectively. Combining production's absolute settlement forecast with the new auction price brought this to 50.1%. At 180 MW it fell to 46.9%. These frequencies describe forecast direction; the volume and size of gains or losses determine the PnL. [Spread and size diagnostics](prod_gap.json)

### Holding the forecasts or execution policy fixed

The two forecast pairs use the same production absolute settlement forecast. They differ in which day-ahead price they subtract when computing expected spread. Each policy receives identical inputs within a row. All four arms use the same 107-day market and incremental RT K = 0.02. [Matched four-way replay](policy_cross.json)

| Price forecasts | Production order ladder, EUR/day | New order policy, EUR/day | Production ladder on 180 MW days | New policy on 180 MW days |
|---|---:|---:|---:|---:|
| Production auction and settlement | +541 | +448 | −1,675 | −8,188 |
| New auction and production settlement | +364 | −4,110 | −285 | −30,138 |

With the combined forecasts fixed, production’s ladder reduced the loss by €29,853/day on the 20 high-cap days. The combined book averaged 178.3 MWh per active hour there, versus 51.1 for the pinned strategy and 50.4 for the actual team. Changing forecasts while retaining the production ladder cost only €177/day over the full window. The full-window interaction between the forecast pair and order rule was −€4,381/day (paired t = −1.43). The economic concentration warrants keeping production execution; the short high-cap period gives limited precision. [Matched execution effects](policy_cross.json) · [Filled quantities](prod_gap.json)
