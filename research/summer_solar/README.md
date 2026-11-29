# Summer solar calibration for 2028

## Pre-registration

Use April–September UTC delivery dates, matching the preceding summer study.
Screen on the live 2025 and 2026 summers. Confirm the best eligible singleton
on all of summer 2027 and on July–September separately. Use the 2023 and 2024
archive for sign checks. Fit each day from scratch on the latest 45 calendar
days of the same data source ending D−2. Outside April–September use the
four-provider mean. Measure paired daily hourly solar MAE in MW.

| Input | Gate availability |
| --- | --- |
| UTC delivery hour and month | Known at the gate |
| Four solar forecasts and installed solar MW | Archived gate outlook or official released copy of the round's gate outlook |
| Realized solar MW | Released after delivery. Fit through D−2 and use the current day only when scoring |

Three pre-registered mechanics, each expected to deliver a positive daily
MAE reduction in sunny hours large enough to clear the dev gate:

- Winsorize provider extremes to the second and third ordered forecasts. This
  limits the influence of an isolated bad weather forecast.
- Weight providers by recent daylight absolute error in similar forecast
  capacity-factor bins. Shrink the conditional losses toward pooled daylight
  losses and include a 1% installed-capacity error floor in the inverse weights.
- Quantile-calibrate the ensemble by adding the median of recent normalized
  residuals in three daylight capacity-factor bins. Shrink each median with
  96 equivalent zero-correction observations.

Rank singletons by paired mean gain on the development summers, among
positive-bootstrap variants above the harness t threshold. Confirm the highest
eligible singleton using gated evals. Retain it for trading research only if
2027 all-summer passes, July–September has positive mean paired gain, and
the combined archive sign is nonnegative. A candidate only changes the live
trading strategy after separately meeting the repository PnL gate with
released curves, the 60 and 180 MW phases, all three self-impact values,
the ex-top-five check, and monthly signs.

The prior summer solar anomaly leg pursued PnL directly using a rolling
departure from the auction's solar outlook. This experiment targets signed
errors in the physical solar forecast, using a forecast metric as a screen.
[Prior summer solar study](../t_summer_solar/README.md)

## Pre-registration for price impact

Translate the reliability-weighted forecast's departure from the four-provider
mean into a change to the accepted book's existing limit prices. Use the
archive physical coefficient (−0.0195 EUR/MWh per additional solar MW) and
cap the resulting price change at ±12 EUR/MWh. Preserve side and volume and
bound prices by the original round's exchange limits. Evaluate the same
shift using realized solar as a hindsight sensitivity check on this
price-shift mechanism. A hindsight result is a diagnostic because it uses
the physical coefficient and collar rather than optimizing each order.

Use only summer days with a matching official opening, book and released
curve, and require replay to reproduce the accepted book's DA price and
each order's fill. The scope is an increment to the book actually submitted
on each historical day. Require positive mean increment at all three K
values, t ≥ 2.5 at K = 0.02 on 2027, positive 2027 ex-top-five, and positive
late-2027 and 60 MW means before investing in a replay against the current
selector. Report positive and negative months for each cap. Do the archive
PnL sign check and replay against the current selector before any live
change.

## Generation forecast results

Positive Δ is a reduction in mean daily solar forecast MAE. All full summers
have 183 scored days. These are UTC market delivery dates, including the
April and September shoulders.

