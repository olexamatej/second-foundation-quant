"""Replay-only daily spread calibration; does not modify the live selector."""

from collections import deque
from unittest.mock import patch

import numpy as np
import pandas as pd

from bot import _v1_core, _v2_core, strategy_v2, strategy_v2rd
from bot.features import PROVIDERS, da_blend
from sf_harness.strategies.live_bots import active

WINDOW = pd.Timedelta(days=180)
HOUR = pd.Timedelta(hours=1)
DAY = pd.Timedelta(days=1)
MIN_DAYS = 45
RIDGE = 50.0
CAP = 15.0


def daily_features(brief, times):
    if len(times) != 24 or not times.equals(pd.date_range(times[0].normalize(), periods=24, freq="h")):
        return None
    outlook = _v1_core.outlook_from_brief(brief)
    if outlook is None:
        # Archived replay briefs don't include outlook; restrict the fallback to
        # the same gate-known provider columns used by the base forecast.
        outlook = _v2_core.history_frame()
    cols = [f"{tech}_{provider}" for tech in ("wind", "solar", "load") for provider in PROVIDERS]
    if not all(col in outlook for col in cols):
        return None
    providers = outlook.loc[:, cols].reindex(times)
    if not np.isfinite(providers.to_numpy(float)).all():
        return None
    mean = da_blend(providers).mean()
    return np.array([mean.wind_da, mean.load_da - mean.wind_da - mean.solar_da]) / 1000.0


class DailyResidual:
    def __init__(self):
        self.native = deque()

    def shift(self, day, gate, features, native_mean, spreads):
        while self.native and self.native[0][0] < day - WINDOW:
            self.native.popleft()
        eligible = [entry for entry in self.native if entry[0] + DAY <= gate]
        self.native.append((day, features, native_mean))
        if len(eligible) < MIN_DAYS:
            return 0.0
        times = pd.to_datetime(spreads["delivery_utc"], utc=True)
        keep = (times >= day - WINDOW) & (times + HOUR <= gate)
        known = spreads.loc[keep, "spread"].set_axis(times[keep]).dropna()
        known = known[~known.index.duplicated(keep="last")]
        known = known[np.isfinite(known) & (known.index == known.index.floor("h"))]
        settled = known.groupby(known.index.normalize()).agg(["size", "mean"])
        settled = settled.loc[settled["size"] == 24, "mean"]
        train = [(x, settled.at[d] - pred) for d, x, pred in eligible if d in settled.index]
        if len(train) < MIN_DAYS:
            return 0.0
        X, y = map(np.asarray, zip(*train))
        mean, scale = X.mean(axis=0), X.std(axis=0)
        scale = np.where(scale > 0, scale, 1.0)
        Z = (X - mean) / scale
        beta = np.linalg.solve(Z.T @ Z + RIDGE * np.eye(Z.shape[1]), Z.T @ (y - y.mean()))
        return float(np.clip(((features - mean) / scale) @ beta, -CAP, CAP))


class Round2DailyLevel:
    name = "round2_daily_fundamental_level"
    DEFAULTS = {"daily_fundamental_level": False}

    def fit_predict(self, split, params):
        if not params.get("daily_fundamental_level", False):
            return active.fit_predict(split, {})

        from bot import strategy as selector

        model = DailyResidual()
        base_decide = selector.decide
        base_book = strategy_v2rd.book

        def decide(brief, spreads):
            correction = None

            def book(context, prediction, bias):
                nonlocal correction
                if correction is None:
                    correction = 0.0
                    times = pd.DatetimeIndex(pd.to_datetime(prediction["delivery_utc"], utc=True))
                    edge = prediction["s_hat"].to_numpy(float)
                    if np.isfinite(edge).all():
                        features = daily_features(context, times)
                        if features is not None:
                            correction = model.shift(
                                times[0], strategy_v2._gate(context), features, edge.mean(), spreads
                            )
                if correction:
                    prediction = prediction.assign(s_hat=prediction["s_hat"] + correction)
                return base_book(context, prediction, bias)

            with patch.object(strategy_v2rd, "book", book):
                return base_decide(brief, spreads)

        with patch.object(selector, "decide", decide):
            return active.fit_predict(split, {})


strategy = Round2DailyLevel()
