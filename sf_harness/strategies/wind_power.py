"""Wind forecast and solar-enabled v2rs replay with a single wind substitution flag."""

from __future__ import annotations

import numpy as np

from bot import _v2_core as v2, solar_geometry, strategy_v2, wind_power
from sf_harness.problems.market import TIME
from sf_harness.strategies.solar_geometry import V2RBGeometry
from sf_harness.strategies.v2rb_replay import V2RBReplay


class WindForecast:
    name = "wind_forecast"
    DEFAULTS = {"wind_power": False}

    def fit_predict(self, split, params):
        test = split.test_df[[TIME, *split.feature_cols]]
        prediction = np.empty(len(test))
        training_end = int(v2.training_arrays()["t"].max()) + 1
        for _, day in test.groupby(test[TIME].dt.floor("D"), sort=False):
            cutoff = min(day["gate_utc"].iloc[0].value, training_end)
            if params["wind_power"]:
                forecast = wind_power.forecast_mw(day, cutoff)
            else:
                extras = all(column in day and day[column].notna().all() for column in v2.EXTRA_COLS)
                forecast = wind_power.v2_forecast_mw(day, v2.fitted(cutoff, extras, strategy_v2.LAM))
            prediction[day.index] = np.clip(forecast, 0, day["wind_installed_mw"].to_numpy())
        return prediction


class SolarV2RS(V2RBReplay):
    """v2rs uses the standard v2 ladder when each product permits only one order."""
    name = "v2rs_solar"

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        return spread + solar_geometry.spread_adjustment(day, cutoff, extras, strategy_v2.LAM)


class V2RSWind(SolarV2RS):
    name = "v2rs_wind_power"
    DEFAULTS = SolarV2RS.DEFAULTS | {"wind_power": False}

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        spread = super().adjust_spread(split, params, day, spread, cutoff, extras)
        if params["wind_power"]:
            spread = spread + wind_power.spread_adjustment(day, cutoff, extras, strategy_v2.LAM)
        return spread


class PerfectWind(V2RBGeometry):
    ORACLE = True

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        spread = super().adjust_spread(split, params, day, spread, cutoff, extras)
        model = v2.fitted(cutoff, extras, strategy_v2.LAM)
        actual = split.test_df.set_index(TIME)["wind_mw"].reindex(day[TIME]).to_numpy()
        return spread + (actual - wind_power.v2_forecast_mw(day, model)) / 1000 * wind_power.price_per_gw(model)