| Delivery window | Mean MAE → weighted MAE (MW) | Δ (MW) | Paired t | Evidence |
| --- | ---: | ---: | ---: | --- |
| 2023 archive | 728.20 → 728.62 | −0.41 | −0.65 | [Run](../../runs/summary/20261129T054613Z_dev_summer_solar_699bcc.json) |
| 2024 archive | 886.70 → 885.80 | +0.91 | 0.76 | [Run](../../runs/summary/20261129T054613Z_dev_summer_solar_f0a93f.json) |
| 2025 live | 1,106.58 → 1,103.28 | +3.29 | 1.90 | [Run](../../runs/summary/20261129T054614Z_dev_summer_solar_052ad7.json) |
| 2026 live | 1,266.21 → 1,259.67 | +6.54 | 2.68 | [Run](../../runs/summary/20261129T054614Z_dev_summer_solar_19065f.json) |
| 2027 live | 1,450.59 → 1,447.18 | +3.42 | 1.97 | [Run](../../runs/summary/20261129T054614Z_dev_summer_solar_c2cd50.json) |
| July–September 2027 | 1,432.83 → 1,427.96 | +4.87 | 1.61 | [Run](../../runs/summary/20261129T054615Z_dev_summer_solar_f3f3fa.json) |

The reliability ensemble passed the forecast gate on the 2025–26 screen and
2027 confirmation. July–September gained on average and missed the harness
t requirement of 1.66. The combined archive gained 0.25 MW/day. The
all-off check was identical. [Development](../../runs/summary/20261129T054612Z_dev_summer_solar_e0f8ac.json)
· [Archive](../../runs/summary/20261129T054613Z_dev_summer_solar_52acf0.json)
· [Parity](../../runs/summary/20261129T054612Z_dev_summer_solar_803696.json)

Winsorization and median bias calibration increased error on the development
summers. The combined ablation also increased error.
[Winsorization](../../runs/summary/20261129T054241Z_dev_summer_solar_f2c4d0.json)
· [Median calibration](../../runs/summary/20261129T054242Z_dev_summer_solar_c90697.json)
· [Combined](../../runs/summary/20261129T054242Z_dev_summer_solar_c77791.json)

Any newly settled 2028 days are a separate forward forecast check. Freeze the
2025–26 winning settings and use all complete April–September dates available
by the stated UTC cutoff. Treat an incomplete season as forward evidence only.

## Pre-registration for intraday shape

Test a single alternative to inverse-MAE weighting. Fit a ridge correction
for the normalized solar ensemble error from the four provider deviations,
the common forecast level and within-day curvature, and the hour's gap from
the forecast daily peak. The latter two features distinguish a sustained
weather signal from unusually sharp hour-to-hour shape. Use the same 45-day
D−2 history and three daylight bins, clip individual training residuals at
±0.25 of installed capacity, and use a fixed ridge penalty equal to 96
standardized observations. The full daily solar outlook is known at the gate.

The development gate must pass against the provider mean and the paired
MAE gain must exceed the inverse-MAE gain on the same 2025–26 days. If it
does, score the fixed recipe on the 2027 and fresh 2028 dates and replay its
price shift under the same PnL requirements. Otherwise stop this recipe
at the development screen. The only calibration baseline is the four-provider
mean, and the comparison to inverse-MAE checks whether the new structure
adds value over the earlier result.

## Reliability-weighted price shift

The accepted book, released curves, official clearing price and individual
order fills matched on all 428 eligible delivery dates with cached evidence.
The 60 MW panel covers July 31–September 30, 2025 and April–September 2026.
The 180 MW panel covers April–September 2027. These are the books actually
submitted on those dates.

| Window | K = 0.0087 | K = 0.02 | K = 0.028 | t at K = 0.02 | Ex-best-five at K = 0.02 | Months + / − |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 60 MW | [−€32/day](../../runs/summary/20261129T054905Z_dev_summer_solar_price_shift_51d62f.json) | [−€32/day](../../runs/summary/20261129T054917Z_dev_summer_solar_price_shift_6a0b0d.json) | [−€33/day](../../runs/summary/20261129T054929Z_dev_summer_solar_price_shift_08d604.json) | −0.51 | −€118/day | 4 / 5 |
| 180 MW | [−€128/day](../../runs/summary/20261129T054943Z_dev_summer_solar_price_shift_9e90d3.json) | [−€131/day](../../runs/summary/20261129T054957Z_dev_summer_solar_price_shift_b51edd.json) | [−€133/day](../../runs/summary/20261129T055011Z_dev_summer_solar_price_shift_711a4a.json) | −0.75 | −€293/day | 3 / 3 |
| 180 MW July–September | [−€279/day](../../runs/summary/20261129T055021Z_dev_summer_solar_price_shift_d26bdb.json) | [−€285/day](../../runs/summary/20261129T055031Z_dev_summer_solar_price_shift_34025f.json) | [−€290/day](../../runs/summary/20261129T055041Z_dev_summer_solar_price_shift_c45faf.json) | −0.84 | −€625/day | 1 / 2 |

