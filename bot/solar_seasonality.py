"""Calendar correction to the v2 solar imbalance forecast."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from bot import _v1_core as v1, _v2_core as v2

SOLAR = tuple(v2.TARGETS).index("solar")
DAYLIGHT_MIN_MW = 1.0
MIN_OBSERVATIONS = 30


def calendar(timestamps) -> tuple[np.ndarray, np.ndarray]:
    dates = pd.DatetimeIndex(timestamps)
    year_length = np.where(dates.is_leap_year, 366, 365)
    phase = 2 * np.pi * (dates.dayofyear.to_numpy() - 1) / year_length
    return dates.hour.to_numpy(), np.column_stack([np.sin(phase), np.cos(phase)])


@lru_cache(maxsize=1)
def solar_training() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    timestamps = pd.to_datetime(v2.training_arrays()["t"], utc=True)
    history = v2.history_frame().reindex(timestamps)
    hour, annual = calendar(timestamps)
    capacity_gw = history["solar_installed_mw"].to_numpy() / 1000.0
    daylight = (history["solar_da"].to_numpy() >= DAYLIGHT_MIN_MW) & (capacity_gw > 0)
    return hour, annual, capacity_gw, daylight


@lru_cache(maxsize=8)
def fitted(cutoff: int, extras: bool, penalty: float) -> tuple[np.ndarray, np.ndarray]:
    """Fit annual terms by daylight hour, with the per-hour mean removed."""
    model = v2.fitted(cutoff, extras, penalty)
    training = v2.training_arrays()
    hour, annual, capacity, daylight = solar_training()
    available = np.flatnonzero((training["t"] < cutoff) & daylight)
    columns = [training["I_names"].index(name) for name in model["I_names"]]
    predicted = v1.ridge_predict(model["imb"][SOLAR], training["I"][np.ix_(available, columns)])
    error = (training["E"][available, SOLAR] - predicted) / capacity[available]
    coefficients = np.zeros((24, 2))
    centers = np.zeros((24, 2))
    for h in np.unique(hour[available]):
        mask = hour[available] == h
        if np.count_nonzero(mask) < MIN_OBSERVATIONS:
            continue
        features = annual[available[mask]]
        centers[h] = features.mean(axis=0)
        coefficients[h], *_ = np.linalg.lstsq(features - centers[h], error[mask] - error[mask].mean(), rcond=None)
    return coefficients, centers


def price_per_gw(model: dict) -> float:
    """Sensitivity of the final spread to the structural solar imbalance, in EUR/MWh per GW."""
    coefficients, _, scale = model["final"]
    return float(coefficients[-1] / scale[-1] * model["c"][SOLAR + 1])


def spread_adjustment(day: pd.DataFrame, cutoff: int, extras: bool, penalty: float) -> np.ndarray:
    """Apply the learned correction in hours with solar generation in the gate outlook."""
    hour, annual = calendar(day["delivery_utc"])
    coefficients, centers = fitted(cutoff, extras, penalty)
    solar_level = v2.with_da_view(day)["solar_da"].to_numpy()
    capacity_gw = day["solar_installed_mw"].to_numpy() / 1000.0
    bias = np.sum((annual - centers[hour]) * coefficients[hour], axis=1)
    imbalance_gw = np.where(solar_level >= DAYLIGHT_MIN_MW, bias * capacity_gw, 0.0)
    return imbalance_gw * price_per_gw(v2.fitted(cutoff, extras, penalty))
