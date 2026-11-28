"""Location-conditioned coastal wind residual model with gate-known inputs."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from bot import _v1_core as v1, _v2_core as v2, solar_geometry, wind_power
from bot.features import PROVIDERS

CHANNEL = "English Channel"
SITES = {
    CHANNEL: (49.53, -2.36),
    "Eastern Scotland": (56.50, -2.36),
    "Dutch North Sea coast": (52.00, 4.00),
    "Galicia": (43.35, -8.40),
    "Bay of Biscay": (47.25, -2.36),
    "Gulf of Lion": (43.25, 5.00),
    "Oregon coast": (44.60, -124.10),
    "Central Chile coast": (-33.00, -71.60),
    "South Africa west coast": (-33.10, 18.00),
}
CLOCK_CONTROL = "Channel latitude, Chile clock"
COORDINATES = SITES | {CLOCK_CONTROL: (SITES[CHANNEL][0], SITES["Central Chile coast"][1])}
SOLAR_COLS = [f"solar_{provider}" for provider in PROVIDERS]
EARTH_ROTATION = 7.292115e-5  # rad/s
SITE_FOLDS = ("2023-04-01", "2023-07-01", "2023-10-01")
LOCATION_FIT_END = pd.Timestamp("2023-12-31T12:00Z").value  # First scored year's opening gate.
RIDGE = 100.0
DEFAULT_RESPONSE_HOURS = (3.0, 36.0, 5.0)


def thermal_response(forcing: np.ndarray, days: np.ndarray, decay: complex, initial: np.ndarray) -> np.ndarray:
    """Step a driven first-order response without borrowing from another day's outlook."""
    result = np.empty(len(forcing), dtype=np.result_type(decay, forcing))
    for i, value in enumerate(forcing):
        previous = initial[i] if i == 0 or days[i] != days[i - 1] else result[i - 1]
        result[i] = decay * previous + (1 - abs(decay)) * value
    return result


def periodic_response(forcing: np.ndarray, days: np.ndarray, decay: complex) -> np.ndarray:
    """Use the gate-known daily forcing as the prior day's boundary condition."""
    stops = np.r_[np.flatnonzero(days[1:] != days[:-1]) + 1, len(days)]
    lengths = np.diff(np.r_[0, stops])
    from_cold = thermal_response(forcing, days, decay, np.zeros(len(forcing)))
    boundary = from_cold[stops - 1] / (1 - decay ** lengths)
    return thermal_response(forcing, days, decay, np.repeat(boundary, lengths))


def design(
    frame: pd.DataFrame,
    site: str | tuple[float, float],
    response_hours: tuple[float, float, float] = DEFAULT_RESPONSE_HOURS,
) -> np.ndarray:
    """Scale the coastal signal by regional insolation and forecast background wind."""
    day = v2.with_da_view(frame)
    stamps = pd.DatetimeIndex(day["delivery_utc"])
    days = stamps.floor("D").asi8
    count = len(day)
    wind = np.clip(day["wind_da"].to_numpy() / day["wind_installed_mw"].to_numpy(), 0, 1)
    weak_background = 1.0 / (1.0 + (wind / 0.2) ** 2)
    if site == "UTC calendar":
        phase = 2 * np.pi * (stamps.dayofyear.to_numpy() - 1) / np.where(stamps.is_leap_year, 366, 365)
        clock = 2 * np.pi * (stamps.hour.to_numpy() + 0.5) / 24
        harmonic = np.column_stack([np.sin(clock), np.cos(clock), np.sin(2 * clock), np.cos(2 * clock)])
        season = np.column_stack([np.ones(count), np.sin(phase), np.cos(phase)])
        return (harmonic[:, :, None] * season[:, None, :] * weak_background[:, None, None]).reshape(count, -1)

    lat, lon = COORDINATES[site] if isinstance(site, str) else site
    angles = solar_geometry.solar_minutes(stamps, solar_geometry.SUBHOUR_MINUTES)
    clear = np.maximum(solar_geometry.elevation_sine(angles, lat, lon), 0).mean(axis=1)
    solar_level = day[SOLAR_COLS].mean(axis=1).to_numpy() / day["solar_installed_mw"].to_numpy()
    cloud_transmission = np.clip(solar_level / np.maximum(clear, 0.05), 0, 1)
    absorbed = clear * (0.2 + 0.8 * cloud_transmission)
    land_hours, water_hours, drag_hours = response_hours
    land = periodic_response(absorbed, days, np.exp(-1 / land_hours))
    water = periodic_response(absorbed, days, np.exp(-1 / water_hours))
    contrast = land - water
    coriolis = 2 * EARTH_ROTATION * np.sin(np.deg2rad(lat))
    rotary_decay = np.exp(-1 / drag_hours - 1j * coriolis * 3600)
    breeze = periodic_response(contrast, days, rotary_decay)
    # Components are in an unspecified cross-shore frame. The wind fleet's sign and exposure are fitted.
    stability = np.maximum(-contrast, 0)
    return np.column_stack([
        contrast, contrast * weak_background, breeze.real * weak_background,
        breeze.imag * weak_background, stability * weak_background, land * wind,
    ])


