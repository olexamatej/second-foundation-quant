"""Test a deterministic coastal wind correction with location controls."""

from __future__ import annotations

import numpy as np

from bot import _v2_core as v2, coastal_wind, wind_power
from sf_harness.problems.market import TIME
from sf_harness.strategies.wind_power import SolarV2RS, WindForecast


class CoastalWindForecast(WindForecast):
    """Evaluate coastal response on the original wind forecast."""
    name = "coastal_wind_forecast"
    DEFAULTS = {"coastal_wind": False, "site": coastal_wind.CHANNEL}

    def fit_predict(self, split, params):
        if not params["coastal_wind"]:
            return super().fit_predict(split, WindForecast.DEFAULTS)
        test = split.test_df[[TIME, *split.feature_cols]]
        forecast = np.empty(len(test))
        training_end = int(v2.training_arrays()["t"].max()) + 1
        for _, day in test.groupby(test[TIME].dt.floor("D"), sort=False):
            cutoff = min(day["gate_utc"].iloc[0].value, training_end)
            extras = all(column in day and day[column].notna().all() for column in v2.EXTRA_COLS)
            _, corrected = coastal_wind.adjusted_forecast(day, cutoff, extras, params["site"])
            forecast[day.index] = corrected
        return forecast


class V2RSCoastalWind(SolarV2RS):
    """Translate a wind-only adjustment into the solar-enabled strategy's spread."""
    name = "v2rs_coastal_wind"
    DEFAULTS = SolarV2RS.DEFAULTS | CoastalWindForecast.DEFAULTS

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        spread = super().adjust_spread(split, params, day, spread, cutoff, extras)
        if params["coastal_wind"]:
            original, adjusted = coastal_wind.adjusted_forecast(day, cutoff, extras, params["site"])
            model = v2.fitted(cutoff, extras, wind_power.PENALTY)
            spread = spread + (adjusted - original) * wind_power.price_per_gw(model) / 1000
        return spread
