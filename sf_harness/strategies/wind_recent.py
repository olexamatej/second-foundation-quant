"""Wind bias calibration from only the outcomes available at each replay gate."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from bot import _v2_core as v2, strategy_v2, wind_power
from sf_harness.problems.market import TIME
from sf_harness.problems.solar import RenewableProblem
from sf_harness.strategies.wind_power import SolarV2RS, WindForecast

WINDOW = pd.Timedelta(days=14)
HOUR = pd.Timedelta(hours=1)


def gate_forecasts(split, original: np.ndarray) -> np.ndarray:
    """Return corrected MW, using earlier gate forecasts and settled wind labels."""
    test = split.test_df
    capacity = test["wind_installed_mw"].to_numpy()
    actual = test["wind_mw"].to_numpy()
    times = pd.DatetimeIndex(test[TIME])
    forecast = original.copy()
    for _, day in test.groupby(test[TIME].dt.floor("D"), sort=False):
        gate = day["gate_utc"].iloc[0]
        start = times.searchsorted(gate - WINDOW)
        end = times.searchsorted(gate - HOUR, side="right")
        past = slice(start, end)
        current = day.index.to_numpy()
        delta = wind_power.recent_bias_mw(original[past], actual[past], capacity[past], original[current], capacity[current])
        forecast[current] = np.clip(original[current] + delta, 0, capacity[current])
    return forecast


class WindRecentForecast(WindForecast):
    name = "wind_recent_forecast"
    DEFAULTS = {"wind_recent_bias": False}

    def fit_predict(self, split, params):
        original = super().fit_predict(split, WindForecast.DEFAULTS)
        return gate_forecasts(split, original) if params["wind_recent_bias"] else original


class V2RSWindRecent(SolarV2RS):
    name = "v2rs_wind_recent"
    DEFAULTS = SolarV2RS.DEFAULTS | {"wind_recent_bias": False}

    def fit_predict(self, split, params):
        self._adjustments = None
        if params["wind_recent_bias"]:
            test = split.test_df
            if "wind_mw" not in test:
                truth = RenewableProblem("wind_live", "wind").live_truth()
                test = test.merge(truth, on=TIME, how="left", validate="one_to_one")
                if not np.isfinite(test["wind_mw"]).all():
                    raise ValueError("Missing settled wind outcomes on the replay panel")
                split = replace(split, test_df=test)
            original = WindForecast().fit_predict(split, WindForecast.DEFAULTS)
            corrected = gate_forecasts(split, original)
            self._adjustments = pd.Series((corrected - original) / 1000.0, index=test[TIME])
        try:
            return super().fit_predict(split, params)
        finally:
            self._adjustments = None

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        spread = super().adjust_spread(split, params, day, spread, cutoff, extras)
        if self._adjustments is None:
            return spread
        model = v2.fitted(cutoff, extras, strategy_v2.LAM)
        return spread + self._adjustments.reindex(day[TIME]).to_numpy() * wind_power.price_per_gw(model)
