"""Daily wind residual correction from wind generation already settled at the gate."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from bot import _v2_core as v2, coastal_search, coastal_wind


def features(rows: pd.DataFrame) -> pd.DataFrame:
    """Build gate features from the previous day's six completed morning hours."""
    times = pd.DatetimeIndex(pd.to_datetime(rows["delivery_utc"], utc=True))
    days = times.floor("D")
    capacity = rows["wind_installed_mw"].to_numpy()
    forecast = rows["wind_da"].to_numpy() / capacity
    actual = rows["wind_mw"].to_numpy() / capacity
    f = pd.DataFrame({"day": days, "hour": times.hour, "forecast": forecast, "error": actual - forecast})
    current = f.groupby("day")["forecast"].mean()
    morning = f[f["hour"].between(6, 11)]
    summary = morning.groupby("day").agg(error=("error", "mean"), n=("error", "count"), forecast=("forecast", "mean"))
    trend = morning[morning.hour.ge(9)].groupby("day").error.mean() - morning[morning.hour.lt(9)].groupby("day").error.mean()
    summary["trend"] = trend
    summary = summary[summary.n.eq(6)].drop(columns="n")
    summary.index += pd.Timedelta(days=1)
    prior = summary.reindex(current.index)
    similarity = np.exp(-np.abs(current - prior.forecast) / 0.2)
    return pd.DataFrame({
        "morning_error": prior.error,
        "persistent_error": prior.error * similarity,
        "persistent_trend": prior.trend * similarity,
        "morning_error_x_level": prior.error * current,
    })


@lru_cache(maxsize=1)
def archive_features() -> pd.DataFrame:
    return features(v2.history_frame().reset_index())


@lru_cache(maxsize=12)
def fitted(cutoff: int, extras: bool) -> tuple[np.ndarray, np.ndarray]:
    residual = coastal_search.residuals(cutoff, extras)
    days = pd.to_datetime(v2.training_arrays()["t"][:len(residual)], utc=True).floor("D")
    errors = pd.Series(residual, index=days).groupby(level=0).agg(["mean", "count"])
    target = errors["mean"][errors["count"].eq(24)]
    design = archive_features().reindex(target.index)
    valid = design.notna().all(axis=1)
    if not valid.any():
        return np.zeros(design.shape[1]), np.zeros(design.shape[1])
    return coastal_wind.regression(design.loc[valid].to_numpy(), target.loc[valid].to_numpy())


def adjustment_mw(cutoff: int, extras: bool, state: pd.Series, capacity: np.ndarray) -> np.ndarray:
    values = state.to_numpy()
    if not np.isfinite(values).all():
        return np.zeros(len(capacity))
    center, weights = fitted(cutoff, extras)
    return capacity * ((values - center) @ weights)
