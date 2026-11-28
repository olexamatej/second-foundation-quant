"""Archive-only fitting of coastal wind response times and locations."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd

from bot import _v2_core as v2, coastal_wind, wind_power

EXTRA_SITES = {
    "Irish Sea": (53.80, -5.10),
    "Danish North Sea coast": (56.65, 8.05),
    "German Bight": (54.10, 8.10),
    "Southern Baltic coast": (54.60, 16.30),
    "New England coast": (41.60, -70.60),
    "British Columbia coast": (49.00, -125.70),
    "New Zealand Cook Strait": (-41.30, 174.60),
}
SITES = coastal_wind.SITES | EXTRA_SITES
RESPONSES = (
    (1.5, 18.0, 2.5),
    coastal_wind.DEFAULT_RESPONSE_HOURS,
    (6.0, 72.0, 10.0),
)


@dataclass(frozen=True)
class Recipe:
    site: str
    response_hours: tuple[float, float, float]


GRID = tuple(Recipe(site, response) for site in SITES for response in RESPONSES)
CHANNEL_BASE = Recipe(coastal_wind.CHANNEL, coastal_wind.DEFAULT_RESPONSE_HOURS)


@lru_cache(maxsize=len(GRID))
def training_features(recipe: Recipe) -> np.ndarray:
    history = v2.history_frame()
    features = coastal_wind.design(
        history.reset_index(names="delivery_utc"), SITES[recipe.site], recipe.response_hours,
    )
    timestamps = pd.to_datetime(v2.training_arrays()["t"], utc=True)
    return features[history.index.get_indexer(timestamps)]


@lru_cache(maxsize=1)
def archive_capacity() -> np.ndarray:
    timestamps = pd.to_datetime(v2.training_arrays()["t"], utc=True)
    return v2.history_frame()["wind_installed_mw"].reindex(timestamps).to_numpy()


@lru_cache(maxsize=12)
def residuals(cutoff: int, extras: bool) -> np.ndarray:
    payload = v2.training_arrays()
    end = np.searchsorted(payload["t"], cutoff)
    model = v2.fitted(cutoff, extras, wind_power.PENALTY)
    return 1000 * (
        payload["E"][:end, wind_power.WIND] - coastal_wind.native_forecast_rows(model, slice(end))
    ) / archive_capacity()[:end]


@lru_cache(maxsize=32)
def fitted(recipe: Recipe, cutoff: int, extras: bool) -> tuple[np.ndarray, np.ndarray]:
    target = residuals(cutoff, extras)
    return coastal_wind.regression(training_features(recipe)[:len(target)], target)


@lru_cache(maxsize=2)
def validation_blocks(extras: bool) -> list[tuple[int, slice, np.ndarray]]:
    """Archived wind residuals on blocked 2023 validation dates."""
    payload = v2.training_arrays()
    times = payload["t"]
    truth = payload["E"][:, wind_power.WIND]
    validation = []
    for begin in coastal_wind.SITE_FOLDS:
        start = pd.Timestamp(begin, tz="UTC")
        stop = min((start + pd.DateOffset(months=3)).value, coastal_wind.LOCATION_FIT_END)
        window = slice(np.searchsorted(times, start.value), np.searchsorted(times, stop))
        model = v2.fitted(start.value, extras, wind_power.PENALTY)
        native = coastal_wind.native_forecast_rows(model, window)
        validation.append((start.value, window, truth[window] - native))
    return validation


@lru_cache(maxsize=2)
def choose(extras: bool) -> tuple[Recipe, tuple[Recipe, ...]]:
    """Tune within expanding 2023 folds. Repeated winners carry more ensemble weight."""
    validation = validation_blocks(extras)
    capacity = archive_capacity()
    losses = {}
    for recipe in GRID:
        features = training_features(recipe)
        block = []
        for cutoff, window, error in validation:
            target = residuals(cutoff, extras)
            center, weights = coastal_wind.regression(features[:len(target)], target)
            adjustment = ((features[window] - center) @ weights) * capacity[window] / 1000
            block.append(float(np.mean(np.abs(adjustment - error))))
        losses[recipe] = block

    channel = min((r for r in GRID if r.site == coastal_wind.CHANNEL), key=lambda r: np.mean(losses[r]))
    winners = tuple(min(losses, key=lambda r: losses[r][i]) for i in range(len(validation)))
    return channel, winners


def adjusted_forecast(day: pd.DataFrame, cutoff: int, extras: bool, recipe_mode: str):
    if recipe_mode not in ("channel", "ensemble"):
        raise ValueError(f"Unknown coastal recipe: {recipe_mode}")
    model = v2.fitted(cutoff, extras, wind_power.PENALTY)
    original = wind_power.v2_forecast_mw(day, model)
    capacity = day["wind_installed_mw"].to_numpy()
    if cutoff < coastal_wind.LOCATION_FIT_END:
        configurations = (CHANNEL_BASE,)
    else:
        channel, ensemble = choose(extras)
        configurations = (channel,) if recipe_mode == "channel" else ensemble
    adjustment = np.zeros(len(day))
    for recipe, count in Counter(configurations).items():
        center, weights = fitted(recipe, cutoff, extras)
        shape = coastal_wind.design(day, SITES[recipe.site], recipe.response_hours)
        adjustment += count * ((shape - center) @ weights)
    corrected = original + capacity * adjustment / len(configurations)
    return original, np.clip(corrected, 0.0, capacity)
