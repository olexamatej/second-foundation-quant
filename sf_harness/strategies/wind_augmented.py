"""Experimental wind-only feature augmentation over the current ``bot.strategy``.

Adds four gate-known nonlinear/time-shape inputs to the existing wind imbalance ridge:
provider range, range × DA capacity factor, hourly DA ramp, and ramp × capacity factor.
The other imbalance heads, structural-price fit, final spread/DA ridges, drift and execution
remain the current model's. The additional wind prediction enters s_struct before the final
spread ridge; D-hat is unchanged. No research prediction vector or live wind label is read.

Default is exactly live_bots:active. This module is never selected by the production bot.
"""
from __future__ import annotations

from functools import lru_cache
from unittest.mock import patch

import numpy as np
import pandas as pd

from bot import _v1_core as v1, _v2_core as core, strategy_v2 as v2
from sf_harness.strategies.live_bots import BotOrders

WIND = list(core.TARGETS).index("wind")
FEATURES = ("wind_provider_range", "wind_range_cf", "wind_da_ramp", "wind_ramp_cf")


def wind_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Four finite GW/dimensionless features from the opening outlook only."""
    day = core.with_da_view(frame)
    providers = day[[f"wind_forecaster_{i}" for i in range(1, 5)]].to_numpy(float) / 1000.0
    spread = providers.max(axis=1) - providers.min(axis=1)
    capacity = day["wind_installed_mw"].to_numpy(float)
    cf = day["wind_da"].to_numpy(float) / capacity
    times = pd.DatetimeIndex(pd.to_datetime(day["delivery_utc"], utc=True))
    blend = pd.Series(day["wind_da"].to_numpy(float) / 1000.0, index=times)
    ramp = blend.groupby(times.normalize()).diff().fillna(0.0).to_numpy()
    return pd.DataFrame({
        "wind_provider_range": spread,
        "wind_range_cf": spread * cf,
        "wind_da_ramp": ramp,
        "wind_ramp_cf": ramp * cf,
    }, index=day.index)


@lru_cache(maxsize=1)
def archive_features() -> pd.DataFrame:
    return wind_features(core.history_frame())


def augmented_fitted(cutoff_ns: int, extras: bool, lam: float, base_fitted) -> dict:
    """Refit only wind with current inputs + four features; preserve all other fitted pieces."""
    base = base_fitted(cutoff_ns, extras, lam)
    arrays = core.training_arrays()
    before = arrays["t"] < cutoff_ns
    indices = [arrays["I_names"].index(name) for name in base["I_names"]]
    current = arrays["I"][:, indices]
    extra = archive_features().reindex(pd.DatetimeIndex(pd.to_datetime(arrays["t"], utc=True))).to_numpy(float)
    if not np.isfinite(extra[before]).all():
        raise ValueError("Incomplete wind augmentation inputs")
    wind = v1.ridge_fit(
        np.column_stack((current[before], extra[before])), arrays["E"][before, WIND], lam
    )
    return {**base, "wind_augmented": wind}


class WindAugmented(BotOrders):
    DEFAULTS = {"wind_augmented": False}

    def __init__(self):
        super().__init__("active")
        self.name = "wind_augmented"

    def fit_predict(self, split, params):
        if not params.get("wind_augmented", False):
            return super().fit_predict(split, {})
        base_fitted, base_predict = core.fitted, core.predict

        def fitted(cutoff_ns, extras, lam):
            return augmented_fitted(cutoff_ns, extras, lam, base_fitted)

        def predict(model, day):
            s_hat, d_hat = base_predict(model, day)
            wind = model.get("wind_augmented")
            if wind is None:
                return s_hat, d_hat
            columns = [c for c in core.EXTRA_COLS if c in model["I_names"]]
            current = core.imbalance_features(core.with_da_view(day), columns)
            current = current.reindex(columns=model["I_names"]).to_numpy(float)
            old = v1.ridge_predict(model["imb"][WIND], current)
            new = v1.ridge_predict(wind, np.column_stack((current, wind_features(day).to_numpy(float))))
            # core.predict's final ridge is linear in s_struct. Apply exactly its wind delta;
            # all other structural terms and the DA prediction remain bit-for-bit unchanged.
            beta, _, scale = model["final"]
            derivative = model["c"][WIND + 1] * beta[-1] / scale[-1]
            return s_hat + derivative * (new - old), d_hat

        with patch.object(core, "fitted", fitted), patch.object(core, "predict", predict):
            return super().fit_predict(split, {})


strategy = WindAugmented()
