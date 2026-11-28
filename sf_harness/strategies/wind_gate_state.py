"""Replay wind's gate-time morning error as a daily level correction."""

from __future__ import annotations

import numpy as np
import pandas as pd

from bot import _v2_core as v2, wind_gate_state, wind_power
from sf_harness.problems.market import TIME
from sf_harness.problems.solar import RenewableProblem
from sf_harness.strategies.wind_power import SolarV2RS, WindForecast

STATE_COLUMNS = [TIME, "wind_da", "wind_installed_mw", "wind_mw"]


def state_from_split(split) -> pd.DataFrame:
    test = split.test_df
    if "wind_mw" not in test:
        truth = RenewableProblem("wind_live", "wind").live_truth()
        test = test.merge(truth, on=TIME, how="left", validate="one_to_one")
    # The source includes later rows for replay, but features pair D only with D-1 06–11 UTC.
    observed = pd.concat([split.train_df[STATE_COLUMNS], test[STATE_COLUMNS]], ignore_index=True)
    return wind_gate_state.features(observed)


def correction(state: pd.DataFrame, day: pd.DataFrame, cutoff: int, extras: bool) -> np.ndarray:
    gate = day["gate_utc"].iloc[0]
    delivery = day[TIME].iloc[0].floor("D")
    if gate != delivery - pd.Timedelta(hours=12):
        return np.zeros(len(day))
    return wind_gate_state.adjustment_mw(cutoff, extras, state.loc[delivery],
                                         day["wind_installed_mw"].to_numpy())


class WindGateStateForecast(WindForecast):
    name = "wind_gate_state_forecast"
    DEFAULTS = {"wind_gate_state": False}

    def fit_predict(self, split, params):
        original = super().fit_predict(split, WindForecast.DEFAULTS)
        if not params["wind_gate_state"]:
            return original
        test, state = split.test_df, state_from_split(split)
        training_end = int(v2.training_arrays()["t"].max()) + 1
        for _, day in test.groupby(test[TIME].dt.floor("D"), sort=False):
            cutoff = min(day["gate_utc"].iloc[0].value, training_end)
            extras = all(c in day and day[c].notna().all() for c in v2.EXTRA_COLS)
            delta = correction(state, day, cutoff, extras)
            original[day.index] = np.clip(original[day.index] + delta, 0, day["wind_installed_mw"].to_numpy())
        return original


class V2RSWindGateState(SolarV2RS):
    name = "v2rs_wind_gate_state"
    DEFAULTS = SolarV2RS.DEFAULTS | WindGateStateForecast.DEFAULTS

    def fit_predict(self, split, params):
        self._wind_state = state_from_split(split) if params["wind_gate_state"] else None
        try:
            return super().fit_predict(split, params)
        finally:
            self._wind_state = None

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        spread = super().adjust_spread(split, params, day, spread, cutoff, extras)
        if self._wind_state is None:
            return spread
        model = v2.fitted(cutoff, extras, wind_power.PENALTY)
        delta = correction(self._wind_state, day, cutoff, extras)
        return spread + delta * wind_power.price_per_gw(model) / 1000
