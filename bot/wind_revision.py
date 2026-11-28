"""Wind residuals from moves in forecast levels and timing across provider runs."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from bot import _v2_core as v2, coastal_search, coastal_wind, wind_power
from bot.features import PROVIDERS, RUN_LEADS_H

RUN_COLUMNS = tuple(f"wind_{provider}_l{lead}" for lead in RUN_LEADS_H for provider in PROVIDERS)
NEIGHBORHOOD = (-2, -1, 0, 1, 2)


def same_day_indices(timestamps: pd.DatetimeIndex, offsets: tuple[int, ...]) -> np.ndarray:
    """Look at adjacent forecast hours, repeating delivery-day edges."""
    day = timestamps.floor("D").asi8
    starts = np.r_[0, np.flatnonzero(day[1:] != day[:-1]) + 1]
    stops = np.r_[starts[1:], len(day)]
    low = np.repeat(starts, stops - starts)[:, None]
    high = np.repeat(stops - 1, stops - starts)[:, None]
    return np.clip(np.arange(len(day))[:, None] + np.asarray(offsets)[None, :], low, high)


def timing_component(revision: np.ndarray, ramp: np.ndarray, neighbors: np.ndarray) -> np.ndarray:
    """Project a revision onto the local derivative after removing level shifts."""
    shape = ramp[neighbors]
    updates = revision[neighbors]
    shape = shape - shape.mean(axis=1, keepdims=True)
    updates = updates - updates.mean(axis=1, keepdims=True)
    hours = (shape * updates).sum(axis=1) / ((shape ** 2).sum(axis=1) + 0.0025)
    return np.clip(hours, -3, 3) * ramp


def design(day: pd.DataFrame) -> np.ndarray:
    """Use three pre-gate wind runs and forecast-only neighboring products."""
    capacity = day["wind_installed_mw"].to_numpy()
    n = len(day)
    runs = day[list(RUN_COLUMNS)].to_numpy().reshape(n, 3, len(PROVIDERS)) / capacity[:, None, None]
    early, middle, late = np.moveaxis(runs, 1, 0)
    first = middle - early
    last = late - middle
    mid_shape = middle.mean(axis=1)
    late_shape = late.mean(axis=1)
    timestamps = pd.DatetimeIndex(day["delivery_utc"])
    neighbors = same_day_indices(timestamps, NEIGHBORHOOD)
    previous, following = neighbors[:, 1], neighbors[:, 3]
    mid_ramp = (mid_shape[following] - mid_shape[previous]) / 2
    late_ramp = (late_shape[following] - late_shape[previous]) / 2
    first_mean = first.mean(axis=1)
    last_mean = last.mean(axis=1)
    first_timing = timing_component(first_mean, mid_ramp, neighbors)
    last_timing = timing_component(last_mean, late_ramp, neighbors)
    sustained = (np.sign(first_mean) == np.sign(last_mean)) * last_mean
    return np.column_stack([
        first, last, sustained,
        last_mean * late_shape, last_mean * last.std(axis=1),
        last_mean[neighbors].mean(axis=1) - last_mean,
        last_timing, first_timing, late_ramp, late_ramp - mid_ramp,
    ])


@lru_cache(maxsize=1)
def training_features() -> np.ndarray:
    history = v2.history_frame()
    times = pd.to_datetime(v2.training_arrays()["t"], utc=True)
    return design(history.reset_index(names="delivery_utc"))[history.index.get_indexer(times)]


@lru_cache(maxsize=16)
def fitted(cutoff: int) -> tuple[np.ndarray, np.ndarray]:
    training = coastal_search.residuals(cutoff, True)
    features = training_features()[:len(training)]
    complete = np.isfinite(features).all(axis=1)
    return coastal_wind.regression(features[complete], training[complete])


def forecast_pair(day: pd.DataFrame, cutoff: int, extras: bool) -> tuple[np.ndarray, np.ndarray]:
    model = v2.fitted(cutoff, extras, wind_power.PENALTY)
    original = wind_power.v2_forecast_mw(day, model)
    if not extras or not all(c in day for c in RUN_COLUMNS) or day[list(RUN_COLUMNS)].isna().any().any():
        return original, original
    center, weights = fitted(cutoff)
    capacity = day["wind_installed_mw"].to_numpy()
    adjusted = original + capacity * ((design(day) - center) @ weights)
    return original, np.clip(adjusted, 0.0, capacity)
