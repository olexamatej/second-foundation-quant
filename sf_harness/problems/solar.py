"""Forecast-only audits of renewable generation on the existing market dev panels."""

from __future__ import annotations

import hashlib
import os
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from bot.features import PROVIDERS
from sf_harness.core import EvaluationOutput, compute_data_fingerprint, harness_home
from sf_harness.problems.market import TIME, MarketProblem, archive_frame

class RenewableProblem:
    higher_is_better = False
    risk_penalty = 0.0

    def __init__(self, name: str, technology: str):
        self.name = name
        self.technology = technology
        self.target = f"{technology}_mw"
        self.daylight_only = technology == "solar"
        self.metric_name = "daylight_MAE_MW" if self.daylight_only else "hourly_MAE_MW"

    def score_mask(self, actual, forecasts):
        if self.daylight_only:
            return (actual > 1) | (forecasts > 1).any(axis=1)
        return np.ones(len(actual), dtype=bool)

    def selfcheck(self):
        actual = np.array([0, 40, 70])
        forecast = np.array([20, 50, 50])
        keep = self.score_mask(actual, np.array([[0], [30], [60]]))
        score = np.abs(forecast - actual)[keep].mean()
        expected = 15.0 if self.daylight_only else 50 / 3
        return [("Generation errors use the intended hours and MW", score == expected, str(score))]

    def live_truth(self):
        default = harness_home() / f"data/market_index/{self.technology}-live-2025-03-02.json"
        path = Path(os.environ.get(f"SF_{self.technology.upper()}_LIVE_FUNDAMENTALS", default))
        truth = pd.read_json(path)
        truth[TIME] = pd.to_datetime(truth[TIME], utc=True)
        return truth[[TIME, self.target]]

    def load_split(self, zone):
        live = self.name.endswith("_live")
        market = MarketProblem(self.name, None if live else 20).load_split(zone)
        test = market.test_df
        if live:
            test = test.merge(self.live_truth(), how="left", on=TIME, validate="one_to_one")
        elif self.name.endswith("_archive_year"):
            history = archive_frame()
            start, end = pd.Timestamp("2024-01-01", tz="UTC"), pd.Timestamp("2025-01-01", tz="UTC")
            # The source archive's last day is only partly settled.
            in_year = history.loc[history[TIME].between(start, end, inclusive="left")]
            settled = in_year[self.target].notna().groupby(in_year[TIME].dt.floor("D")).transform("sum") == 24
            test = in_year[settled].reset_index(drop=True)
            market = replace(market, train_df=history[history[TIME].lt(start)].reset_index(drop=True))
            market = replace(market, feature_cols=[c for c in market.feature_cols if c in test])
        if not np.isfinite(test[self.target]).all():
            raise ValueError("Forecast scoring requires complete settled fundamentals on the pinned panel")
        return replace(market, target_col=self.target, test_df=test)

    def load_full_data(self, allow_holdout=False):
        split = self.load_split("dev")
        return pd.concat([split.train_df, split.test_df], ignore_index=True)

    def score(self, split, y_pred):
        test = split.test_df
        actual = test[self.target].to_numpy()
        prediction = np.asarray(y_pred)
        capacity = test[f"{self.technology}_installed_mw"].to_numpy()
        if prediction.shape != actual.shape or not np.isfinite(prediction).all():
            raise ValueError("One finite MW prediction per delivery hour is required")
        if (prediction < 0).any() or (prediction > capacity).any():
            raise ValueError("Generation MW forecast is outside installed capacity")
        providers = [f"{self.technology}_{provider}" for provider in PROVIDERS]
        kept = self.score_mask(actual, test[providers].to_numpy())
        error = prediction - actual
        days = test[TIME].dt.floor("D")
        losses = pd.Series(np.abs(error)[kept]).groupby(days[kept].to_numpy()).mean()
        periods = [day.date().isoformat() for day in losses.index]
        row_hashes = pd.util.hash_pandas_object(test[[TIME, *split.feature_cols]], index=False)
        fingerprint = compute_data_fingerprint(
            self.name, split.zone, periods, actual, {"inputs": hashlib.sha256(row_hashes.to_numpy().tobytes()).hexdigest()},
        )
        season = np.array(["DJF", "MAM", "JJA", "SON"])
        qualifier = "daylight" if self.daylight_only else "hourly"
        return EvaluationOutput(
            self.metric_name, self.higher_is_better, periods, losses.to_numpy(), fingerprint,
            y_true=actual[kept], y_pred=prediction[kept],
            timestamps=test.loc[kept, TIME].map(pd.Timestamp.isoformat).tolist(),
            regimes=season[(losses.index.month.to_numpy() % 12) // 3].tolist(),
            extra_metrics={
                f"{qualifier}_bias_MW": float(error[kept].mean()),
                f"{qualifier}_RMSE_MW": float(np.sqrt(np.mean(error[kept] ** 2))),
            },
        )


class SolarProblem(RenewableProblem):
    def __init__(self, name: str):
        super().__init__(name, "solar")
