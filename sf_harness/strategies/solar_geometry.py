"""Forecast and trading evaluations for the physical solar model."""

from __future__ import annotations

import numpy as np

from bot import _v2_core as v2, solar_geometry, strategy_v2
from sf_harness.problems.market import TIME
from sf_harness.strategies.v2rb_replay import V2RBReplay


class SolarForecast:
    """Score the solar component directly, before translating it into a price."""
    name = "solar_forecast"
    DEFAULTS = {"solar_geometry": False}

    def fit_predict(self, split, params):
        test = split.test_df[[TIME, *split.feature_cols]]
        prediction = np.empty(len(test))
        training_end = int(v2.training_arrays()["t"].max()) + 1
        for _, day in test.groupby(test[TIME].dt.floor("D"), sort=False):
            cutoff = min(day["gate_utc"].iloc[0].value, training_end)
            extras = all(column in day and day[column].notna().all() for column in v2.EXTRA_COLS)
            if params["solar_geometry"]:
                forecast = solar_geometry.forecast_mw(day, cutoff, extras)
            else:
                model = v2.fitted(cutoff, extras, strategy_v2.LAM)
                forecast = solar_geometry.v2_forecast_mw(day, model)
            prediction[day.index] = np.clip(forecast, 0, day["solar_installed_mw"].to_numpy())
        return prediction


class V2RBGeometry(V2RBReplay):
    """Replace the solar component of v2rb's spread while preserving its execution."""
    name = "v2rb_solar_geometry"
    DEFAULTS = V2RBReplay.DEFAULTS | {"solar_geometry": False}

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        if params["solar_geometry"]:
            return spread + solar_geometry.spread_adjustment(day, cutoff, extras, strategy_v2.LAM)
        return spread
