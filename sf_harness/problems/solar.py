"""Forecast-only audit of solar generation on the existing market dev panels."""

from __future__ import annotations

import hashlib
import os
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from bot.solar_geometry import PROVIDER_COLS
from sf_harness.core import EvaluationOutput, compute_data_fingerprint, harness_home
from sf_harness.problems.market import TIME, MarketProblem, archive_frame

TARGET = "solar_mw"


def daylight_mae(actual: np.ndarray, forecast: np.ndarray, daylight: np.ndarray) -> float:
    return float(np.abs(forecast - actual)[daylight].mean())


class SolarProblem:
    metric_name = "daylight_MAE_MW"
    higher_is_better = False
    risk_penalty = 0.0

    def __init__(self, name: str):
        self.name = name

    def selfcheck(self):
        score = daylight_mae(np.array([0, 40, 70]), np.array([20, 50, 50]), np.array([False, True, True]))
        return [("Daylight errors use MW and exclude night", score == 15.0, str(score))]

    def load_split(self, zone):
        live = self.name == "solar_live"
        market = MarketProblem(self.name, None if live else 20).load_split(zone)
        test = market.test_df
        if live:
            default = harness_home() / "data/market_index/solar-live-2025-03-02.json"
            path = Path(os.environ.get("SF_SOLAR_LIVE_FUNDAMENTALS", default))
            truth = pd.read_json(path)
            truth[TIME] = pd.to_datetime(truth[TIME], utc=True)
            test = test.merge(truth[[TIME, TARGET]], how="left", on=TIME, validate="one_to_one")
        elif self.name == "solar_archive_year":
            history = archive_frame()
            start, end = pd.Timestamp("2024-01-01", tz="UTC"), pd.Timestamp("2025-01-01", tz="UTC")
            # The source archive's last day is only partly settled.
            in_year = history.loc[history[TIME].between(start, end, inclusive="left")]
            settled = in_year[TARGET].notna().groupby(in_year[TIME].dt.floor("D")).transform("sum") == 24
            test = in_year[settled].reset_index(drop=True)
            market = replace(market, train_df=history[history[TIME].lt(start)].reset_index(drop=True))
            market = replace(market, feature_cols=[c for c in market.feature_cols if c in test])
        if not np.isfinite(test[TARGET]).all():
            raise ValueError("Solar scoring requires complete settled fundamentals on the pinned panel")
        return replace(market, target_col=TARGET, test_df=test)

    def load_full_data(self, allow_holdout=False):
        split = self.load_split("dev")
        return pd.concat([split.train_df, split.test_df], ignore_index=True)

    def score(self, split, y_pred):
        test = split.test_df
        actual = test[TARGET].to_numpy()
        prediction = np.asarray(y_pred)
        capacity = test["solar_installed_mw"].to_numpy()
        if prediction.shape != actual.shape or not np.isfinite(prediction).all():
            raise ValueError("One finite solar MW prediction per delivery hour is required")
        if (prediction < 0).any() or (prediction > capacity).any():
            raise ValueError("Solar MW forecast is outside installed capacity")
        daylight = (actual > 1) | (test[PROVIDER_COLS].max(axis=1).to_numpy() > 1)
        error = prediction - actual
        days = test[TIME].dt.floor("D")
        losses = pd.Series(np.abs(error)[daylight]).groupby(days[daylight].to_numpy()).mean()
        periods = [day.date().isoformat() for day in losses.index]
        row_hashes = pd.util.hash_pandas_object(test[[TIME, *split.feature_cols]], index=False)
        fingerprint = compute_data_fingerprint(
            self.name, split.zone, periods, actual, {"inputs": hashlib.sha256(row_hashes.to_numpy().tobytes()).hexdigest()},
        )
        season = np.array(["DJF", "MAM", "JJA", "SON"])
        return EvaluationOutput(
            self.metric_name, self.higher_is_better, periods, losses.to_numpy(), fingerprint,
            y_true=actual[daylight], y_pred=prediction[daylight],
            timestamps=test.loc[daylight, TIME].map(pd.Timestamp.isoformat).tolist(),
            regimes=season[(losses.index.month.to_numpy() % 12) // 3].tolist(),
            extra_metrics={
                "daylight_bias_MW": float(error[daylight].mean()),
                "daylight_RMSE_MW": float(np.sqrt(np.mean(error[daylight] ** 2))),
            },
        )
