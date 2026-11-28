"""Blend gate-known solar profiles with geometry at fixed daily energy."""

from functools import lru_cache

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from bot import _v2_core as v2, solar_geometry as solar, strategy_v2
from sf_harness.problems.market import TIME
from sf_harness.strategies.solar_geometry import SolarForecast
from sf_harness.strategies.wind_power import SolarV2RS

TRAIN_START = pd.Timestamp("2024-01-01", tz="UTC")
PROVIDERS = len(solar.PROVIDER_COLS)


def provider_shape_deltas(day, geometry_forecast):
    forecasts = day[solar.PROVIDER_COLS].to_numpy().clip(min=0)
    provider_energy = forecasts.sum(axis=0)
    scaled = np.broadcast_to(geometry_forecast[:, None], forecasts.shape).copy()
    np.divide(
        forecasts * geometry_forecast.sum(),
        provider_energy,
        out=scaled,
        where=provider_energy > 0,
    )
    return scaled - geometry_forecast[:, None]


@lru_cache(maxsize=4)
def fitted(cutoff, extras):
    history = v2.history_frame().loc[TRAIN_START:].reset_index()
    settled = history[TIME] + pd.Timedelta(hours=1) <= pd.Timestamp(cutoff, tz="UTC")
    history = history.loc[settled & history["solar_mw"].notna()]
    predictors, targets = [], []
    for month, block in history.groupby(pd.Grouper(key=TIME, freq="MS")):
        if block.empty:
            continue
        previous_gate = month - pd.Timedelta(hours=12)
        forecast = solar.forecast_mw(block, previous_gate.value, extras)
        block = block.assign(geometry_forecast=forecast)
        for _, day in block.groupby(block[TIME].dt.floor("D"), sort=False):
            actual = day["solar_mw"].to_numpy()
            original = day["geometry_forecast"].to_numpy()
            if len(day) != 24 or actual.sum() <= 0 or not np.isfinite(original).all():
                continue
            target = actual * (original.sum() / actual.sum()) - original
            predictors.append(provider_shape_deltas(day, original))
            targets.append(target)
    if not predictors:
        return np.zeros(PROVIDERS)

    design = np.concatenate(predictors) / 1000
    outcome = np.concatenate(targets) / 1000
    cross = (design.T @ design) / len(outcome)
    linear = (design.T @ outcome) / len(outcome)
    fit = minimize(
        lambda w: 0.5 * (w @ cross @ w) - linear @ w,
        np.zeros(PROVIDERS),
        jac=lambda w: cross @ w - linear,
        bounds=[(0.0, 1.0)] * PROVIDERS,
        constraints={"type": "ineq", "fun": lambda w: 1 - w.sum()},
        method="SLSQP",
        options={"ftol": 1e-10},
    )
    if not fit.success:
        raise ValueError(f"Could not fit solar profile weights: {fit.message}")
    return fit.x


def adjustment_mw(day, cutoff, extras, original):
    correction = provider_shape_deltas(day, original) @ fitted(cutoff, extras)
    increases = correction > 0
    fraction = np.ones(len(day))
    np.divide(day["solar_installed_mw"].to_numpy() - original, correction, out=fraction, where=increases)
    return correction * np.clip(fraction.min(), 0, 1)


class SolarProviderShapeForecast(SolarForecast):
    name = "solar_provider_shape_forecast"
    DEFAULTS = {"solar_provider_shape": False}

    def fit_predict(self, split, params):
        forecast = super().fit_predict(split, {"solar_geometry": True})
        if not params["solar_provider_shape"]:
            return forecast
        test = split.test_df[[TIME, *split.feature_cols]]
        training_end = int(v2.training_arrays()["t"].max()) + 1
        for _, day in test.groupby(test[TIME].dt.floor("D"), sort=False):
            cutoff = min(day["gate_utc"].iloc[0].value, training_end)
            extras = all(c in day and day[c].notna().all() for c in v2.EXTRA_COLS)
            capacity = day["solar_installed_mw"].to_numpy()
            original = forecast[day.index]
            forecast[day.index] = np.clip(original + adjustment_mw(day, cutoff, extras, original), 0, capacity)
        return forecast


class V2RSSolarProviderShape(SolarV2RS):
    name = "v2rs_solar_provider_shape"
    DEFAULTS = SolarV2RS.DEFAULTS | SolarProviderShapeForecast.DEFAULTS

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        spread = super().adjust_spread(split, params, day, spread, cutoff, extras)
        if not params["solar_provider_shape"]:
            return spread
        original = solar.forecast_mw(day, cutoff, extras)
        correction = adjustment_mw(day, cutoff, extras, original)
        model = v2.fitted(cutoff, extras, strategy_v2.LAM)
        return spread + correction * solar.price_per_gw(model) / 1000
