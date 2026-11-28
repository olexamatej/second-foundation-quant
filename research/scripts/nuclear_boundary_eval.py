"""Score the probability of low day-ahead clearing near available nuclear capacity."""

from dataclasses import replace
from hashlib import sha256

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit

from bot.nuclear_day_ahead import CHEAP_OFFERS, OUTAGE, raw_residual
from research.scripts.nuclear_comparison import NuclearComparisonProblem
from sf_harness.core import EvaluationOutput, compute_data_fingerprint
from sf_harness.problems.market import DA, TIME

PANEL = "da_archive_nuclear_boundary"
CHEAP_PRICE = 20.0
BOUNDARY_MW = 1000.0


def calibration_rows(split):
    first_gate = split.test_df["gate_utc"].min()
    return split.train_df.loc[split.train_df["end_utc"].le(first_gate)]


def nominal_block(train):
    return float((train[CHEAP_OFFERS] + train[OUTAGE]).median())


def residual_above_block(rows, installed, outages):
    unavailable = rows[OUTAGE] if outages else 0
    return (raw_residual(rows).to_numpy() - np.maximum(0, installed - unavailable)) / 1000


class NuclearBoundaryForecast:
    name = "nuclear_boundary_forecast"
    DEFAULTS = {"outage_adjusted": False}

    def training_rows(self, train):
        return train

    def fit_predict(self, split, params):
        train = calibration_rows(split)
        block = nominal_block(train)
        train = self.training_rows(train)
        enabled = params["outage_adjusted"]
        past = residual_above_block(train, block, enabled)
        current = residual_above_block(split.test_df, block, enabled)
        low = train[DA].le(CHEAP_PRICE).to_numpy()
        design = np.column_stack((np.ones(len(past)), past))

        def objective(coef):
            logit = design @ coef
            loss = np.logaddexp(0, logit).sum() - np.dot(low, logit) + 0.5 * coef[1] ** 2
            gradient = design.T @ (expit(logit) - low) + np.array([0, coef[1]])
            return loss, gradient

        fit = minimize(objective, np.zeros(2), jac=True, method="L-BFGS-B", bounds=[(None, None), (None, 0)])
        if not fit.success:
            raise ValueError(f"Low-clearing probability calibration failed: {fit.message}")
        return expit(fit.x[0] + fit.x[1] * current)


class IsolatedNuclearOutage(NuclearBoundaryForecast):
    name = "nuclear_outage_isolated_forecast"

    def training_rows(self, train):
        return train.loc[train[OUTAGE].eq(0)]


class NuclearBoundaryProblem(NuclearComparisonProblem):
    metric_name = "daily_Brier_low_day_ahead"
    higher_is_better = False

    def load_split(self, zone):
        split = super().load_split(zone)
        return replace(split, target_col=DA)

    def score(self, split, predictions):
        rows = split.test_df
        low = rows[DA].le(CHEAP_PRICE).to_numpy().astype(float)
        prediction = np.asarray(predictions, dtype=float)
        if prediction.shape != low.shape or not np.isfinite(prediction).all() or np.any((prediction < 0) | (prediction > 1)):
            raise ValueError("Expected one finite probability in [0, 1] per delivery hour")
        labels = rows[TIME].dt.strftime("%Y-%m-%d").iloc[::24].tolist()
        loss = (low - prediction) ** 2
        block = nominal_block(calibration_rows(split))
        near = np.abs(residual_above_block(rows, block, True)) <= BOUNDARY_MW / 1000
        outage = rows[OUTAGE].gt(0).to_numpy()
        hashes = pd.util.hash_pandas_object(rows[[TIME, *split.feature_cols]], index=False).to_numpy()
        fingerprint = compute_data_fingerprint(
            self.name, split.zone, labels, low,
            {"inputs": sha256(hashes.tobytes()).hexdigest(), "block": block},
        )
        return EvaluationOutput(
            self.metric_name, False, labels, loss.reshape(-1, 24).mean(axis=1), fingerprint,
            y_true=low, y_pred=prediction, timestamps=rows[TIME].map(pd.Timestamp.isoformat).tolist(),
            extra_metrics={
                "near_boundary_hours": float(near.sum()), "near_boundary_Brier": float(loss[near].mean()),
                "near_boundary_low_price_hours": float(low[near].sum()),
                "near_boundary_outage_hours": float((near & outage).sum()),
                "near_boundary_outage_Brier": float(loss[near & outage].mean()),
                "outage_Brier": float(loss[outage].mean()),
                "no_outage_Brier": float(loss[~outage].mean()),
                "observed_low_price_hours": float(low.sum()),
            },
        )
