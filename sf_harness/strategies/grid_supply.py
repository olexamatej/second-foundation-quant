"""Gate-available inputs for renewable potential and the thermal supply stack."""

import numpy as np
import pandas as pd


def _values(x, column):
    if column not in x:
        return np.full(len(x), np.nan)
    numeric = pd.to_numeric(x[column], errors="coerce")
    values = numeric.to_numpy(dtype=float, na_value=np.nan)
    return np.where(np.isfinite(values), values, np.nan)


def _megawatts(x, column):
    values = _values(x, column)
    return np.where(values >= 0, values, np.nan)


def _ramps(index, values):
    """Only compare adjacent products visible at the same delivery day's gate."""
    series = pd.Series(values, index=index)
    day = index.normalize()
    previous_hour = index - pd.Timedelta(hours=1)
    next_hour = index + pd.Timedelta(hours=1)
    previous = series.reindex(previous_hour).to_numpy()
    following = series.reindex(next_hour).to_numpy()
    known = np.isfinite(values)
    from_previous = np.where(
        known & (day == previous_hour.normalize()) & np.isfinite(previous),
        values - previous,
        0.0,
    )
    to_next = np.where(
        known & (day == next_hour.normalize()) & np.isfinite(following),
        following - values,
        0.0,
    )
    return from_previous, to_next


def _renewable(x, source):
    forecasts = np.column_stack([
        _megawatts(x, f"{source}_forecaster_{provider}") for provider in range(1, 5)
    ])
    known = np.isfinite(forecasts)
    count = known.sum(axis=1)
    consensus = np.divide(
        np.nansum(forecasts, axis=1), count, out=np.zeros(len(x)), where=count > 0
    )
    installed = _megawatts(x, f"{source}_installed_mw")
    baseline = np.minimum(consensus, np.where(np.isfinite(installed), installed, np.inf))
    deviations = np.where(known, forecasts - consensus[:, None], 0.0)
    forecast_level = np.where(count > 0, baseline, np.nan)
    previous_ramp, next_ramp = _ramps(x.index, forecast_level)
    error = _values(x, f"{source}_error_lag2d")

    hour_angle = 2 * np.pi * x.index.hour.to_numpy() / 24
    year_length = np.where(x.index.is_leap_year, 366, 365)
    year_angle = 2 * np.pi * (x.index.dayofyear.to_numpy() - 1) / year_length
    calendar = np.column_stack([
        np.sin(hour_angle), np.cos(hour_angle), np.sin(year_angle), np.cos(year_angle)
    ])
    if source == "solar":
        # Scale calendar corrections with expected generation so the calendar
        # cannot add a separate solar profile at forecast night hours.
        calendar *= baseline[:, None]

    return baseline, {
        "provider_bias": deviations,
        "forecast_shape": np.column_stack([
            baseline, previous_ramp, next_ramp, count, np.nan_to_num(installed)
        ]),
        "lagged_error": np.column_stack([np.nan_to_num(error), np.isfinite(error)]),
        "calendar": calendar,
    }


def _outages(x, column):
    outage = _megawatts(x, column)
    return np.column_stack([
        np.nan_to_num(outage), np.isfinite(outage), *_ramps(x.index, outage)
    ])


def specs(x):
    """Return a physical baseline and ordered correction groups for each supply target.

    The nuclear target is the low-priced baseload offer visible in settled curves.
    Other thermal targets remaining available MW. Dispatch depends on clearing.
    """
    announced = _megawatts(x, "thermal_announced_mw")
    lagged_offer = _megawatts(x, "nuclear_offer_lag2d")
    offer_bound = np.where(np.isfinite(announced), announced, np.inf)
    # With no observed offer, leave the announced MW in the thermal remainder.
    nuclear = np.minimum(np.nan_to_num(lagged_offer), offer_bound)
    other = np.maximum(np.nan_to_num(announced) - nuclear, 0.0)
    nuclear_outages = _outages(x, "nuclear_outage_mw")

    return {
        "solar_mw": _renewable(x, "solar"),
        "wind_mw": _renewable(x, "wind"),
        "nuclear_offer_mw": (nuclear, {
            "lagged_offer": np.column_stack([nuclear, np.isfinite(lagged_offer)]),
            "nuclear_outages": nuclear_outages,
            "thermal_availability": np.column_stack([
                np.nan_to_num(announced), np.isfinite(announced)
            ]),
        }),
        "other_thermal_mw": (other, {
            "announced_availability": np.column_stack([other, np.isfinite(announced)]),
            "other_outages": _outages(x, "other_outage_mw"),
            "nuclear_split": np.column_stack([nuclear, nuclear_outages]),
        }),
    }
