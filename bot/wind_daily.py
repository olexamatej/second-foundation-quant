"""Calibrate daily levels and intraday shape from gate-time wind outlooks."""

from functools import lru_cache

import numpy as np
import pandas as pd

from bot import _v1_core as v1, _v2_core as v2, coastal_wind, wind_power

HOURS = 24
ANALOG_COUNT = 30
HOUR_NS = pd.Timedelta(hours=1).value
MODES = np.arange(1, 7)
BASIS = np.sqrt(2 / HOURS) * np.cos(np.pi * (np.arange(HOURS)[:, None] + 0.5) * MODES / HOURS)


def complete_day(times: pd.DatetimeIndex) -> bool:
    return len(times) == HOURS and np.array_equal(times.hour, np.arange(HOURS)) and (
        times[-1] - times[0] == pd.Timedelta(hours=HOURS - 1)
    )


def design(providers: np.ndarray) -> np.ndarray:
    # Modes exclude the constant term, so even a provider's level bias cannot enter.
    return (BASIS.T @ providers).ravel() / 1000


@lru_cache(maxsize=2)
def settled_days(extras: bool) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """One training row per day, with native errors evaluated out of sample."""
    payload = v2.training_arrays()
    times = pd.DatetimeIndex(pd.to_datetime(payload["t"], utc=True))
    history = v2.history_frame().reindex(times)
    latest = history[wind_power.PROVIDER_COLS].to_numpy()
    capacity = history["wind_installed_mw"].to_numpy()
    truth = payload["E"][:, wind_power.WIND]
    months = np.flatnonzero(np.r_[True, times.month[1:] != times.month[:-1], True])
    ends, curves, capacities, errors = [], [], [], []
    for start, stop in zip(months[1:-1], months[2:]):
        # A delivery month's first at-noon gate is on the prior UTC date.
        first_gate = times[start].normalize().replace(day=1).value - 12 * HOUR_NS
        reference = v2.fitted(first_gate, extras, wind_power.PENALTY)
        wind_error = truth[start:stop] - coastal_wind.native_forecast_rows(reference, slice(start, stop))
        days = times[start:stop].normalize()
        boundaries = np.flatnonzero(np.r_[True, days[1:] != days[:-1], True])
        for left, right in zip(boundaries[:-1], boundaries[1:]):
            rows = slice(start + left, start + right)
            day_times = times[rows]
            day_providers = latest[rows]
            if complete_day(day_times) and np.isfinite(day_providers).all():
                ends.append(day_times[-1].value + HOUR_NS)
                curves.append(day_providers)
                capacities.append(capacity[rows].mean())
                errors.append(wind_error[left:right])
    return np.array(ends), np.array(curves), np.array(capacities), np.array(errors)


@lru_cache(maxsize=2)
def shape_training(extras: bool) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    ends, curves, _, errors = settled_days(extras)
    features = np.stack([design(curve) for curve in curves])
    targets = np.stack([error @ BASIS for error in errors])
    return ends, features, targets


@lru_cache(maxsize=32)
def fitted(cutoff: int, extras: bool):
    ends, features, target = shape_training(extras)
    count = np.searchsorted(ends, cutoff, side="right")
    if count < features.shape[1]:
        return None
    return v1.ridge_fit(features[:count], target[:count], wind_power.PENALTY)


def shape_adjustment_mw(day: pd.DataFrame, cutoff: int, extras: bool, original: np.ndarray) -> np.ndarray:
    times = pd.DatetimeIndex(day["delivery_utc"])
    if not complete_day(times):
        return np.zeros(len(day))
    providers = day[wind_power.PROVIDER_COLS].to_numpy()
    if not np.isfinite(providers).all():
        return np.zeros(len(day))
    calibration = fitted(cutoff, extras)
    if calibration is None:
        return np.zeros(len(day))
    correction = 1000 * (BASIS @ v1.ridge_predict(calibration, design(providers)))
    correction -= correction.mean()

    # Scale the entire profile to protect its sum. If native wind already lies
    # outside the fleet bounds, allow the correction only in the inward direction.
    capacity = day["wind_installed_mw"].to_numpy()
    margin = np.where(correction >= 0, np.maximum(capacity - original, 0), np.maximum(original, 0))
    allowed = np.divide(margin, np.abs(correction), out=np.ones_like(correction), where=correction != 0)
    return correction * min(1.0, allowed.min())


def level_design(providers: np.ndarray, capacity: float) -> np.ndarray:
    fractions = providers / capacity
    consensus = fractions.mean(axis=1)
    return np.array([consensus.mean(), np.ptp(consensus), fractions.mean(axis=0).std()])


@lru_cache(maxsize=2)
def level_training(extras: bool) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    ends, curves, capacities, errors = settled_days(extras)
    features = np.stack([level_design(curve, capacity) for curve, capacity in zip(curves, capacities)])
    return ends, features, 1000 * errors.mean(axis=1) / capacities


@lru_cache(maxsize=32)
def eligible_analogs(cutoff: int, extras: bool) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    ends, features, target = level_training(extras)
    count = np.searchsorted(ends, cutoff, side="right")
    past = features[:count]
    scale = past.std(axis=0) if count else np.ones(features.shape[1])
    return past, target[:count], np.where(scale > 0, scale, 1)


def level_adjustment_mw(day: pd.DataFrame, cutoff: int, extras: bool, _original: np.ndarray) -> float:
    times = pd.DatetimeIndex(day["delivery_utc"])
    if not complete_day(times):
        return 0.0
    providers = day[wind_power.PROVIDER_COLS].to_numpy()
    capacity = day["wind_installed_mw"].mean()
    if not np.isfinite(providers).all() or not np.isfinite(capacity) or capacity <= 0:
        return 0.0
    past, target, scale = eligible_analogs(cutoff, extras)
    if len(past) < ANALOG_COUNT:
        return 0.0
    distance = np.sum(((past - level_design(providers, capacity)) / scale) ** 2, axis=1)
    neighbors = np.argsort(distance, kind="stable")[:ANALOG_COUNT]
    return float(capacity * target[neighbors].mean() * 0.5)


def mean_adjustment_mw(day: pd.DataFrame, cutoff: int, extras: bool, _original: np.ndarray) -> float:
    times = pd.DatetimeIndex(day["delivery_utc"])
    if not complete_day(times):
        return 0.0
    _, errors, _ = eligible_analogs(cutoff, extras)
    capacity = day["wind_installed_mw"].mean()
    if len(errors) < ANALOG_COUNT or not np.isfinite(capacity) or capacity <= 0:
        return 0.0
    return float(capacity * errors.mean() * 0.5)
