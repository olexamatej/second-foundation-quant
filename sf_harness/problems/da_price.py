"""Score day-ahead forecasts on the existing market dev panels."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from sf_harness.core import DatasetSplit, EvaluationOutput, compute_data_fingerprint, harness_home
from sf_harness.problems.market import DA, TARGET, TIME, MarketProblem

FUEL_COLUMNS = ["gas_px", "coal_px", "co2_px"]


class DayAheadPriceProblem(MarketProblem):
    metric_name = "hourly_MAE_EUR_MWh"
    higher_is_better = False

    def __init__(self, name):
        super().__init__(name, 20 if name == "da_price_archive" else None)

    def selfcheck(self):
        hours = pd.date_range("2024-01-01", periods=48, freq="h", tz="UTC")
        frame = pd.DataFrame({
            TIME: hours, DA: 100.0,
            "solar_da": np.where(hours.hour >= 12, 35.0, 0.0),
            "solar_installed_mw": 100.0,
        })
        split = DatasetSplit("dev", frame.iloc[:0], frame, DA, TIME, ["solar_da", "solar_installed_mw"])
        score = self.score(split, np.repeat([90.0, 110.0, 100.0, 130.0], 12))
        return [
            ("UTC daily MAE", np.array_equal(score.period_scores, [10.0, 15.0]), str(score.period_scores)),
            ("High-solar MAE", score.extra_metrics["high_solar_MAE_EUR_MWh"] == 20.0, "expected 20"),
        ]

    def load_split(self, zone):
        split = super().load_split(zone)
        test = split.test_df
        features = split.feature_cols
        train = split.train_df
        if self.historical_cap is None:
            fresh = self.name == "da_price_live_fresh"
            quotes_name = "fuel-live-2025-04-23.json" if fresh else "fuel-live-2025-03-03.json"
            default = harness_home() / "data/market_index" / quotes_name
            quote_file = Path(os.environ.get("SF_FUEL_LIVE_QUOTES", default))
            quotes = pd.DataFrame(json.loads(quote_file.read_text())["rows"])
            quotes["maturity"] = pd.to_datetime(quotes["delivery_date"], utc=True)
            quotes["trade_date"] = pd.to_datetime(quotes["trade_date"], utc=True)
            maturity = test[TIME].dt.floor("D")
            gates = test.assign(maturity=maturity)[["maturity", "gate_utc"]].drop_duplicates()
            quotes = quotes.merge(gates, on="maturity", validate="many_to_one")
            eligible = quotes.loc[quotes["trade_date"] <= quotes["gate_utc"]]
            latest = eligible.sort_values("trade_date").drop_duplicates(["maturity", "commodity"], keep="last")
            prices = latest.pivot(index="maturity", columns="commodity", values="price").add_suffix("_px")
            test = test.join(prices.reindex(index=maturity, columns=FUEL_COLUMNS).set_axis(test.index))
            features = [*features, *FUEL_COLUMNS]
            if fresh:
                in_window = maturity >= pd.Timestamp("2025-03-03", tz="UTC")
                train = pd.concat([train, test.loc[~in_window]], ignore_index=True)
                test = test.loc[in_window].reset_index(drop=True)
        if not np.isfinite(test[[DA, *FUEL_COLUMNS]].to_numpy()).all():
            raise ValueError("Day-ahead price scoring requires complete clearing prices and eligible fuel quotes")
        return replace(split, train_df=train, test_df=test, target_col=DA, feature_cols=features)

    def score(self, split, y_pred):
        test = split.test_df
        actual = test[DA].to_numpy()
        pred = np.asarray(y_pred, dtype=float)
        if pred.shape != actual.shape or not np.isfinite(pred).all():
            raise ValueError("Expected one finite day-ahead price forecast per hour")
        errors = pred - actual
        days = test[TIME].dt.floor("D")
        losses = pd.Series(np.abs(errors)).groupby(days).mean()
        periods = losses.index.strftime("%Y-%m-%d").tolist()
        row_hashes = pd.util.hash_pandas_object(test[[TIME, *split.feature_cols]], index=False)
        fingerprint = compute_data_fingerprint(
            self.name, split.zone, periods, actual,
            {"inputs": hashlib.sha256(row_hashes.to_numpy().tobytes()).hexdigest()},
        )
        high_solar = test["solar_da"].to_numpy() >= 0.35 * test["solar_installed_mw"].to_numpy()
        extras = {"RMSE_EUR_MWh": float(np.sqrt(np.mean(errors**2)))}
        if high_solar.any():
            extras["high_solar_MAE_EUR_MWh"] = float(np.abs(errors[high_solar]).mean())
        return EvaluationOutput(
            self.metric_name, self.higher_is_better, periods, losses.to_numpy(), fingerprint,
            y_true=actual, y_pred=pred, timestamps=test[TIME].map(pd.Timestamp.isoformat).tolist(),
            regimes=["weekend" if day.dayofweek >= 5 else "weekday" for day in losses.index],
            extra_metrics=extras,
        )


class FuelMarketProblem(MarketProblem):
    """Score trades on the live price-forecast panels with their gate-known fuel inputs."""

    def __init__(self, name):
        super().__init__(name, None)

    def load_split(self, zone):
        forecast_panel = self.name.replace("fuel_market", "da_price", 1)
        split = DayAheadPriceProblem(forecast_panel).load_split(zone)
        return replace(split, target_col=TARGET)
