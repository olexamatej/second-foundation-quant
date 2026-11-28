"""Predict daily solar energy from opening forecasts and the daylight envelope."""

from functools import lru_cache

import numpy as np
import pandas as pd

from bot import _v1_core as v1, _v2_core as v2, solar_geometry as solar, strategy_v2
from sf_harness.problems.market import TIME
from sf_harness.strategies.solar_geometry import SolarForecast
from sf_harness.strategies.wind_power import SolarV2RS

START = pd.Timestamp("2024-01-01", tz="UTC")
PENALTIES = (0.3, 3.0, 30.0, 300.0)


def predictors(day, original, geometry):
    site, gain, power = geometry
    sun = solar.projected_sun(solar.solar_minutes(day[TIME], solar.SUBHOUR_MINUTES), site)
    clear_sky = np.minimum(1, gain * np.mean(sun ** power, axis=1))
    capacity = day["solar_installed_mw"].to_numpy()
    potential = max(clear_sky @ capacity, 1.0)
    clearness = original.sum() / potential
    providers = np.maximum(day[solar.PROVIDER_COLS].to_numpy(), 0).sum(axis=0) / potential
    deviation = providers - clearness
    disagreement = providers.std()
    daylight = clear_sky.mean()
    features = np.r_[
        clearness, clearness ** 2, disagreement, daylight, daylight * clearness,
        deviation, deviation * clearness, disagreement * daylight,
    ]
    return features, potential


@lru_cache(maxsize=4)
def training(cutoff, extras):
    history = v2.history_frame().loc[START:].reset_index()
    end = pd.Timestamp(cutoff, tz="UTC")
    history = history.loc[(history[TIME] + pd.Timedelta(hours=1) <= end) & history["solar_mw"].notna()]
    dates, features, residual, potential = [], [], [], []
    for month, rows in history.groupby(pd.Grouper(key=TIME, freq="MS")):
        before = (month - pd.Timedelta(hours=12)).value
        geometry, _ = solar.fitted(before, extras)
        rows = rows.assign(native=solar.forecast_mw(rows, before, extras))
        for delivery, day in rows.groupby(rows[TIME].dt.floor("D"), sort=False):
            original = day["native"].to_numpy()
            if len(day) == 24 and np.isfinite(original).all():
                x, scale = predictors(day, original, geometry)
                dates.append(delivery.value)
                features.append(x)
                residual.append((day["solar_mw"].sum() - original.sum()) / scale)
                potential.append(scale)
    return np.asarray(dates), np.asarray(features), np.asarray(residual), np.asarray(potential)


@lru_cache(maxsize=4)
def fitted(cutoff, extras):
    dates, features, residual, potential = training(cutoff, extras)
    if len(dates) < 120:
        return None

    folds = np.array_split(np.arange(len(dates)), 4)
    scores = []
    for penalty in PENALTIES:
        errors = []
        for validation in folds[1:]:
            # All archive rows used to train this fold must predate its first gate.
            first_gate = dates[validation[0]] - pd.Timedelta(hours=12).value
            train = dates + pd.Timedelta(days=1).value <= first_gate
            model = v1.ridge_fit(features[train], residual[train], penalty)
            prediction = v1.ridge_predict(model, features[validation])
            errors.extend(np.abs(prediction - residual[validation]) * potential[validation])
        scores.append(np.mean(errors))
    penalty = PENALTIES[int(np.argmin(scores))]
    return v1.ridge_fit(features, residual, penalty)


def adjustment_mw(day, cutoff, extras, original):
    fit = fitted(cutoff, extras)
    energy = original.sum()
    if fit is None or energy <= 0:
        return np.zeros_like(original)
    geometry, _ = solar.fitted(cutoff, extras)
    features, potential = predictors(day, original, geometry)
    corrected_energy = energy + v1.ridge_predict(fit, features[None, :])[0] * potential
    forecast = np.clip(original * corrected_energy / energy, 0, day["solar_installed_mw"].to_numpy())
    return forecast - original


class SolarWeatherEnergyForecast(SolarForecast):
    name = "solar_weather_energy_forecast"
    DEFAULTS = {"solar_weather_energy": False}

    def fit_predict(self, split, params):
        forecast = super().fit_predict(split, {"solar_geometry": True})
        if not params["solar_weather_energy"]:
            return forecast
        rows = split.test_df[[TIME, *split.feature_cols]]
        training_end = int(v2.training_arrays()["t"].max()) + 1
        for _, day in rows.groupby(rows[TIME].dt.floor("D"), sort=False):
            cutoff = min(day["gate_utc"].iloc[0].value, training_end)
            extras = all(c in day and day[c].notna().all() for c in v2.EXTRA_COLS)
            forecast[day.index] += adjustment_mw(day, cutoff, extras, forecast[day.index])
        return forecast


class V2RSSolarWeatherEnergy(SolarV2RS):
    name = "v2rs_solar_weather_energy"
    DEFAULTS = SolarV2RS.DEFAULTS | SolarWeatherEnergyForecast.DEFAULTS

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        spread = super().adjust_spread(split, params, day, spread, cutoff, extras)
        if not params["solar_weather_energy"]:
            return spread
        original = solar.forecast_mw(day, cutoff, extras)
        correction = adjustment_mw(day, cutoff, extras, original)
        model = v2.fitted(cutoff, extras, strategy_v2.LAM)
        return spread + correction * solar.price_per_gw(model) / 1000
