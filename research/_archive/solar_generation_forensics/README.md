# How the game generates reported solar

The aggregate solar series is consistent with an astronomical daylight envelope multiplied by a persistent, asymmetric weather-like factor. Same-date ERA5 irradiance across the 28 sampled Western and Central European sites has almost no relationship with the remaining day-to-day variation. The game’s opening forecasts carry a substantial part of that variation. The original weather inputs and random process remain unidentified.

The reproduction command generates `solar-forensics.png` with the solar profiles, amplitude distribution and weather comparisons.

## Coverage and provenance

The organizer describes a synthetic power market. The field `solar_mw` measures fleet output available before dispatch and curtailment. The archive hourly values average four quarter-hour values. Delivery timestamps label the start of the hour in UTC. [Game description](../../kit/02_game-description.md#L3) · [Data reference](../../kit/05_data-reference.md#L80)

The public Strategy Lab extracts cover 2023-01-01 through 2026-06-24 UTC. The 2023–2024 source is the original archive, and 2025 onward is the settled live feed. Of 30,504 records, 30,492 have both realised solar and all four opening forecasts. The archive’s last day, 2024-12-31, has only 12 released values. Its released 12 hours enter the daylight-mask audit, and the entire day is excluded from analyses requiring complete solar days. The resulting complete panel contains 1,270 days and 30,480 hours. There are no duplicate timestamps, missing complete days elsewhere, or daylight-saving shifts in product counts. The public endpoint presents readings rounded to 0.1 MW. [Strategy Lab API catalog](https://sf.krejzac.cz/api/agent/v1) · [Example pinned live extract](https://sf.krejzac.cz/api/weather?source=live&end=2025-11-25&days=60) · [Dashboard serialization](../../dashboard/weather.py#L183)

| Field | Availability relative to the delivery-day gate |
|---|---|
| Delivery UTC, astronomical elevation, calendar | Known at gate |
| Opening forecasts 1–4 and installed capacity | Known at gate. The latest provider run is published one hour before the gate. |
| Reported realised solar | After each product ends and the release flag is set. At the D−1 noon gate, D−1 solar is partial. D−2 is the latest fully elapsed delivery day. |
| ERA5 irradiance for delivery | Retrospective reanalysis. It is used here to test source provenance. |

The public solar extract omits installed capacity. The within-day fit normalizes each day to unit energy. The weather comparison removes month-by-year levels, and the amplitude analysis removes a rolling median. All three reduce exposure to slow capacity changes. A 29-day companion audit joined opening briefs to completed market records and accounted for the same-day installed capacity directly. In that subset, installed capacity rose in four steps from 18.55 to 18.81 GW, and the highest hourly actual was 93.6% of capacity. Inverting the dashboard’s documented solar spread component recovered sub-0.1 MW precision for all 411 positive observations and exact zero for all 285 published zeros. The repeated 0.1 MW increments in the weather endpoint come from display rounding. The short audit can only establish the absence of capacity clipping in its own window. [Forecast vintages](../../kit/05_data-reference.md#L165) · [Release timing](../../kit/05_data-reference.md#L241) · [Spread decomposition](../../sf_harness/oracle_core.py#L85)

## The astronomical part

Fit the positive-versus-zero boundary to 2023 only using the NOAA time-of-year declination and equation of time from the existing geometry module. A delivery hour is active when the sun’s effective midpoint elevation exceeds the fitted threshold. The optimum corresponds to about 50.5° N, 2.0° W and an effective midpoint cutoff of −6.5°. These values describe the daylight clock. A fleet spread across locations, a different subhourly integration rule or a shifted clock can produce similar fitted values. [Geometry implementation](../../bot/solar_geometry.py#L20)

| UTC delivery period | Released hours | Daylight classification mismatches |
|---|---:|---:|
| 2023, fitted | 8,760 | 16 |
| 2024, later | 8,772 | 9 |
| 2025, later | 8,760 | 21 |
| 2026 through June 24, later | 4,200 | 9 |

The fixed boundary matched **21,693 of 21,732 later hours (99.82%)**. Across all years, the largest actual in a mismatched hour was **0.6 MW**. On complete days, solar is exactly zero in 42.8% of the rounded hourly values. The series has no negative values. Its maximum is 20.72 GW, below the generic discovery spike threshold of 27.42 GW. The raw autocorrelations at 1, 24 and 168 hours are 0.938, 0.838 and 0.775. Much of the weekly correlation is the repeating daylight schedule, as seen in the forecast-error results below.

For shape, average the positive solar-elevation excess raised to a fitted power over four quarter-hour midpoints. Normalize each day’s actual and model profile to unit daily energy and compare with a uniform 24-hour profile. With 2023 parameters frozen, this explains **92.6%** of later realised profile variance, **98.6%** on the brightest fifth of days within their months, and **99.4%** for the equal-weight opening blend. Provider 4 retains more within-day shape variation than providers 1–3. Their individual shape fits explain 98.47% and 99.47–99.50%, respectively. Day normalization conditions on the day’s realised energy. These figures measure shape fit.

## Does observed weather explain the rest?

I joined ERA5 shortwave radiation at 28 sites to the reported UTC delivery hours. Open-Meteo labels this preceding-hour mean at the interval end, so a weather timestamp of 12:00 is paired with the 11:00–12:00 delivery hour. The sites span the UK, Ireland, France, Benelux, Germany, Switzerland, Czechia, Austria, Poland and Hungary. The coordinates are recorded in the download script. The primary comparison averages 08:00–14:00 UTC and standardizes days within each calendar month and year. This removes the season and much of the fleet scale while preserving which specific days were sunny. [Open-Meteo historical weather documentation](https://open-meteo.com/en/docs/historical-weather-api#hourly-parameter-definition) · [Site coordinates](fetch.py)

| UTC delivery period | Complete days | Best raw hourly ERA5 site r | Regional ERA5 daily anomaly r | Game forecast blend daily anomaly r |
|---|---:|---:|---:|---:|
| 2023 | 365 | 0.817 | −0.028 | 0.610 |
| 2024 | 365 | 0.817 | 0.129 | 0.625 |
| 2025 | 365 | 0.805 | 0.028 | 0.668 |
| 2026 through June 24 | 175 | 0.806 | −0.005 | 0.680 |

- Over the **540 live days**, pooled regional daily anomaly correlation was **0.017** with a seven-day block-bootstrap 95% interval of **−0.092 to 0.108**. Using the full day gave **0.035** for ERA5 and **0.678** for the game forecast blend.
- Over all 1,270 days, the strongest individual site had `|r| = 0.054`. In 3,000 placebo draws, all weather sites were shifted together within each calendar year by a random circular shift of at least seven days. The same-date result was ordinary relative to the placebo maximum over all 28 sites (`p = 0.69`). The pooled regional average also had an ordinary placebo rank (`p = 0.32`).
- In the hourly comparison after removing month-by-year and hour-of-day means, the largest absolute correlation across sites and offsets from −2 to +2 hours was **0.067**. A multivariate ridge fitted on 2023–2024 irradiance also gave slightly negative R² against the month-mean reference in both subsequent periods.
- The 2024 regional association did not repeat in 2025 or 2026. Direct same-date European cloud variation is therefore a weak explanation for this series at the tested sites. An untested region, remapped meteorological dates, a different source, or synthetic weather calibrated to real climatology could still produce the observed behaviour.

## What the remaining variability looks like

An approximate generator for reconstruction is

```text
solar_MW(d, h) ≈ capacity_MW(d) × astronomical_profile(d, h)
                 × daily_transmission(d) × intraday_transmission(d, h)
```

The two transmission terms describe cloud-like variation. This factorization is an inference from the data and leaves the latent inputs unspecified.

- **Daily output has a long cloudy tail.** Remove the integrated astronomical envelope from daily energy, take logs, and subtract a centered 45-day rolling median. The resulting log amplitude has skewness **−1.40** and excess kurtosis **2.29**. Its 1st and 99th percentiles are about **0.15× and 1.76×** the local median amplitude. The lag-one daily correlation is **0.253**, falling to **0.008** at two days and **−0.026** at seven. A bottom-quintile day follows another bottom-quintile day **32.7%** of the time, versus **16.9%** after other days. The centered median and percentile thresholds are retrospective.
- **Forecast misses are primarily day-level and roughly multiplicative.** On the 13,328 hours with opening blend above 1 GW, subtracting each day’s mean relative miss removes **79%** of its squared variation in-sample. Relative error correlation is **0.90** after one hour, **0.70** after six, **0.22** after 24, and **0.006** after a week. Across the 1–2.5 to 10–15 GW blend bands, absolute MW RMSE rises from **0.68 to 3.23 GW**, while relative error standard deviation falls from **38.8% to 28.3%**. The pooled standard deviation of the daily relative miss within each delivery year ranges from **31.5% to 33.2%**. A common principal component explains **83%** of standardized provider-error variation. All errors subtract the same realised series, which itself contributes to that common component.
- **The distribution depends on what is being modeled.** For log actual amplitude, a skew-normal had the best later log density of the fitted families. For the daily relative miss, the Gaussian and generalized normal were nearly tied. Removing the observed daily mean and a fitted one-hour AR term left later innovations with skewness **0.02**, excess kurtosis **0.79** and lag-one correlation **0.15**. A conditional Gaussian is a usable first approximation for central forecast errors. The tails and residual dependence leave room for a better model.

Each density below was fitted on 2023–2024 and scored on 2025 through 2026-06-24. Higher mean log density is better within a column.

| Density | Log actual amplitude | Daily relative forecast miss |
|---|---:|---:|
| Gaussian | −0.756 | −0.303 |
| Student-t | −0.709 | −0.303 |
| Skew-normal | **−0.627** | −0.312 |
| Generalized normal | −0.718 | **−0.299** |
| Laplace | −0.719 | −0.371 |

The data support an asymmetric weather-like amplitude plus persistent intraday deviations. The fitted density families describe their marginals. Many latent processes can have the same marginal shape and short-lag correlations.

## Candidate gate-time inputs

These correlations use the bot’s existing weighted day-ahead solar blend as the reference. They measure associations with the solar target and leave incremental spread and PnL performance unmeasured.

| Diagnostic | 2025 | 2026 through June 24 |
|---|---:|---:|
| Relative solar miss for 08:00–11:00 UTC on D−1 versus daily relative miss on D | 0.255 | 0.256 |
| Full-day relative miss on D−2 versus daily relative miss on D | 0.085 | 0.011 |
| Provider 4’s normalized shape deviation versus the blend’s realized shape error | 0.162 | 0.261 |
| Absolute relative miss in the low versus high provider-disagreement group | 26.2% vs 36.9% | 30.5% vs 36.3% |
| Actual outside the four-provider range | 66.4% | 68.0% |

The lag correlations use the same 363 and 175 days for both lags in each period. The three D−1 products end by 11:00 UTC, one hour before the simulated gate. Their historical release receipts have not been verified. Any gate implementation would need to require the release flag and use a zero adjustment when the input is unavailable. The natural experiment is a single daily solar level input compared with the current full-feed baseline, which already has recent price information.

The shape and dispersion diagnostics use only hours with the blend above 1 GW. The provider 4 feature is its share of its own daily forecast total minus the blend's share of its corresponding total. Its target uses the realised daily total retrospectively to isolate shape. Disagreement is the cross-provider sample standard deviation divided by the weighted blend. Low and high thresholds are the 20th and 80th percentiles fitted using only the years preceding each period. These groups support testing calibrated uncertainty, since even a tight provider band contains substantial common misses.

## Reproduce

From the repository root, download the pinned public extracts and regenerate the report metrics and figure. The statistics are data forensics. They carry no market-strategy performance claim.

```sh
.venv/bin/python research/solar_generation_forensics/fetch.py --cache /tmp
MPLCONFIGDIR=/tmp/sf-solar-mpl PYTHONPATH=. .venv/bin/python research/solar_generation_forensics/analyze.py \
  --cache /tmp --output research/solar_generation_forensics
```

[Full machine-readable statistics](metrics.json) · [Analysis code](analyze.py)