Each tradable run was tagged NOISE. At K = 0.02 with hindsight solar the same
mechanism gained €2,583/day at 60 MW, €4,876/day at 180 MW and €9,087/day in
July–September at 180 MW. All months gained in these hindsight comparisons.
This identifies room for better forecasts of signed solar error, especially
at midsummer. [60 MW hindsight](../../runs/summary/20261129T054917Z_dev_summer_solar_price_shift_oracle_dd5519.json)
· [180 MW hindsight](../../runs/summary/20261129T054958Z_dev_summer_solar_price_shift_oracle_4d2c6c.json)
· [Late-summer hindsight](../../runs/summary/20261129T055031Z_dev_summer_solar_price_shift_oracle_dda310.json)

Across April 1–10, 2028, the frozen reliability model increased daily
forecast MAE by 1.38 MW (t = −0.79, NOISE).
[Forward forecast run](../../runs/summary/20261129T054934Z_dev_summer_solar_69a362.json)

## Pre-registration for an order-feasible solar-bias leg

Upstream's C2_12 computes a daylight solar error for each settled day using
08–15 UTC, averages D−4 through D−2, then distributes −12 MW/GW of this bias
by the current DA solar profile relative to its 08–15 UTC peak. Use the
published weights, a 300 MW daylight floor, a ±60 MW collar at 180 MW and
proportional scaling at 60 MW. Restrict activation to April–September.

Reproduce the signal with a feasible opening book. Take the desired
marketable MW from free same-side capacity first, then replace the least
aggressive same-side tranches to stay inside gross volume limits. If the
order count is full, combine the two least aggressive remaining tranches
at the less aggressive limit to free a slot. Use the original order's own
exchange price bounds for the marketable leg. Preserve the original
opposite-side orders. The rule uses submitted volume and order count at the
gate. Apply the same three K values and economic checks as the price shifts.
This is a test of the deployable execution translation.
[Upstream solar-bias study](../s_c2_reclear/README.md)

For the required archive sign, use July 2023 through December 2024 at the
repository's primary K = 0.02. Apply the same summer-gated bias as a single
marketable order at 180 MW scale on the zero-team curves. Compare against
zero orders, charge K on the filled quantity, and treat this as a sign
check because the archive contains no incumbent team book.

## Intraday shape results

The ridge reduced daily forecast MAE by 40.50 MW in development (t = 2.26,
PASS), 36.09 MW in 2027 (t = 1.45, NOISE) and 45.45 MW during July–September
2027 (t = 1.22, NOISE). It increased MAE by 203.44 MW on April 1–10, 2028
(t = −1.47, NOISE). [Development](../../runs/summary/20261129T055013Z_dev_summer_solar_c7fdab.json)
· [2027](../../runs/summary/20261129T055250Z_dev_summer_solar_ac2e42.json)
· [Late 2027](../../runs/summary/20261129T055250Z_dev_summer_solar_051d5c.json)
· [April 2028](../../runs/summary/20261129T055247Z_dev_summer_solar_d11c83.json)

