"""Gated v2rb replay of a daylight-hour solar correction."""

from __future__ import annotations

import numpy as np

from bot import _v1_core as v1, _v2_core as v2, solar_seasonality, strategy_v2
from sf_harness.problems.market import TIME
from sf_harness.strategies.v2rb_replay import V2RBReplay


class V2RBSolar(V2RBReplay):
    name = "v2rb_solar"
    DEFAULTS = V2RBReplay.DEFAULTS | {"solar_seasonality": False}

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        if params["solar_seasonality"]:
            return spread + solar_seasonality.spread_adjustment(day, cutoff, extras, strategy_v2.LAM)
        return spread


class PerfectDaylightSolar(V2RBReplay):
    ORACLE = True

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        model = v2.fitted(cutoff, extras, strategy_v2.LAM)
        day = v2.with_da_view(day)
        solar = solar_seasonality.SOLAR
        features = v2.imbalance_features(day, extras)[model["I_names"]].to_numpy()
        forecast_gw = v1.ridge_predict(model["imb"][solar], features)
        actual = split.test_df.set_index(TIME)["solar_mw"].reindex(day[TIME]).to_numpy()
        solar_da = day["solar_da"].to_numpy()
        error_gw = (actual - solar_da) / 1000.0 - forecast_gw
        daylight = solar_da >= solar_seasonality.DAYLIGHT_MIN_MW
        return spread + np.where(daylight, error_gw, 0.0) * solar_seasonality.price_per_gw(model)
