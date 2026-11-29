# Round 2 auction replay

On 131 later days the frozen portfolio earned €225,472 at incremental RT impact K = 0.02. The team earned €743,846 on the same dates. The €518,374 shortfall corresponds to €3,957 per day. The paired Newey–West t statistic was −1.26. This run fails the improvement gate. [Frozen portfolio](../../runs/summary/20261129T025538Z_dev_grid_trading_paired_error_0_02_16ad00.json) · [Team receipts](../../runs/summary/20261129T025536Z_dev_grid_trading_incumbent_receipts_c98f24.json)

All 393 delivery days and 9,432 products passed the original-book clearing-price and fill audit. We used 178 archived team books, fetched all orders on 210 further days, and verified the five days with no submitted orders. A replacement removes the original participant's limit orders from the published curves and inserts the alternative before clearing. The simulation keeps the realized settlement at K = 0. At positive K, settlement moves by −K times the change in signed team MWh; this is an assumption about additional balancing-price impact beyond the exact day-ahead re-clear. The actual team baseline is its receipt PnL under the orders it placed. All days had a 60 MW limit. [Day-by-day audit](trading_audit.csv) · [Scorer](trading.py)

## Frozen orders on the 131 confirmation days

| Incremental RT impact K in €/MWh per MW | Frozen EUR/day | Team EUR/day | Paired difference EUR/day | Paired t | Difference after dropping best five EUR/day | Positive / negative months |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 2,021 | 5,678 | −3,657 | −1.16 | −7,075 | 2 / 3 |
| 0.0087 | 1,891 | 5,678 | −3,787 | −1.20 | −7,201 | 2 / 3 |
| 0.0200 | 1,721 | 5,678 | −3,957 | −1.26 | −7,365 | 2 / 3 |
| 0.0280 | 1,601 | 5,678 | −4,077 | −1.30 | −7,481 | 2 / 3 |

On the first 262 days, the same frozen book scored €308/day at K = 0.02 against the team's €1,437/day. On the later 131 days its limit and sizing rule did better than buying or selling the full cap in the forecast spread direction, by €3,555/day. The paired t of 0.86 did not clear the gate. Better absolute day-ahead and settlement forecasts did not establish an improvement in trading PnL. [Paired execution and receipt comparisons](trading.json)

## Solar displacement

With controls for expected load, wind, nuclear and other thermal availability and the selected mature market inputs, adding the solar forecast improved later-day MAE for higher-priced eligible offers by 1,246 MW at the 20 EUR/MWh boundary (paired t = 12.70). The improvement was between 1,245 and 1,249 MW across boundaries of 15, 20 and 25 EUR/MWh. Forecasts that added 1 MW of solar while holding other inputs and fitted coefficients fixed displaced about 0.81 MW of eligible supply in daylight hours that still required fossil-priced supply after the change. The model has a discontinuity at zero residual load. Two hours crossed that boundary at the central threshold; the conditional 0.81 estimate excludes them. The target counts gross offers through the marginal price and contains participant bids. Fuel-specific burn and plant dispatch are unobserved. [Three controlled experiments and interventions](solar_displacement.json)

## Gate replay

Starting from the original 2026-08-27 opening brief, matured history and D−2/D−7 public curves reproduced all nine recorded forecasts exactly. Model components sum to their predictions within 2.1 × 10⁻¹². The example generated 13 organizer-kit-validated orders in about 0.23 seconds on the VM for the prediction step. This CLI produces an offline book. [Gate example with attribution](gate-example.json) · [Inference CLI](predict.py)

## Where the trading gap came from

Across all 3,144 confirmation hours the model got the sign of settlement minus auction right 49.30% of the time. Its spread forecast had correlation 0.045 with the realized spread and MAE €46.18/MWh. Settlement MAE was €46.94/MWh. The candidate carried a nonzero net position in 21.3% of hours, versus 66.6% for the team, and averaged 269 versus 836 absolute MWh/day. At the observed spreads, different positions accounted for €468,686 of the €518,374 gap. Re-clearing changed the difference by a further €10,370 and the K = 0.02 incremental settlement adjustment by €39,318. The PnL decomposition closes to rounding. [Diagnostic](diagnosis.json) · [Canonical run](../../runs/summary/20261129T030156Z_dev_grid_trading_paired_error_diagnosis_5c340b.json)