@lru_cache(maxsize=len(COORDINATES) + 1)
def training_features(site: str) -> tuple[np.ndarray, np.ndarray]:
    history = v2.history_frame()
    timestamps = pd.to_datetime(v2.training_arrays()["t"], utc=True)
    features = design(history.reset_index(names="delivery_utc"), site)
    return features[history.index.get_indexer(timestamps)], history["wind_installed_mw"].reindex(timestamps).to_numpy()


def native_forecast_rows(model: dict, rows) -> np.ndarray:
    payload = v2.training_arrays()
    names = payload["I_names"]
    columns = [names.index(name) for name in model["I_names"]]
    return v1.ridge_predict(model["imb"][wind_power.WIND], payload["I"][rows][:, columns])


def regression(features: np.ndarray, target: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    center = features.mean(axis=0)
    centered = features - center
    scale = np.sqrt(np.mean(centered ** 2, axis=0))
    scale[scale == 0] = 1.0
    standardized = centered / scale
    gram = standardized.T @ standardized + RIDGE * np.eye(features.shape[1])
    weights = np.linalg.solve(gram, standardized.T @ target) / scale
    return center, weights


@lru_cache(maxsize=24)
def fitted(cutoff: int, extras: bool, site: str) -> tuple[np.ndarray, np.ndarray]:
    payload = v2.training_arrays()
    end = np.searchsorted(payload["t"], cutoff)
    features, capacity = training_features(site)
    model = v2.fitted(cutoff, extras, wind_power.PENALTY)
    wind_residual = payload["E"][:end, wind_power.WIND] - native_forecast_rows(model, slice(end))
    return regression(features[:end], 1000 * wind_residual / capacity[:end])


@lru_cache(maxsize=2)
def select_site(extras: bool) -> tuple[str, tuple[str, ...]]:
    """Choose from fixed coastal sites using only expanding 2023 folds."""
    times = v2.training_arrays()["t"]
    actual = v2.training_arrays()["E"][:, wind_power.WIND]
    site_errors = {site: [] for site in SITES}
    for begin in SITE_FOLDS:
        start = pd.Timestamp(begin, tz="UTC")
        stop = min((start + pd.DateOffset(months=3)).value, LOCATION_FIT_END)
        window = slice(np.searchsorted(times, start.value), np.searchsorted(times, stop))
        model = v2.fitted(start.value, extras, wind_power.PENALTY)
        native = native_forecast_rows(model, window)
        for site in SITES:
            center, weights = fitted(start.value, extras, site)
            features, capacity = training_features(site)
            estimate = native + ((features[window] - center) @ weights) * capacity[window] / 1000
            site_errors[site].append(np.mean(np.abs(estimate - actual[window])))
    selected = min(site_errors, key=lambda site: np.mean(site_errors[site]))
    winners = tuple(min(site_errors, key=lambda site: site_errors[site][i]) for i in range(len(SITE_FOLDS)))
    return selected, winners


def adjusted_forecast(day: pd.DataFrame, cutoff: int, extras: bool, site_mode: str) -> tuple[np.ndarray, np.ndarray]:
    site = site_mode
    if site_mode == "fitted":
        site = select_site(extras)[0] if cutoff >= LOCATION_FIT_END else CHANNEL
    model = v2.fitted(cutoff, extras, wind_power.PENALTY)
    original = wind_power.v2_forecast_mw(day, model)
    capacity = day["wind_installed_mw"].to_numpy()
    center, weights = fitted(cutoff, extras, site)
    adjusted = original + capacity * ((design(day, site) - center) @ weights)
    return original, np.clip(adjusted, 0.0, capacity)
