"""Direct and trading evaluations of a training-selected coastal response."""

from __future__ import annotations

import numpy as np

from bot import _v2_core as v2, coastal_search, wind_power
from sf_harness.problems.market import TIME
from sf_harness.strategies.wind_power import SolarV2RS, WindForecast


class CoastalSearchForecast(WindForecast):
    name = "coastal_search_forecast"
    DEFAULTS = {"coastal_search": False, "recipe": "ensemble"}

    def fit_predict(self, split, params):
        if not params["coastal_search"]:
            return super().fit_predict(split, WindForecast.DEFAULTS)
        test = split.test_df[[TIME, *split.feature_cols]]
        forecast = np.empty(len(test))
        training_end = int(v2.training_arrays()["t"].max()) + 1
        for _, day in test.groupby(test[TIME].dt.floor("D"), sort=False):
            cutoff = min(day["gate_utc"].iloc[0].value, training_end)
            extras = all(column in day and day[column].notna().all() for column in v2.EXTRA_COLS)
            _, forecast[day.index] = coastal_search.adjusted_forecast(day, cutoff, extras, params["recipe"])
        return forecast


class V2RSCoastalSearch(SolarV2RS):
    name = "v2rs_coastal_search"
    DEFAULTS = SolarV2RS.DEFAULTS | CoastalSearchForecast.DEFAULTS

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        spread = super().adjust_spread(split, params, day, spread, cutoff, extras)
        if params["coastal_search"]:
            original, adjusted = coastal_search.adjusted_forecast(day, cutoff, extras, params["recipe"])
            model = v2.fitted(cutoff, extras, wind_power.PENALTY)
            spread = spread + (adjusted - original) * wind_power.price_per_gw(model) / 1000
        return spread
