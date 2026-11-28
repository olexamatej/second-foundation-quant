"""Online daily solar correction conditioned on the gate's forecast regime."""

from functools import lru_cache

import numpy as np
import pandas as pd

from bot import _v2_core as v2, solar_geometry as solar, strategy_v2
from sf_harness.problems.market import TIME
from sf_harness.problems.solar import SolarProblem
from sf_harness.strategies.solar_geometry import SolarForecast
from sf_harness.strategies.solar_weather_energy import predictors, training
from sf_harness.strategies.wind_power import SolarV2RS

HALF_LIVES = (7, 21, 63)
PRIOR_DAYS = 30
REGIME_COLS = [0, 2, 3]
DAY = pd.Timedelta(days=1).value
HOUR = pd.Timedelta(hours=1).value


def predict_error(design, target, observed_at, gates, half_life):
    correction = np.zeros(len(design))
    penalty = PRIOR_DAYS * np.eye(design.shape[1])
    for index, gate in enumerate(gates):
        known = (observed_at <= gate) & np.isfinite(target)
        past = design[known]
        weights = np.exp2((observed_at[known] - gate) / (half_life * DAY))
        coefficients = np.linalg.solve(
            past.T @ (weights[:, None] * past) + penalty,
            past.T @ (weights * target[known]),
        )
        correction[index] = design[index] @ coefficients
    return correction


def normalized(features, center, scale):
    return np.column_stack([np.ones(len(features)), (features - center) / scale])


@lru_cache(maxsize=2)
def frozen_settings(cutoff, extras):
    dates, features, residual, potential = training(cutoff, extras)
    first_validation = 60
    if len(dates) <= first_validation:
        return None

    regime = features[:, REGIME_COLS]
    # Standardize on days settled before the first tuning fold.
    first_gate = dates[first_validation] - 12 * HOUR
    initial = regime[dates + DAY <= first_gate]
    center = initial.mean(axis=0)
    scale = initial.std(axis=0)
    scale[scale == 0] = 1.0

    design = normalized(regime, center, scale)
    errors = []
    for half_life in HALF_LIVES:
        forecast = predict_error(design, residual, dates + DAY, dates - 12 * HOUR, half_life)
        abs_error = np.abs(forecast[first_validation:] - residual[first_validation:]) * potential[first_validation:]
        errors.append(abs_error.mean())
    return center, scale, HALF_LIVES[int(np.argmin(errors))]


def calibrated_forecast(split, original, truth):
    rows = split.test_df
    dates, features, potential, actual, observed_at, gates = [], [], [], [], [], []
    fit_end = int(v2.training_arrays()["t"].max()) + 1
    settings = None
    for delivery, day in rows.groupby(rows[TIME].dt.floor("D"), sort=False):
        gate = day["gate_utc"].iloc[0].value
        cutoff = min(gate, fit_end)
        if not dates:
            extras = all(col in split.feature_cols and day[col].notna().all() for col in v2.EXTRA_COLS)
            settings = frozen_settings(cutoff, extras)
            if settings is None:
                return original.copy()
        geometry = solar.fit_geometry(min(cutoff, solar.GEOMETRY_TRAIN_END))
        design, envelope = predictors(day, original[day.index], geometry)
        settled = truth[day.index]
        full = len(settled) == 24 and np.isfinite(settled).all()
        dates.append(delivery)
        features.append(design[REGIME_COLS])
        potential.append(envelope)
        actual.append((settled.sum() - original[day.index].sum()) / envelope if full else np.nan)
        observed_at.append(day["end_utc"].max().value)
        gates.append(gate)

    center, scale, half_life = settings
    design = normalized(np.asarray(features), center, scale)
    daily_error = predict_error(design, np.asarray(actual), np.asarray(observed_at), gates, half_life)
    error_mwh = pd.Series(daily_error * np.asarray(potential), index=dates)
    days = rows[TIME].dt.floor("D")
    baseline_energy = pd.Series(original).groupby(days).transform("sum").to_numpy()
    change = np.zeros_like(original)
    np.divide(days.map(error_mwh).to_numpy(), baseline_energy, out=change, where=baseline_energy > 0)
    return np.clip(original * (1 + change), 0, rows["solar_installed_mw"].to_numpy())


class SolarConditionalEnergyForecast(SolarForecast):
    name = "solar_conditional_energy_forecast"
    DEFAULTS = {"solar_conditional_energy": False}

    def fit_predict(self, split, params):
        original = super().fit_predict(split, {"solar_geometry": True})
        if not params["solar_conditional_energy"]:
            return original
        return calibrated_forecast(split, original, split.test_df["solar_mw"].to_numpy())


class V2RSSolarConditionalEnergy(SolarV2RS):
    name = "v2rs_solar_conditional_energy"
    DEFAULTS = SolarV2RS.DEFAULTS | SolarConditionalEnergyForecast.DEFAULTS

    def fit_predict(self, split, params):
        self._correction = None
        if params["solar_conditional_energy"]:
            rows = split.test_df
            if "solar_mw" in rows:
                truth = rows["solar_mw"].to_numpy()
            else:
                released = SolarProblem("solar_live").live_truth().set_index(TIME, verify_integrity=True)
                truth = released["solar_mw"].reindex(rows[TIME]).to_numpy()
            original = SolarForecast().fit_predict(split, {"solar_geometry": True})
            updated = calibrated_forecast(split, original, truth)
            self._correction = pd.Series(updated - original, index=rows[TIME])
        return super().fit_predict(split, params)

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        spread = super().adjust_spread(split, params, day, spread, cutoff, extras)
        if self._correction is None:
            return spread
        model = v2.fitted(cutoff, extras, strategy_v2.LAM)
        correction = self._correction.reindex(day[TIME]).to_numpy()
        return spread + correction * solar.price_per_gw(model) / 1000