| Window | K = 0.0087 | K = 0.02 | K = 0.028 | t at K = 0.02 | Ex-best-five at K = 0.02 | Months + / − |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 60 MW | [€373/day](../../runs/summary/20261129T055144Z_dev_summer_solar_price_shift_shape_c845e8.json) | [€366/day](../../runs/summary/20261129T055156Z_dev_summer_solar_price_shift_shape_ae2218.json) | [€361/day](../../runs/summary/20261129T055157Z_dev_summer_solar_price_shift_shape_781d55.json) | 1.74 | €106/day | 6 / 3 |
| 180 MW | [−€164/day](../../runs/summary/20261129T055209Z_dev_summer_solar_price_shift_shape_32b4bf.json) | [−€208/day](../../runs/summary/20261129T055223Z_dev_summer_solar_price_shift_shape_4f6323.json) | [−€238/day](../../runs/summary/20261129T055224Z_dev_summer_solar_price_shift_shape_24e965.json) | −0.37 | −€1,026/day | 2 / 4 |
| 180 MW July–September | [−€267/day](../../runs/summary/20261129T055233Z_dev_summer_solar_price_shift_shape_526400.json) | [−€358/day](../../runs/summary/20261129T055242Z_dev_summer_solar_price_shift_shape_9f922f.json) | [−€422/day](../../runs/summary/20261129T055243Z_dev_summer_solar_price_shift_shape_9c8a58.json) | −0.32 | −€2,041/day | 1 / 2 |

KILL for use in the summer booking strategy. The forecast and lower-cap
execution gains failed to transfer to the target cap and newest deliveries.

## Pre-registration for the bias and anomaly combination

Use the already published C2S8 recipe as one additional fixed candidate.
Combine the bias MW with S8's negative departure from the previous 21
calendar days of same-hour DA solar. Use at least seven previous forecasts,
activate S8 where their 90th percentile exceeds 1 GW, and retain the
published ±50 MW S8 and ±100 MW combined bounds at 180 MW. Supply and
price construction use the same legal book transformation as the bias-only
candidate. Require the same archive sign and PnL gates, and inspect the
separate fresh 2028 re-clear against the accepted contemporary books.
[Upstream combination](../s_c2_reclear/README.md)

## Reproduction

Use the VM evaluator and its shared ledger. Run these modules from the
repository or a VM-side source snapshot with the repository environment.

```sh
python -m research.summer_solar.evaluate --archive "$ARCHIVE_ROOT" --database "$MARKET_DB" --runs-dir "$VM_RUNS"
python -m research.summer_solar.evaluate --archive "$ARCHIVE_ROOT" --database "$MARKET_DB" --runs-dir "$VM_RUNS" --flag shape
python -m research.summer_solar.replay --captures "$CAPTURE_ROOT" --database "$MARKET_DB" --runs-dir "$VM_RUNS" --flag bias
python -m research.summer_solar.replay --captures "$CAPTURE_ROOT" --database "$MARKET_DB" --runs-dir "$VM_RUNS" --flag bias_combo
python -m research.summer_solar.archive_bias --archive "$ARCHIVE_ROOT" --runs-dir "$VM_RUNS" --anomaly
```

The archive root contains the downloaded archive directory. The database
is the read-only live SQLite index. The capture root contains official
opening and settlement snapshots with matching released curve and receipt
files, using the existing Grid Model capture format. To run a frozen 2028
window on either live module, use `--fresh-stop YYYY-MM-DD` with an
exclusive UTC cutoff.

The first forward replay is pinned to April 1–20, 2028. Extend both frozen
legs through May 11, the latest fully settled UTC delivery date when
checked. Use the same receipts, gates, prices, and order construction.
The first window is a subset of the extension, so treat the two estimates
as overlapping evidence.

## Order-feasible bias and anomaly results

Both configurations preserve official per-side opening MW and count limits.
Fill and DA parity anchored the replay to accepted native books on each
date. The archive sign uses a standalone marketable order on zero-team
curves, at K = 0.02.

