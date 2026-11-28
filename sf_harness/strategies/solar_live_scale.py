"""Forward-only calibration against the early live solar generation releases."""

from dataclasses import replace

import numpy as np
import pandas as pd

from bot import _v2_core as v2, solar_geometry as solar, strategy_v2
from sf_harness.problems.market import TIME
from sf_harness.problems.solar import SolarProblem
from sf_harness.strategies.solar_geometry import SolarForecast
from sf_harness.strategies.wind_power import SolarV2RS

CALIBRATION_START = pd.Timestamp("2025-01-01", tz="UTC")
CALIBRATION_END = pd.Timestamp("2025-03-02", tz="UTC")
FIRST_SCORED_ADJUSTMENT = pd.Timestamp("2025-03-03", tz="UTC")


def live_scale(split):
    test = split.test_df
    if not test["gate_utc"].ge(CALIBRATION_END).any():
        return 1.0
    early = test.loc[test[TIME].between(CALIBRATION_START, CALIBRATION_END, inclusive="left")]
    expected = pd.date_range(CALIBRATION_START, CALIBRATION_END, freq="h", inclusive="left")
    if not pd.DatetimeIndex(early[TIME]).equals(expected):
        return 1.0

    truth = SolarProblem("solar_live").live_truth().set_index(TIME)["solar_mw"].reindex(expected)
    if not np.isfinite(truth).all():
        raise ValueError("Live solar calibration requires complete settled generation through March 1")
    capacity = early["solar_installed_mw"].to_numpy()
    forecast = SolarForecast().fit_predict(
        replace(split, test_df=early.reset_index(drop=True)), {"solar_geometry": True},
    ) / capacity
    if not np.any(forecast > 0):
        return 1.0
    return float(forecast @ (truth.to_numpy() / capacity) / (forecast @ forecast))


class V2RSSolarLiveScale(SolarV2RS):
    name = "v2rs_solar_live_scale"
    DEFAULTS = SolarV2RS.DEFAULTS | {"solar_live_scale": False}

    def fit_predict(self, split, params):
        self._scale = live_scale(split) if params["solar_live_scale"] else 1.0
        return super().fit_predict(split, params)

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        if (
            self._scale == 1.0
            or day[TIME].iloc[0] < FIRST_SCORED_ADJUSTMENT
            or day["gate_utc"].iloc[0] < CALIBRATION_END
        ):
            return super().adjust_spread(split, params, day, spread, cutoff, extras)
        model = v2.fitted(cutoff, extras, strategy_v2.LAM)
        forecast = solar.forecast_mw(day, cutoff, extras) * self._scale
        forecast = np.clip(forecast, 0, day["solar_installed_mw"].to_numpy())
        delta_gw = (forecast - solar.v2_forecast_mw(day, model)) / 1000
        return spread + delta_gw * solar.price_per_gw(model)
