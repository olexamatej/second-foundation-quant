"""Apply a physical forecast substitution to the frozen mature-curve price component."""

from functools import lru_cache
from pathlib import Path

import numpy as np

from bot.impact import clear
from research.grid_model.panel import curves_for_day
from sf_harness.strategies.grid_fit import TARGET_HATS


@lru_cache(maxsize=1)
def _curves(feeds, days):
    return [curve for day in days for curve in curves_for_day(feeds, day)]


def reprice_slot(frame, feeds, target, new_forecast):
    """Keep the historical merit-order rule while changing one physical input.

    The learned source correction is expressed relative to the frozen forecast.
    Apply that difference to the original ensemble net MW used when replicating
    each historical auction. Zero correction gives the original gate inputs.
    """
    sign = {"demand_mw": 1, "solar_mw": -1, "wind_mw": -1}.get(target)
    if sign is None:
        return frame.copy()
    expected = {kind: frame[[f"{kind}_forecaster_{i}" for i in range(1, 5)]].mean(axis=1).to_numpy()
                for kind in ("load", "solar", "wind")}
    if hasattr(new_forecast, "reindex"):
        new_forecast = new_forecast.reindex(frame.index)
    difference = np.asarray(new_forecast) - frame[TARGET_HATS[target]].to_numpy()
    if not np.isfinite(difference).all():
        raise ValueError("A curve transfer needs a complete gate forecast for every replayed hour.")
    net = expected["load"] - expected["solar"] - expected["wind"] + sign * difference
    days = tuple(frame.index[::24].strftime("%Y-%m-%d"))
    curves = _curves(Path(feeds), days)
    gate = frame.copy()
    for lag in (2, 7):
        result = np.full(len(frame), np.nan)
        for i in range(24 * lag, len(frame)):
            previous = i - 24 * lag
            delta = net[i] - net[previous]
            price, supply, demand = curves[previous]
            forecast, _ = clear(price, supply + max(-delta, 0), demand + max(delta, 0))
            result[i] = forecast if np.isfinite(forecast) else frame.price_cap.iat[i]
        gate[f"merit_shift_{lag}d"] = result
    return gate
