"""Use the whole gate-time outlook to calibrate hourly solar generation."""

from functools import lru_cache

import numpy as np
import pandas as pd

from bot import _v2_core as v2, solar_geometry as solar, strategy_v2
from sf_harness.problems.market import TIME
from sf_harness.strategies.solar_geometry import SolarForecast
from sf_harness.strategies.wind_power import SolarV2RS


def design(frame, geometry, extras):
    baseline, blend, capacity, active = solar.design(frame, geometry, extras)
    day = frame[TIME].dt.floor("D")
    provider = frame[solar.PROVIDER_COLS].to_numpy(float) / capacity[:, None]
    # An envelope-weighted ratio keeps low-sun hours from dominating the cloud estimate.
    site, gain, power = geometry
    sun = solar.projected_sun(solar.solar_minutes(frame[TIME], solar.SUBHOUR_MINUTES), site)
    envelope = np.minimum(1.0, gain * np.mean(sun ** power, axis=1))
    context = pd.DataFrame(np.column_stack([envelope, blend, provider - blend[:, None]]))
    days = day.to_numpy()
    daily = context.groupby(days, sort=False).transform("sum").to_numpy()
    local = context.groupby(days, sort=False).transform(
        lambda column: column.rolling(3, center=True, min_periods=1).sum()
    ).to_numpy()
    daily_ratio = daily[:, 1:] / np.maximum(daily[:, :1], 0.05)
    local_ratio = local[:, 1:] / np.maximum(local[:, :1], 0.05)
    features = np.column_stack([daily_ratio, local_ratio]) * envelope[:, None]
    return np.column_stack([baseline, features]), blend, capacity, active


@lru_cache(maxsize=4)
def fitted(cutoff, extras):
    geometry = solar.fit_geometry(min(cutoff, solar.GEOMETRY_TRAIN_END))
    history = v2.history_frame()
    # Future hours in the same historical brief were known at its gate. Only settled
    # rows enter the fit, but daily context uses the full recorded outlook.
    history = history.loc[history.index.floor("D") <= pd.Timestamp(cutoff, tz="UTC").floor("D")]
    history = history.reset_index()
    features, blend, capacity, active = design(history, geometry, extras)
    target = history["solar_mw"].to_numpy() / capacity - blend
    settled = history[TIME].dt.as_unit("ns").astype("int64").to_numpy() < cutoff
    valid = active & settled & np.isfinite(target) & np.isfinite(features).all(axis=1)
    train = features[valid]
    if len(train) < 30:
        return geometry, np.zeros(features.shape[1])
    rms = np.sqrt(np.mean(train ** 2, axis=0))
    rms[rms == 0] = 1.0
    normalized = train / rms
    weights = np.linalg.solve(
        normalized.T @ normalized + 50.0 * np.eye(normalized.shape[1]),
        normalized.T @ target[valid],
    )
    return geometry, weights / rms


def forecast_mw(day, cutoff, extras):
    geometry, weights = fitted(cutoff, extras)
    features, blend, capacity, active = design(day, geometry, extras)
    return np.where(active, np.clip(blend + features @ weights, 0, 1) * capacity, 0)


class SolarDayContextForecast(SolarForecast):
    name = "solar_day_context_forecast"
    DEFAULTS = {"solar_day_context": False}

    def fit_predict(self, split, params):
        if not params["solar_day_context"]:
            return super().fit_predict(split, {"solar_geometry": True})
        test = split.test_df[[TIME, *split.feature_cols]]
        prediction = np.empty(len(test))
        training_end = int(v2.training_arrays()["t"].max()) + 1
        for _, day in test.groupby(test[TIME].dt.floor("D"), sort=False):
            cutoff = min(day["gate_utc"].iloc[0].value, training_end)
            extras = all(column in day and day[column].notna().all() for column in v2.EXTRA_COLS)
            prediction[day.index] = forecast_mw(day, cutoff, extras)
        return prediction


class V2RSSolarDayContext(SolarV2RS):
    name = "v2rs_solar_day_context"
    DEFAULTS = SolarV2RS.DEFAULTS | SolarDayContextForecast.DEFAULTS

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        if not params["solar_day_context"]:
            return super().adjust_spread(split, params, day, spread, cutoff, extras)
        model = v2.fitted(cutoff, extras, strategy_v2.LAM)
        delta_gw = (forecast_mw(day, cutoff, extras) - solar.v2_forecast_mw(day, model)) / 1000
        return spread + delta_gw * solar.price_per_gw(model)
