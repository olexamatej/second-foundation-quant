"""Capacity-scaled wind forecast using gate-known fleet power and forecast revisions."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from bot import _v1_core as v1, _v2_core as v2
from bot.features import PROVIDERS

WIND = tuple(v2.TARGETS).index("wind")
PROVIDER_COLS = [f"wind_{provider}" for provider in PROVIDERS]
PENALTY = 50.0


def design(day: pd.DataFrame, revisions: bool):
    capacity = day["wind_installed_mw"].to_numpy(float)
    providers = np.clip(day[PROVIDER_COLS].to_numpy(float) / capacity[:, None], 0, 1)
    blend = np.clip(v2.with_da_view(day)["wind_da"].to_numpy(float) / capacity, 0, 1)

    # A cube root linearizes part of the turbine response. The aggregate fleet
    # proxy is dimensionless and does not estimate hub-height wind speed.
    cube_root = np.cbrt(blend)
    provider_proxy = np.cbrt(providers) - cube_root[:, None]
    day_id = day["delivery_utc"].dt.floor("D")
    by_day = pd.Series(blend, index=day.index).groupby(day_id, sort=False)
    previous = by_day.shift(1).to_numpy()
    following = by_day.shift(-1).to_numpy()
    ramp_in = blend - np.where(np.isnan(previous), blend, previous)
    ramp_out = np.where(np.isnan(following), blend, following) - blend
    disagreement = providers.std(axis=1)
    columns = [
        np.ones(len(day)), blend, cube_root, blend ** 2, disagreement, disagreement * blend,
        providers - blend[:, None], provider_proxy * blend[:, None], ramp_in, ramp_out,
    ]
    if revisions:
        revision = day["wind_rev"].to_numpy(float) / capacity
        prior = np.clip(blend - revision, 0, 1)
        columns += [revision, np.cbrt(blend) - np.cbrt(prior)]
    return np.column_stack(columns), blend, capacity


@lru_cache(maxsize=2)
def training_arrays(revisions: bool):
    history = v2.history_frame().reset_index()
    features, blend, capacity = design(history, revisions)
    residual = history["wind_mw"].to_numpy() / capacity - blend
    valid = np.isfinite(residual) & np.isfinite(features).all(axis=1)
    times = history.loc[valid, "delivery_utc"].dt.as_unit("ns").astype("int64").to_numpy()
    return times, features[valid], residual[valid]


@lru_cache(maxsize=8)
def fitted(cutoff: int, revisions: bool) -> np.ndarray:
    times, features, target = training_arrays(revisions)
    end = np.searchsorted(times, cutoff)
    if end == 0:
        return np.zeros(features.shape[1])
    past = features[:end]
    rms = np.sqrt(np.mean(past ** 2, axis=0))
    rms[rms == 0] = 1.0
    scaled = past / rms
    penalty = PENALTY * np.eye(scaled.shape[1])
    penalty[0, 0] = 0.0
    weights = np.linalg.solve(scaled.T @ scaled + penalty, scaled.T @ target[:end])
    return weights / rms


def has_revisions(day: pd.DataFrame) -> bool:
    return "wind_rev" in day and bool(day["wind_rev"].notna().all())


def forecast_mw(day: pd.DataFrame, cutoff: int) -> np.ndarray:
    """Predict available wind generation and bound output by installed capacity."""
    revisions = has_revisions(day)
    features, blend, capacity = design(day, revisions)
    return np.clip(blend + features @ fitted(cutoff, revisions), 0, 1) * capacity


def v2_forecast_mw(day: pd.DataFrame, model: dict) -> np.ndarray:
    day = v2.with_da_view(day)
    extras = [name for name in v2.EXTRA_COLS if name in model["I_names"]]
    features = v2.imbalance_features(day, extras)[model["I_names"]].to_numpy()
    return day["wind_da"].to_numpy() + 1000.0 * v1.ridge_predict(model["imb"][WIND], features)


def price_per_gw(model: dict) -> float:
    """Sensitivity of the final spread to the structural wind imbalance."""
    coefficients, _, scale = model["final"]
    return float(coefficients[-1] / scale[-1] * model["c"][WIND + 1])


def spread_adjustment(day: pd.DataFrame, cutoff: int, extras: bool, penalty: float) -> np.ndarray:
    model = v2.fitted(cutoff, extras, penalty)
    return (forecast_mw(day, cutoff) - v2_forecast_mw(day, model)) / 1000.0 * price_per_gw(model)


def recent_bias_mw(
    past_forecast: np.ndarray,
    past_actual: np.ndarray,
    past_capacity: np.ndarray,
    forecast: np.ndarray,
    capacity: np.ndarray,
) -> np.ndarray:
    """Correct recent capacity-factor bias with a slope shrunk toward zero."""
    past_level = (2 * past_forecast / past_capacity) - 1
    target_level = (2 * forecast / capacity) - 1
    design = np.column_stack([np.ones(len(past_level)), past_level])
    residual = (past_actual - past_forecast) / past_capacity
    # Three days of prior weight pull sparse estimates toward the archived model.
    weights = np.linalg.solve(design.T @ design + 72 * np.eye(2), design.T @ residual)
    return capacity * (weights[0] + target_level * weights[1])
