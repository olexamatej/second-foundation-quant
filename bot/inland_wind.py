"""Land-only wind residual model based on boundary-layer mixing and sunset timing."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from bot import _v2_core as v2, coastal_search, coastal_wind, solar_geometry, wind_power

SITES = {
    "Central French plains": (47.5, 1.8),
    "North German Plain": (52.5, 11.5),
    "Western Poland": (52.0, 17.5),
    "Bohemia": (49.8, 15.0),
    "Pannonian Plain": (46.7, 20.0),
    "Central Iberian plateau": (40.3, -3.5),
    "Kansas Great Plains": (38.5, -98.0),
    "Argentine Pampas": (-35.7, -62.0),
    "Australian Riverina": (-34.5, 146.0),
    "South African Highveld": (-26.4, 28.3),
}
REFERENCE = "Central French plains"


def periodic_lag(values: np.ndarray, days: np.ndarray) -> np.ndarray:
    """Previous hour under the same day's periodic forcing assumption."""
    starts = np.r_[0, np.flatnonzero(days[1:] != days[:-1]) + 1]
    ends = np.r_[starts[1:] - 1, len(days) - 1]
    lag = np.roll(values, 1)
    lag[starts] = values[ends]
    return lag


def features(frame: pd.DataFrame, site: str) -> np.ndarray:
    day = v2.with_da_view(frame)
    timestamps = pd.DatetimeIndex(day["delivery_utc"])
    days = timestamps.floor("D").asi8
    latitude, longitude = SITES[site]
    angles = solar_geometry.solar_minutes(timestamps, solar_geometry.SUBHOUR_MINUTES)
    clear = np.maximum(solar_geometry.elevation_sine(angles, latitude, longitude), 0).mean(axis=1)
    gate_solar = day[coastal_wind.SOLAR_COLS].mean(axis=1).to_numpy() / day["solar_installed_mw"].to_numpy()
    transmission = np.clip(gate_solar / np.maximum(clear, 0.05), 0, 1)
    heating = clear * (0.2 + 0.8 * transmission)
    stored_heat = coastal_wind.periodic_response(heating, days, np.exp(-1 / 3))
    dark = clear == 0
    sunset = dark & ~periodic_lag(dark, days)
    forcing = np.where(sunset, periodic_lag(stored_heat, days), 0.0)
    coriolis = 2 * coastal_wind.EARTH_ROTATION * np.sin(np.deg2rad(latitude))
    jet = coastal_wind.periodic_response(forcing, days, np.exp(-1 / 6 - 1j * coriolis * 3600))
    wind_fraction = np.clip(day["wind_da"].to_numpy() / day["wind_installed_mw"].to_numpy(), 0, 1)
    weak_background = 1 / (1 + (wind_fraction / 0.3) ** 2)
    stable = dark * weak_background
    return np.column_stack([
        heating, stored_heat * wind_fraction, heating * weak_background,
        stored_heat * stable, jet.real * stable, jet.imag * stable,
    ])


@lru_cache(maxsize=len(SITES))
def training_features(site: str) -> np.ndarray:
    history = v2.history_frame()
    timestamps = pd.to_datetime(v2.training_arrays()["t"], utc=True)
    return features(history.reset_index(names="delivery_utc"), site)[history.index.get_indexer(timestamps)]


@lru_cache(maxsize=8)
def fitted(cutoff: int, extras: bool, site: str) -> tuple[np.ndarray, np.ndarray]:
    residual = coastal_search.residuals(cutoff, extras)
    return coastal_wind.regression(training_features(site)[:len(residual)], residual)


@lru_cache(maxsize=2)
def select_site(extras: bool) -> tuple[str, tuple[str, ...]]:
    blocks = coastal_search.validation_blocks(extras)
    capacity = coastal_search.archive_capacity()
    losses = {}
    for site in SITES:
        matrix = training_features(site)
        block_losses = []
        for cutoff, window, error in blocks:
            center, weights = fitted(cutoff, extras, site)
            correction = ((matrix[window] - center) @ weights) * capacity[window] / 1000
            block_losses.append(float(np.mean(np.abs(correction - error))))
        losses[site] = block_losses
    winner = min(SITES, key=lambda site: np.mean(losses[site]))
    folds = tuple(min(SITES, key=lambda site: losses[site][i]) for i in range(len(blocks)))
    return winner, folds


def forecast_pair(day: pd.DataFrame, cutoff: int, extras: bool) -> tuple[np.ndarray, np.ndarray]:
    site = select_site(extras)[0] if cutoff >= coastal_wind.LOCATION_FIT_END else REFERENCE
    baseline = v2.fitted(cutoff, extras, wind_power.PENALTY)
    original = wind_power.v2_forecast_mw(day, baseline)
    center, weights = fitted(cutoff, extras, site)
    capacity = day["wind_installed_mw"].to_numpy()
    adjusted = original + capacity * ((features(day, site) - center) @ weights)
    return original, np.clip(adjusted, 0, capacity)
