"""Gate-time wind bias from similar, fully settled archive days."""

from functools import lru_cache

import numpy as np
import pandas as pd

from bot import _v1_core as v1, _v2_core as v2, strategy_v2
from bot.features import PROVIDERS

HOURS = 24
ANALOG_COUNT = 30
HOUR_NS = pd.Timedelta(hours=1).value
WIND = tuple(v2.TARGETS).index("wind")
PROVIDER_COLS = [f"wind_{provider}" for provider in PROVIDERS]


def native_forecast_rows(model, payload, rows):
    columns = [payload["I_names"].index(name) for name in model["I_names"]]
    return v1.ridge_predict(model["imb"][WIND], payload["I"][rows][:, columns])



def complete_day(times: pd.DatetimeIndex) -> bool:
    return len(times) == HOURS and np.array_equal(times.hour, np.arange(HOURS)) and (
        times[-1] - times[0] == pd.Timedelta(hours=HOURS - 1)
    )


@lru_cache(maxsize=2)
def settled_days(extras: bool) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """One training row per day, with native errors evaluated out of sample."""
    payload = v2.training_arrays()
    times = pd.DatetimeIndex(pd.to_datetime(payload["t"], utc=True))
    history = v2.history_frame().reindex(times)
    latest = history[PROVIDER_COLS].to_numpy()
    capacity = history["wind_installed_mw"].to_numpy()
    truth = payload["E"][:, WIND]
    months = np.flatnonzero(np.r_[True, times.month[1:] != times.month[:-1], True])
    ends, curves, capacities, errors = [], [], [], []
    for start, stop in zip(months[1:-1], months[2:]):
        # A delivery month's first at-noon gate is on the prior UTC date.
        first_gate = times[start].normalize().replace(day=1).value - 12 * HOUR_NS
        reference = v2.fitted(first_gate, extras, strategy_v2.LAM)
        wind_error = truth[start:stop] - native_forecast_rows(reference, payload, slice(start, stop))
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


def level_adjustment_mw(day: pd.DataFrame, cutoff: int, extras: bool) -> float:
    times = pd.DatetimeIndex(day["delivery_utc"])
    if not complete_day(times):
        return 0.0
    providers = day[PROVIDER_COLS].to_numpy()
    capacity = day["wind_installed_mw"].mean()
    if not np.isfinite(providers).all() or not np.isfinite(capacity) or capacity <= 0:
        return 0.0
    past, target, scale = eligible_analogs(cutoff, extras)
    if len(past) < ANALOG_COUNT:
        return 0.0
    distance = np.sum(((past - level_design(providers, capacity)) / scale) ** 2, axis=1)
    neighbors = np.argsort(distance, kind="stable")[:ANALOG_COUNT]
    return float(capacity * target[neighbors].mean() * 0.5)


def spread_adjustment(brief, spreads) -> float:
    day = strategy_v2.day_frame(brief, spreads)
    if day is None:
        return 0.0
    gate = strategy_v2._gate(brief)
    cutoff = min(gate.value, int(v2.training_arrays()["t"].max()) + 1)
    extras = all(col in day and day[col].notna().all() for col in v2.EXTRA_COLS)
    offset = level_adjustment_mw(day, cutoff, extras)
    model = v2.fitted(cutoff, extras, strategy_v2.LAM)
    coefficients, _, scale = model["final"]
    price_per_gw = float(coefficients[-1] / scale[-1] * model["c"][WIND + 1])
    return offset * price_per_gw / 1000


def warm() -> None:
    cutoff = int(v2.training_arrays()["t"].max()) + 1
    for extras in (True, False):
        eligible_analogs(cutoff, extras)
