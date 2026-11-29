"""Gate-time solar generation calibration on UTC delivery products."""

import numpy as np
import pandas as pd

from bot.features import PROVIDERS
from research.grid_model.component_evals import _TIME_COL

FORECASTS = [f"solar_{provider}" for provider in PROVIDERS]
CAPACITY = "solar_installed_mw"
TARGET = "solar_mw"
BINS = (0.2, 0.5)
MIN_DAYLIGHT = 0.01


class SummerSolar:
    name = "summer_solar"
    DEFAULTS = {"winsorize": False, "reliability": False, "calibration": False, "shape": False}

    def fit_predict(self, split, params):
        frame = pd.concat([split.train_df, split.test_df]).drop(columns=_TIME_COL)
        return forecast(frame, params)[len(split.train_df):]


def forecast(frame: pd.DataFrame, params: dict) -> np.ndarray:
    capacity = frame[CAPACITY].to_numpy(float)
    providers = np.clip(frame[FORECASTS].to_numpy(float) / capacity[:, None], 0, 1)
    anchor = providers.mean(axis=1)
    prediction = anchor.copy()
    winsorized = providers.copy()
    if params.get("winsorize", False):
        ordered = np.sort(providers, axis=1)
        winsorized = np.clip(providers, ordered[:, 1, None], ordered[:, 2, None])

    dates = frame.index.normalize()
    summer = dates.month.isin(range(4, 10))
    daylight = anchor >= MIN_DAYLIGHT
    eligible = summer & daylight
    prediction[eligible] = winsorized[eligible].mean(axis=1)
    reliability = params.get("reliability", False)
    calibration = params.get("calibration", False)
    shape = params.get("shape", False)
    if not (reliability or calibration or shape):
        return prediction * capacity

    bins = np.digitize(anchor, BINS)
    actual = frame[TARGET].to_numpy(float) / capacity
    errors = np.abs(providers - actual[:, None])
    residuals = actual - anchor
    known_daylight = daylight & np.isfinite(actual)
    one_day = pd.Timedelta(days=1)
    design = _shape_features(dates, anchor, providers) if shape else None

    for day in dates[eligible].unique():
        start = dates.searchsorted(day - 46 * one_day)
        stop = dates.searchsorted(day - one_day)
        history = np.arange(start, stop)
        history = history[known_daylight[history]]
        if not len(history):
            continue
        current = np.arange(dates.searchsorted(day), dates.searchsorted(day + one_day))
        current = current[eligible[current]]
        pooled = errors[history].mean(axis=0)
        for band in np.unique(bins[current]):
            rows = current[bins[current] == band]
            matching = history[bins[history] == band]
            if reliability:
                loss = (errors[matching].sum(axis=0) + 96 * pooled) / (len(matching) + 96)
                prediction[rows] = np.average(winsorized[rows], axis=1, weights=1 / (0.01 + loss))
            if calibration and len(matching):
                prediction[rows] += np.median(residuals[matching]) * len(matching) / (len(matching) + 96)
            if shape and len(matching):
                prediction[rows] += _ridge(design[matching], residuals[matching], design[rows])
    return np.clip(prediction, 0, 1) * capacity


def _shape_features(dates, anchor, providers):
    curve = pd.Series(anchor)
    within_day = curve.groupby(dates, sort=False)
    previous = within_day.shift().fillna(curve).to_numpy()
    following = within_day.shift(-1).fillna(curve).to_numpy()
    peak = within_day.transform("max").to_numpy()
    curvature = anchor - 0.5 * (previous + following)
    return np.column_stack([np.ones(len(anchor)), anchor, anchor - peak, curvature,
                            providers[:, :3] - anchor[:, None]])


def _ridge(train, residual, current):
    scale = np.maximum(np.sqrt(np.mean(train ** 2, axis=0)), 0.01)
    normalized = train / scale
    system = normalized.T @ normalized + 96 * np.eye(train.shape[1])
    fit = np.linalg.solve(system, normalized.T @ np.clip(residual, -0.25, 0.25))
    return (current / scale) @ fit
