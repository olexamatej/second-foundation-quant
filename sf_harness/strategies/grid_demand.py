"""Demand correction blocks for an expanding fit to the load ensemble error."""

import numpy as np
import pandas as pd


def _capacity_factor(x: pd.DataFrame, technology: str) -> pd.Series:
    forecast_columns = [f"{technology}_forecaster_{i}" for i in range(1, 5)]
    installed = x[f"{technology}_installed_mw"]
    return x[forecast_columns].mean(axis=1).div(installed.where(installed > 0))


def specs(x: pd.DataFrame) -> dict[str, tuple[np.ndarray, dict[str, np.ndarray]]]:
    """Return the provider mean and ten candidate residual drivers.

    The organizer's delivery calendar is UTC. Same-day summaries use the
    hourly outlooks available together at gate closure. Heating and cooling
    hypotheses use calendar marks. The renewable features describe predicted
    fleet output and may correlate with demand errors through weather or fleet
    conditions. Estimating a temperature response would require temperature
    measurements and identifying a causal effect would require additional
    assumptions.
    """
    delivery_day = x.index.normalize()
    hour = x.index.hour.to_numpy()
    hour_phase = (2 * np.pi / 24) * hour
    intraday_cycle = np.column_stack(
        (
            np.sin(hour_phase),
            np.cos(hour_phase),
            np.sin(2 * hour_phase),
            np.cos(2 * hour_phase),
        )
    )
    weekend = (x.index.dayofweek >= 5).astype(float)

    days_in_year = np.where(x.index.is_leap_year, 366, 365)
    year_phase = 2 * np.pi * (x.index.dayofyear.to_numpy() - 1) / days_in_year
    winter = np.maximum(np.cos(year_phase - 2 * np.pi * 14 / 365.25), 0)
    summer = np.maximum(np.cos(year_phase - 2 * np.pi * 204 / 365.25), 0)
    winter_peaks = ((hour >= 6) & (hour < 10)) | ((hour >= 17) & (hour < 22))
    summer_afternoon = (hour >= 12) & (hour < 19)

    load = x[[f"load_forecaster_{i}" for i in range(1, 5)]]
    load_mean = load.mean(axis=1)
    baseline = load_mean.to_numpy(dtype=float, na_value=np.nan)
    load_daily = load_mean.groupby(delivery_day, sort=False).transform("mean")
    load_departure = load_mean - load_daily
    load_spread = load.sub(load_mean, axis=0).pow(2).mean(axis=1).pow(0.5)
    peak_departure = load_departure.clip(lower=0).div(load_daily.where(load_daily > 0))

    solar_factor = _capacity_factor(x, "solar")
    wind_factor = _capacity_factor(x, "wind")
    solar_daily = solar_factor.groupby(delivery_day, sort=False).transform("mean")
    wind_daily = wind_factor.groupby(delivery_day, sort=False).transform("mean")

    groups = {
        # Repeatable hourly error from the timing of daily consumption.
        "intraday_cycle": intraday_cycle,
        # Weekend activity can change both the overall bias and its hourly shape.
        "weekend_schedule": np.column_stack((weekend, weekend[:, None] * intraday_cycle)),
        # Calendar-linked heating errors may concentrate in occupied peak hours.
        "winter_calendar_heating": np.column_stack((winter, winter * winter_peaks)),
        # Calendar-linked cooling errors may concentrate in the afternoon.
        "summer_calendar_cooling": np.column_stack((summer, summer * summer_afternoon)),
        # Three provider contrasts allow the equal-weight ensemble to be reweighted.
        "provider_contrasts": np.column_stack(
            [
                (load.iloc[:, i] - load.iloc[:, :i].mean(axis=1)).to_numpy(
                    dtype=float, na_value=np.nan
                )
                for i in range(1, 4)
            ]
        ),
        # Disagreement may signal directional bias, particularly near load peaks.
        "provider_disagreement": np.column_stack(
            (
                load_spread.to_numpy(dtype=float, na_value=np.nan),
                (load_spread * peak_departure).to_numpy(dtype=float, na_value=np.nan),
            )
        ),
        # The forecast may scale daily levels and hourly peaks differently.
        "daily_load_shape": np.column_stack(
            (
                load_daily.to_numpy(dtype=float, na_value=np.nan),
                load_departure.to_numpy(dtype=float, na_value=np.nan),
            )
        ),
        # Daily solar yield reflects predicted daylight and fleet conditions.
        "solar_yield_outlook": solar_daily.to_numpy(dtype=float, na_value=np.nan),
        # Wind generation may encode a shared weather regime and hourly changes.
        "wind_output_outlook": np.column_stack(
            (
                wind_daily.to_numpy(dtype=float, na_value=np.nan),
                (wind_factor - wind_daily).to_numpy(dtype=float, na_value=np.nan),
            )
        ),
        # The same-hour residual from two days ago may persist through the gate.
        "lag2d_error_persistence": x["demand_error_lag2d"].to_numpy(dtype=float, na_value=np.nan),
    }
    return {"demand_mw": (baseline, groups)}
