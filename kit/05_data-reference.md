# SF Hackathon — data reference

The historical ZIP contains `manifest.json` and monthly Parquet files by
category. Use [download_history](04_client-guide.md#download-historical-data) to
verify and extract it.

## Where to get each dataset

| Data | Python client method | Contents |
| --- | --- | --- |
| Historical ZIP | `get_datasets()` | ZIP URL, checksum, expiry and coverage from the start of round 1. |
| Current brief | `get_round_brief(round_id)` | Delivery products, opening outlook and order constraints. |
| Released hourly data | `get_round_data()` | Latest released outlook, market outcomes, fundamentals and your team's results for selected dates. |
| Solar, wind and load forecasts | `get_forecasts()` | Published provider runs for selected delivery dates. |
| Outage announcements | `get_outage_notices()` | Published revisions of events affecting selected delivery dates. |
| Commodity quotes | `get_commodity_quotes()` | Published quotes for selected maturity dates. |
| Latest commodity curve | `get_commodity_curve("gas")` | One commodity's latest released run across selected maturities. |
| Day-ahead curves | `get_day_ahead_curves()` | Released supply and demand curves for one delivery day. |

## Times, intervals and units

The market uses UTC. Use the brief's `products` and `product_ends` as the start
and end times of the 24 hourly products. The simulated auction gate is 12:00 UTC
on the day before delivery.

| Field | Meaning |
| --- | --- |
| `delivery_utc` | UTC start of a historical delivery/product or brief outlook row. |
| `delivery_day` | UTC calendar date. |
| `gate_utc` / brief `simulated_gate_at` | Simulated information cutoff for that delivery day's auction. |
| `day` in `prices_hourly` | Delivery-day midnight in UTC, used for grouping. |
| `delivery_start`, `delivery_end` | UTC product bounds. The end is exclusive. |
| `create_date_utc`, `published_utc`, `trade_date` | Forecast issue, notice publication and quote timestamps, respectively. |
| `value_date_utc` | Forecast delivery interval start in UTC. |
| Commodity `delivery_date` | Maturity date represented as a UTC-midnight timestamp. |

Power, forecasts, capacities and auction volumes use **MW**. Energy uses
**MWh**. Electricity prices and spreads use **EUR/MWh**, and PnL uses **EUR**.
Gas and coal use **EUR/MWh thermal**. CO2 uses **EUR/tonne**. Hourly fields
derived from quarter-hour power and price values use their average.

## Historical files

In `manifest.json`, `files` contains paths, categories, time columns, coverage,
row counts, sizes and checksums. `categories[category].columns` describes
the Arrow types and units. Read provider names and optional fields from the manifest.

| Category | Rows and contents |
| --- | --- |
| `forecasts` | Solar/wind fleet generation and total inflexible-load forecasts: technology, provider, issue time, delivery start and MW value. Retains all runs issued by each delivery day's own gate. |
| `outlook_15m` | Opening gate outlook per quarter-hour: provider forecasts, installed capacities, announced thermal capacity and expected load. |
| `outlook_hourly` | The same opening outlook averaged over each hourly day-ahead product. |
| `prices_hourly` | Hourly zero-team prices/volumes, opening outlook and realised fundamentals, plus `day`. Unfinished outcomes are null. |
| `prices_15m` | Zero-team prices and volumes for completed quarter-hours, with delivery keys and `gate_utc`. |
| `day_ahead_curves` | Zero-team [supply and demand curves](#day-ahead-curves) by hour and bid price. |
| `base_truth_15m` | Completed quarter-hour renewable generation, inflexible demand and thermal availability. |
| `thermal_notices` | Published outage notice revisions for the historical delivery period. |
| `commodity_quotes` | Quotes published by the history cutoff, including future maturities. |

`outlook_*` and `prices_*` include `delivery_utc`, `delivery_day` and `gate_utc`.
`base_truth_15m` has `delivery_utc` and `delivery_day`. The three detailed feed
categories use the row fields in [Detailed live feeds](#detailed-live-feeds).

Historical settlement is a **zero-team baseline**. Live outcomes include price
impact from teams’ orders.

### Outlook and fundamentals

These outlook names appear in `outlook_15m`, `outlook_hourly`, `prices_hourly`,
the brief's `outlook` and `/data`'s `outlook`. All values below use MW, including
provider columns without an `_mw` suffix.

| Column or family | Meaning |
| --- | --- |
| `solar_<provider>`, `wind_<provider>` | That provider's latest available fleet forecast at the delivery day's gate. Read actual provider names from the columns. |
| `solar_installed_mw`, `wind_installed_mw` | Installed renewable capacity. |
| `thermal_announced_mw` | Thermal capacity expected to be available from announcements known at the gate. |
| `load_<provider>` (default `load_forecaster_1` … `load_forecaster_4`) | That provider's latest expected **inflexible** demand. The `load_` prefix is followed by the provider name, such as `forecaster_1`. |

Realised fundamentals use `solar_mw`, `wind_mw`, `demand_mw` and
`thermal_available_mw`. Renewable values are aggregate generation available before
dispatch and curtailment. `demand_mw` is inflexible demand. Historical `prices_hourly` holds the hourly means
of the quarter-hour values in `base_truth_15m`. Live `realised_fundamentals` uses
the running game's realised outcomes and can differ from the zero-team baseline.

### Day-ahead curves

`day_ahead_curves` has one row per hourly product and distinct bid price, sorted by
`delivery_utc` then `price_eur_mwh`. Both curves are step functions that change only
at those prices, so the rows reproduce them exactly.

| Field | Meaning |
| --- | --- |
| `cumulative_supply_mw` | MW offered at or below the price (rises with price). |
| `cumulative_demand_mw` | MW bid at or above the price (falls with price). |

The auction clears where the curves cross. The first price where
`cumulative_supply_mw >= cumulative_demand_mw` is the clearing price, or, when the
crossing falls on a buyer's step, the highest price below it. The cleared volume
is the smaller of the two curves at the clearing price.

`GET /api/game/day-ahead-curves` includes team orders and releases a day's
curves once its round settles. It defaults to the latest published round's
day if settled, otherwise the preceding day. Use `days[].available` to check
release status. Supply both `delivery_from` (inclusive) and `delivery_to`
(exclusive) to choose a single day.

Each product has parallel `price_eur_mwh`, `cumulative_supply_mw` and
`cumulative_demand_mw` lists. Prices are rounded to 0.0001 EUR/MWh and volumes
to 1 kW. For earlier days, use the historical download.

### Prices and volumes

| Historical field | Meaning |
| --- | --- |
| `day_ahead_price_eur_mwh` | Day-ahead auction clearing price. |
| `realised_price_eur_mwh` | Team settlement price. `/data.market` calls this `settlement_price_eur_mwh`. |
| `spread_eur_mwh` | Realised settlement price minus day-ahead price. |
| `day_ahead_volume_mw` | Total matched day-ahead auction volume. |

Hourly realised prices average the four quarter-hour settlement prices. For a
filled position:

```text
PnL (EUR) = signed filled energy (MWh)
            × (realised price − day-ahead price) (EUR/MWh)
```

Bought energy is positive and sold energy is negative. Buying 10 MW for one hour
at 80 EUR/MWh and settling at 75 EUR/MWh gives `10 × (75 − 80) = −50 EUR`.
Selling the same energy at those prices earns 50 EUR.

## Moving from historical files to the API

| Historical column / coverage | Live equivalent / difference |
| --- | --- |
| `delivery_utc` in hourly prices | `market[].delivery_start` is a timezone-aware UTC timestamp. |
| `realised_price_eur_mwh` | `market[].settlement_price_eur_mwh`. Team result orders use `realised_price_eur_mwh`. |
| `solar_mw`, `wind_mw`, `demand_mw`, `thermal_available_mw` in `prices_hourly` | Separate `realised_fundamentals[]` rows with product bounds. |
| Provider and other columns in `outlook_hourly` | `outlook[]`. Forecast column names include the provider. |
| `prices_15m`, `base_truth_15m`, quarter-hour non-provider outlook | These quarter-hour fields are in the historical ZIP. Live forecasts have quarter-hour resolution. |

The historical download can end part-way through a delivery day. The API
provides hourly outcomes after the history cutoff.

## Detailed live feeds

Feed methods return `rows` with the same fields as historical downloads.
The HTTP routes are `/api/game/forecasts`, `/api/game/outage-notices` and
`/api/game/commodity-quotes`.

Use `as_of_round_id` and `as_of_simulated_at` for the round and simulated
release cutoff. Dates default to the latest published delivery date. Supply
both `delivery_from` (inclusive) and `delivery_to` (exclusive) to select up to
three UTC dates. For commodity quotes, use maturity dates. Use the historical
download for dates before round 1.

Start with one day for forecasts. Narrow the window if the response reports
it is too large.

### Forecast rows

| Field | Meaning / unit |
| --- | --- |
| `technology` | `solar`, `wind` or `load`. |
| `forecaster` | Provider identifier. Identify each series by `technology` and `forecaster` together. |
| `create_date_utc` | Run issue timestamp, no later than the response cutoff. |
| `value_date_utc` | Forecast quarter-hour delivery start. |
| `value_mw` | Solar or wind fleet generation, or **inflexible** load forecast, in MW. |

Select the greatest eligible `create_date_utc` per technology, provider and
delivery. The delivery-day snapshot includes runs available at that day's gate.
Providers issue runs 17, 9 and 1 hours before the gate. The outlook uses the
latest run. Check for missing provider and delivery pairs even on published dates.

### Outage notice rows

| Field | Meaning / unit |
| --- | --- |
| `event_id` | Outage identifier used to group revisions. |
| `unit_id` | Thermal-unit identifier. |
| `version` | Revision number for this event. |
| `published_utc` | Time this version became known. |
| `start_utc`, `end_utc` | Announced outage interval, with an exclusive end. |
| `unavailable_mw` | Announced unavailable capacity, MW. |

The feed returns all eligible revisions when any eligible revision intersects
the selected window. A correction moving the outage outside that window is
therefore still returned. Select the highest published version per event
**before** filtering its current interval or summing unavailable capacity.

### Commodity quote rows

| Field | Meaning / unit |
| --- | --- |
| `commodity` | Commodity identifier: `gas`, `coal` or `co2`. |
| `trade_date` | Quote timestamp, no later than the response cutoff. |
| `delivery_date` | Maturity at UTC midnight. |
| `price` | EUR/MWh thermal for gas and coal, EUR/tonne for CO2. |

To build a current curve from quote history, choose the latest eligible
`trade_date` per commodity and maturity. At the first live gate, the feed starts
with the latest published curve per commodity. Use the historical download
for earlier quotes.

For one complete quote run, use `GET /api/game/commodity-curves?commodity=gas`
with `gas`, `coal` or `co2`. The default covers 365 UTC maturity dates from the
latest published delivery day. Supply both date bounds to select up to 365
dates. The response contains maturities from the selected run only. A null
`trade_date` and empty rows indicate that no run is available.

For feeds, `days[]` contains `delivery_day`, `complete`, `row_count` and
`data_version`. Forecast dates become complete when their snapshot is published.
Notice and quote dates stay incomplete because later calls may include new rows.
Refetch for updates and save responses if you need to reproduce an earlier cutoff.
On `409`, wait for `Retry-After` before retrying.

## Released hourly data

`get_round_data()` (`GET /api/game/data`) covers the latest published delivery
date and its two predecessors by default. Paired bounds select up to three UTC
dates.

| Response field | Contents |
| --- | --- |
| `outlook` | Opening outlook and product bounds, including `delivery_utc` and `delivery_start`. |
| `market` | Product bounds, prices/volumes above (using `settlement_price_eur_mwh`) and `realised_available`. |
| `realised_fundamentals` | Product bounds, `solar_mw`, `wind_mw`, `demand_mw`, `thermal_available_mw` and `realised_available`. |
| `own_results` | Your team's product bounds, signed `net_energy_mwh` (buys positive, sells negative), `pnl_eur` and `pnl_available`. |
| `days` | `delivery_day`, `source_round_id`, `available`, `complete`, `data_version` and `voided_by`. |
| `window_summary` | `released_pnl_eur` for this window only, `complete` and `pending_products`. Use `get_score()` for the active game's cumulative PnL. |

`source_round_id: null` with `available: true` identifies a historical boundary
day. Use the ZIP for bulk history. A populated `voided_by` marks a recovery day
excluded from team PnL.

## Missing values and point-in-time use

Preserve missing values. Zero is a valid price, volume or PnL.

- The manifest's `visibility_cutoff_utc` is the history release cutoff.
  Unfinished hourly outcomes are null and unfinished quarter-hour outcomes
  are absent.
- Live settlement and PnL are released after the whole hourly product ends.
  Check `realised_available` and `pnl_available` for release status. A released
  value can still be null, for example when the auction had no clearing price.
- Refetch incomplete dates as outcomes are released. After Finalize, requests
  use the final cutoff and report `view_kind: final`.
- For backtests, build features as of each delivery day's `gate_utc`. Filter
  notices by `published_utc` and quotes by `trade_date` before selecting
  revisions. Use realised fundamentals and prices as outcomes.
