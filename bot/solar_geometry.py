"""Hourly potential solar generation from fitted daylight geometry and provider forecasts."""

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache

import numpy as np
import pandas as pd
from bot import _v1_core as v1, _v2_core as v2
from bot.features import PROVIDERS, load_category

# Roughly one full seasonal cycle predates the first scored archive fold.
GEOMETRY_TRAIN_END = pd.Timestamp("2024-01-01", tz="UTC").value
SUBHOUR_MINUTES = (7.5, 22.5, 37.5, 52.5)
PROVIDER_COLS = [f"solar_{provider}" for provider in PROVIDERS]
SOLAR = tuple(v2.TARGETS).index("solar")


def solar_minutes(timestamps: Sequence, offsets: tuple[float, ...]) -> tuple[np.ndarray, np.ndarray]:
    """NOAA fractional-year approximation, evaluated at each subinterval midpoint."""
    t = pd.DatetimeIndex(pd.to_datetime(timestamps, utc=True))
    minute = (t.hour.to_numpy() * 60 + t.minute.to_numpy())[:, None] + np.asarray(offsets)
    days = (t.dayofyear.to_numpy() - 1)[:, None]
    year = np.where(t.is_leap_year, 366, 365)[:, None]
    phase = 2 * np.pi / year * (days + minute / 1440 - 0.5)
    sin, cos = np.sin, np.cos
    eqtime = 229.18 * (0.000075 + 0.001868 * cos(phase) - 0.032077 * sin(phase)
                      - 0.014615 * cos(2 * phase) - 0.040849 * sin(2 * phase))
    declination = (0.006918 - 0.399912 * cos(phase) + 0.070257 * sin(phase)
                   - 0.006758 * cos(2 * phase) + 0.000907 * sin(2 * phase)
                   - 0.002697 * cos(3 * phase) + 0.001480 * sin(3 * phase))
    return declination, np.deg2rad((minute + eqtime) / 4 - 180)


def elevation_sine(angles: tuple[np.ndarray, np.ndarray], latitude: float, longitude: float) -> np.ndarray:
    declination, hour_angle = angles
    lat = np.deg2rad(latitude)
    return np.sin(lat) * np.sin(declination) + np.cos(lat) * np.cos(declination) * np.cos(
        hour_angle + np.deg2rad(longitude)
    )


def projected_sun(angles: tuple[np.ndarray, np.ndarray], site: tuple[float, ...]) -> np.ndarray:
    latitude, longitude, horizon = site
    horizon_sine = np.sin(np.deg2rad(horizon))
    return np.clip((elevation_sine(angles, latitude, longitude) - horizon_sine) / (1 - horizon_sine), 0, 1)


@lru_cache(maxsize=1)
def quarter_hour_truth() -> pd.DataFrame:
    return load_category(v2._archive(), "base_truth_15m")[["delivery_utc", "solar_mw"]]


@lru_cache(maxsize=4)
def fit_geometry(cutoff: int) -> tuple[tuple[float, ...], float, float]:
    """Fit effective horizon crossings, then an upper-quantile fleet capacity factor."""
    from scipy.optimize import least_squares, minimize

    end = pd.Timestamp(cutoff - pd.Timedelta(minutes=15).value, tz="UTC")
    truth = quarter_hour_truth()
    active = truth.loc[truth["delivery_utc"].le(end) & truth["solar_mw"].gt(10), "delivery_utc"]
    edges = active.groupby(active.dt.floor("D")).agg(["min", "max"])
    if len(edges) < 30:
        return (50.0, 0.0, -1.0), 1.0, 1.5
    angles = solar_minutes(pd.concat([edges["min"], edges["max"]]), (7.5,))

    def edge_residual(site):
        lat, lon, horizon = site
        return (elevation_sine(angles, lat, lon) - np.sin(np.deg2rad(horizon))).ravel()

    site = tuple(least_squares(
        edge_residual, [50, 0, -1], bounds=([20, -45, -5], [70, 45, 5]), loss="soft_l1", f_scale=0.006,
    ).x)
    history = v2.history_frame()
    hourly = history.loc[history.index < pd.Timestamp(cutoff, tz="UTC"), ["solar_mw", "solar_installed_mw"]]
    valid = hourly["solar_mw"].notna() & hourly["solar_installed_mw"].gt(0)
    hourly = hourly.loc[valid]
    observed = (hourly["solar_mw"] / hourly["solar_installed_mw"]).to_numpy()
    sun = projected_sun(solar_minutes(hourly.index, SUBHOUR_MINUTES), site)

    def quantile_loss(shape):
        gain, power = shape
        error = observed - np.minimum(1.0, gain * np.mean(sun ** power, axis=1))
        return np.maximum(0.95 * error, -0.05 * error).mean()

    gain, power = minimize(
        quantile_loss, [1.25, 1.4], method="Powell", bounds=[(0.5, 3.0), (0.5, 3.0)],
    ).x
    return site, float(gain), float(power)


