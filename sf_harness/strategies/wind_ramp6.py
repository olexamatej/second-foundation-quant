"""Experimental six-hour wind trajectory over the current ``bot.strategy``.

Two gate-known inputs augment only the native wind imbalance ridge: the six-hour
DA-blend ramp and its interaction with DA wind capacity factor. All other model
and execution components remain the active bot's. Default is exactly active;
this module is never selected by the production bot.
"""
from __future__ import annotations

from functools import lru_cache
from unittest.mock import patch

import numpy as np
import pandas as pd

from bot import _v1_core as v1, _v2_core as core
from sf_harness.strategies.live_bots import BotOrders

WIND = list(core.TARGETS).index("wind")
FEATURES = ("wind_da_ramp6", "wind_ramp6_cf")


def wind_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Finite GW/dimensionless features from the opening outlook only."""
    day = core.with_da_view(frame)
    times = pd.DatetimeIndex(pd.to_datetime(day["delivery_utc"], utc=True))
    hours = times.hour.to_numpy()
    capacity = day["wind_installed_mw"].to_numpy(float)
    cf = day["wind_da"].to_numpy(float) / capacity
    blend = pd.Series(day["wind_da"].to_numpy(float) / 1000.0, index=times)
    ramp = blend.groupby(times.normalize()).diff(6).to_numpy(float)
    # Night hours have no complete same-day six-hour trajectory and are off in
    # the active strategy. Zero-fill them without borrowing a previous day's
    # forecast, whose live availability at the gate is not guaranteed.
    ramp = np.where(hours >= 6, ramp, 0.0)
    return pd.DataFrame({
        "wind_da_ramp6": ramp,
        "wind_ramp6_cf": ramp * cf,
    }, index=day.index)


@lru_cache(maxsize=1)
def archive_features() -> pd.DataFrame:
    return wind_features(core.history_frame())


def augmented_fitted(cutoff_ns: int, extras: bool, lam: float, base_fitted) -> dict:
    """Refit only wind with current inputs + two six-hour trajectory inputs."""
    base = base_fitted(cutoff_ns, extras, lam)
    arrays = core.training_arrays()
    before = arrays["t"] < cutoff_ns
    indices = [arrays["I_names"].index(name) for name in base["I_names"]]
    current = arrays["I"][:, indices]
    extra = archive_features().reindex(
        pd.DatetimeIndex(pd.to_datetime(arrays["t"], utc=True))
    ).to_numpy(float)
    if not np.isfinite(extra[before]).all():
        raise ValueError("Incomplete six-hour wind trajectory inputs")
    wind = v1.ridge_fit(
        np.column_stack((current[before], extra[before])), arrays["E"][before, WIND], lam
    )
    return {**base, "wind_ramp6": wind}


class WindRamp6(BotOrders):
    DEFAULTS = {"wind_ramp6": False}

    def __init__(self):
        super().__init__("active")
        self.name = "wind_ramp6"

    def fit_predict(self, split, params):
        if not params.get("wind_ramp6", False):
            return super().fit_predict(split, {})
        base_fitted, base_predict = core.fitted, core.predict

        def fitted(cutoff_ns, extras, lam):
            return augmented_fitted(cutoff_ns, extras, lam, base_fitted)

        def predict(model, day):
            s_hat, d_hat = base_predict(model, day)
            wind = model.get("wind_ramp6")
            if wind is None:
                return s_hat, d_hat
            columns = [c for c in core.EXTRA_COLS if c in model["I_names"]]
            current = core.imbalance_features(core.with_da_view(day), columns)
            current = current.reindex(columns=model["I_names"]).to_numpy(float)
            old = v1.ridge_predict(model["imb"][WIND], current)
            new = v1.ridge_predict(
                wind, np.column_stack((current, wind_features(day).to_numpy(float)))
            )
            # Preserve the existing structural mapping; change only its wind
            # input. The final ridge is linear in s_struct.
            beta, _, scale = model["final"]
            derivative = model["c"][WIND + 1] * beta[-1] / scale[-1]
            return s_hat + derivative * (new - old), d_hat

        with patch.object(core, "fitted", fitted), patch.object(core, "predict", predict):
            return super().fit_predict(split, {})


strategy = WindRamp6()
