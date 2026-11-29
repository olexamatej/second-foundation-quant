# Independent Round 2 trading result

**Keep the current trading policy.** On 107 fresh delivery days the frozen combined model lost €4,110/day at incremental RT impact K = 0.02, while the actual team earned €615/day. The paired deficit was €4,725/day (t = −0.64). Removing its best five relative days widened the deficit to €11,732/day. The backtest established no improvement over the current book. [Canonical candidate](../../runs/summary/20261129T032003Z_dev_grid_extension_absolute_settlement_0_02_bd0839.json) · [Actual receipt reference](../../runs/summary/20261129T031953Z_dev_grid_trading_incumbent_receipts_4b73f1.json)

The 500-day timeline contained 262 days of initial screening, 131 days of confirmation and production-component comparisons, and 107 subsequent delivery days from 2026-08-28 through 2026-12-12. We chose one primary candidate before downloading those final outcomes. It uses the new auction forecast, the frozen paired-error execution rule and production’s absolute settlement forecast. Mature data update the models as new gates arrive. All earlier forecasts and the prior comparison’s orders and daily PnL reproduced. All 107 new days passed both receipt parity and the pinned production-book audit. [Run record and provenance](extension.json) · [Day-level audit](extension_audit.csv)

## Out-of-sample PnL

Amounts are mean EUR per day. The pinned production selector is a constant code version replayed through time; actual receipts reflect the team’s real orders and revisions. The all-new strategy is the secondary comparator. All four scenarios use the same submitted-book decisions.

| Incremental RT K | Frozen combined | Actual team | Pinned producer | All-new | Combined minus actual | Paired t | Difference after dropping top five | Positive / negative months |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.0 | -1,425 | 615 | 507 | 2,062 | -2,040 | -0.28 | -9,492 | 3 / 2 |
| 0.0087 | -2,593 | 615 | 522 | 1,827 | -3,208 | -0.44 | -10,466 | 3 / 2 |
| 0.02 | -4,110 | 615 | 541 | 1,522 | -4,725 | -0.64 | -11,732 | 2 / 3 |
| 0.028 | -5,184 | 615 | 555 | 1,306 | -5,799 | -0.77 | -12,628 | 1 / 4 |

At the middle K the combined model beat actual receipts by €765/day across the 87 days at 60 MW, then trailed by €28,608/day across the 20 days at 180 MW. These are consecutive market phases with different participants and market conditions. The split describes where the loss occurred. The combined model's maximum drawdown was €1.61 million and its annualized daily-PnL Sharpe was −1.02. The all-new model earned €1,522/day, €907 above the team, with a paired t of only 0.22. None of these trading results meets the promotion criteria.

## Reusable components

The all-new day-ahead forecast had MAE **€5.60/MWh** on these 107 days, compared with **€13.94/MWh** for the pinned producer (paired absolute-error difference 8.34 EUR/MWh). The underlying auction model re-clears two already released curves using the change in forecast demand net of solar and wind. Inserting this forecast into the pinned order ladder had reduced trading profit on the prior window. Keep it available as a forecast and diagnostic input. Trading requires a decision about the spread and which orders will fill. [New DA run](../../runs/summary/20261129T031953Z_dev_grid_extension_da_be3886.json) · [Pinned DA run](../../runs/summary/20261129T031953Z_dev_grid_extension_da_5d6f31.json) · [Reverse transfer](TRANSFER.md)

## Reproduction

Use the private VM data directories `data/market_index/grid-r2-study-20260828` (original frozen study), `data/market_index/grid-r2-combined-20261213/{official,feeds}` (500-day inputs), and `data/market_index/grid-r2-forward-20261213` (forward forecasts and results). The original historical training archive and exact pinned source are described in [the transfer report](TRANSFER.md). Run the official harness comparisons with `python -m research.grid_model.extension_eval eval` on the VM. The [standalone inference command](hybrid_predict.py) reconstructs the production settlement component and emits a book with a contribution breakdown for each product.

The offline CLI rebuilt all 500 gates from the pinned source and original issue-time inputs in 79.9 seconds on the VM. Its final decision on 2026-12-12 reproduced the independent production forecast exactly and generated 24 kit-validated orders. For each product it reports the production spread plus the difference between the production and new auction-price forecasts. Their sum reproduces the expected trading spread to floating-point precision. [Standalone gate result](hybrid-gate.json)

From the current code checkout, an archived gate can be reconstructed with the following command after setting `official` and `feeds` to the two combined input directories, `original` and `forward` to the archived study directories, and `archive` to the original pre-Round-2 training archive. The pinned commit must exist in the Git object database. The comparison forecast file is consulted only after the CLI finishes predicting.

```sh
PYTHONPATH=.:kit OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m research.grid_model.hybrid_predict \
  --replay-day 2026-12-12 --frozen "$original/frozen.json" --panel "$forward/panel.parquet" \
  --official "$official" --feeds "$feeds" --archive "$archive" --pinned-repo . \
  --production-forecasts "$forward/absolute_production_forecasts.parquet" --output hybrid-gate.json
```