def design(day: pd.DataFrame, geometry: tuple, revisions: bool):
    site, gain, power = geometry
    sun = projected_sun(solar_minutes(day["delivery_utc"], SUBHOUR_MINUTES), site)
    envelope = np.minimum(1.0, gain * np.mean(sun ** power, axis=1))
    capacity = day["solar_installed_mw"].to_numpy(float)
    forecasts = day[PROVIDER_COLS].to_numpy(float) / capacity[:, None]
    blend = v2.with_da_view(day)["solar_da"].to_numpy(float) / capacity
    active = (envelope > 0) | (forecasts.max(axis=1) > 0)
    scale = np.maximum(envelope, 0.05)
    index = np.clip(blend / scale, 0.0, 2.0)
    deviations = (forecasts - blend[:, None]) / scale[:, None]
    columns = [
        np.ones(len(day)), index, index ** 2, envelope, index * envelope,
        forecasts.std(axis=1) / scale, deviations, deviations * index[:, None],
        sun[:, -1] - sun[:, 0],
    ]
    if revisions:
        revision = day["solar_rev"].to_numpy(float) / (capacity * scale)
        columns += [revision, revision * index]
    features = np.column_stack(columns) * scale[:, None] * active[:, None]
    return features, blend, capacity, active


@lru_cache(maxsize=4)
def training_arrays(geometry: tuple, revisions: bool):
    history = v2.history_frame().reset_index()
    features, blend, capacity, active = design(history, geometry, revisions)
    residual = history["solar_mw"].to_numpy() / capacity - blend
    valid = active & np.isfinite(residual) & np.isfinite(features).all(axis=1)
    times = history.loc[valid, "delivery_utc"].dt.as_unit("ns").astype("int64").to_numpy()
    return times, features[valid], residual[valid]


@lru_cache(maxsize=8)
def fitted(cutoff: int, revisions: bool):
    geometry = fit_geometry(min(GEOMETRY_TRAIN_END, cutoff))
    times, features, target = training_arrays(geometry, revisions)
    end = np.searchsorted(times, cutoff)
    if end < 30:
        return geometry, np.zeros(features.shape[1])
    fit = features[:end]
    # Scale without centering so the envelope column can learn a daylight-weighted bias.
    rms = np.sqrt(np.mean(fit ** 2, axis=0))
    rms[rms == 0] = 1.0
    normalized = fit / rms
    weights = np.linalg.solve(
        normalized.T @ normalized + 50.0 * np.eye(normalized.shape[1]), normalized.T @ target[:end],
    )
    return geometry, weights / rms


def forecast_mw(day: pd.DataFrame, cutoff: int, revisions: bool) -> np.ndarray:
    """Predict hourly generation in MW, physically bounded by installed capacity."""
    geometry, weights = fitted(cutoff, revisions)
    features, blend, capacity, active = design(day, geometry, revisions)
    return np.where(active, np.clip(blend + features @ weights, 0.0, 1.0) * capacity, 0.0)


def v2_forecast_mw(day: pd.DataFrame, model: dict) -> np.ndarray:
    day = v2.with_da_view(day)
    extras = [name for name in v2.EXTRA_COLS if name in model["I_names"]]
    features = v2.imbalance_features(day, extras)[model["I_names"]].to_numpy()
    imbalance = v1.ridge_predict(model["imb"][SOLAR], features)
    return day["solar_da"].to_numpy() + 1000.0 * imbalance


def price_per_gw(model: dict) -> float:
    """Sensitivity of the final spread to the structural solar imbalance."""
    coefficients, _, scale = model["final"]
    return float(coefficients[-1] / scale[-1] * model["c"][SOLAR + 1])


def spread_adjustment(day: pd.DataFrame, cutoff: int, extras: bool, penalty: float) -> np.ndarray:
    model = v2.fitted(cutoff, extras, penalty)
    proposed = forecast_mw(day, cutoff, extras)
    old = v2_forecast_mw(day, model)
    return (proposed - old) / 1000.0 * price_per_gw(model)