| Configuration and window | Δ at K = 0.0087 | Δ at K = 0.02 | Δ at K = 0.028 | t at K = 0.02 | Ex-best-five at K = 0.02 | Months + / − |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Bias only, 60 MW | €274/day | [€282/day](../../runs/summary/20261129T055403Z_dev_summer_solar_feasible_bias_d1b8d1.json) | €288/day | 1.33 | €5/day | 6 / 3 |
| Bias only, 180 MW 2027 | €2,348/day | [€2,288/day](../../runs/summary/20261129T055430Z_dev_summer_solar_feasible_bias_59043f.json) | €2,245/day | 2.03 | €751/day | 5 / 1 |
| Bias only, July–September 2027 | €1,917/day | [€1,891/day](../../runs/summary/20261129T055450Z_dev_summer_solar_feasible_bias_7ed9da.json) | €1,872/day | 1.43 | −€264/day | 3 / 0 |
| Bias plus anomaly, 60 MW | €634/day | [€639/day](../../runs/summary/20261129T055829Z_dev_summer_solar_feasible_bias_anomaly_27cc23.json) | €642/day | 2.72 | €340/day | 7 / 2 |
| Bias plus anomaly, 180 MW 2027 | €3,107/day | [€3,013/day](../../runs/summary/20261129T055857Z_dev_summer_solar_feasible_bias_anomaly_a5de1a.json) | €2,947/day | 2.33 | €1,432/day | 4 / 2 |
| Bias plus anomaly, July–September 2027 | €1,103/day | [€1,044/day](../../runs/summary/20261129T055918Z_dev_summer_solar_feasible_bias_anomaly_f0f8ce.json) | €1,002/day | 0.64 | −€1,457/day | 1 / 2 |
| Bias only, April 1–20 2028 | €2,947/day | [€2,992/day](../../runs/summary/20261129T055801Z_dev_summer_solar_feasible_bias_0ce8ea.json) | €3,024/day | 1.75 | −€940/day | 1 / 0 |
| Bias plus anomaly, April 1–20 2028 | €3,200/day | [€3,200/day](../../runs/summary/20261129T055801Z_dev_summer_solar_feasible_bias_anomaly_58d03d.json) | €3,199/day | 1.93 | −€1,344/day | 1 / 0 |

Over 275 scored summer archive dates from the standard trading window,
the bias-only leg returned +€721/day and the combination returned
+€1,448/day. These compare with an empty archive book.
[Bias archive sign](../../runs/summary/20261129T055353Z_dev_summer_solar_archive_bias_e210ec.json)
· [Combined archive sign](../../runs/summary/20261129T055714Z_dev_summer_solar_archive_bias_anomaly_1580d9.json)

### Latest settled comparison

The 41 receipt-verified 180 MW days from April 1 through May 11, 2028 were
available for the frozen extension. Both arms gained in April and lost over
May 1–11. Both failed the dev gate at all three K values.

| Configuration | Δ at K = 0.0087 | Δ at K = 0.02 | Δ at K = 0.028 | t at K = 0.02 | Ex-best-five at K = 0.02 | Months + / − |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Bias only | [€2,006/day](../../runs/summary/20261129T060041Z_dev_summer_solar_feasible_bias_953300.json) | [€2,010/day](../../runs/summary/20261129T060046Z_dev_summer_solar_feasible_bias_3f1713.json) | [€2,012/day](../../runs/summary/20261129T060046Z_dev_summer_solar_feasible_bias_443a2d.json) | 1.05 | −€1,173/day | 1 / 1 |
| Bias plus anomaly | [€2,687/day](../../runs/summary/20261129T060041Z_dev_summer_solar_feasible_bias_anomaly_5ec233.json) | [€2,655/day](../../runs/summary/20261129T060046Z_dev_summer_solar_feasible_bias_anomaly_211299.json) | [€2,632/day](../../runs/summary/20261129T060046Z_dev_summer_solar_feasible_bias_anomaly_26dd86.json) | 1.25 | −€979/day | 1 / 1 |

**HOLD both for deployment.** The combination has the largest observed
full-season gain, while the bias alone held up better in July–September
2027. The new delivery window pulls both below the screening threshold
and the required live t of 2.5. Removing the five strongest dates makes
both increments negative at every tested K. These results apply to the
feasible tail-reallocation implementation evaluated here. A netted ladder
implementation would require its own parity and paired replay.
