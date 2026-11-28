"""Evaluate the land-only wind correction with and without auction execution."""

from __future__ import annotations

import numpy as np

from bot import _v2_core as v2, inland_wind, wind_power
from sf_harness.problems.market import TIME
from sf_harness.strategies.wind_power import SolarV2RS, WindForecast


class InlandWindForecast(WindForecast):
    name = "inland_wind_forecast"
    DEFAULTS = {"inland_wind": False}

    def fit_predict(self, split, params):
        if not params["inland_wind"]:
            return super().fit_predict(split, WindForecast.DEFAULTS)
        test = split.test_df[[TIME, *split.feature_cols]]
        forecast = np.empty(len(test))
        training_end = int(v2.training_arrays()["t"].max()) + 1
        for _, day in test.groupby(test[TIME].dt.floor("D"), sort=False):
            cutoff = min(day["gate_utc"].iloc[0].value, training_end)
            extras = all(column in day and day[column].notna().all() for column in v2.EXTRA_COLS)
            _, forecast[day.index] = inland_wind.forecast_pair(day, cutoff, extras)
        return forecast


class V2RSInlandWind(SolarV2RS):
    name = "v2rs_inland_wind"
    DEFAULTS = SolarV2RS.DEFAULTS | InlandWindForecast.DEFAULTS

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        spread = super().adjust_spread(split, params, day, spread, cutoff, extras)
        if params["inland_wind"]:
            original, adjusted = inland_wind.forecast_pair(day, cutoff, extras)
            model = v2.fitted(cutoff, extras, wind_power.PENALTY)
            spread = spread + (adjusted - original) * wind_power.price_per_gw(model) / 1000
        return spread
