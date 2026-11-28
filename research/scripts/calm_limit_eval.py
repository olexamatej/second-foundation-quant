"""Evaluate fixed-size limit changes on the pinned one-order live replay."""

from dataclasses import replace
from functools import cache
import os
from unittest.mock import patch

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit

from bot import strategy_v2rd
from sf_harness import cli
from sf_harness.core import DatasetSplit
from sf_harness.evaluator import perturb_future
from sf_harness.problems.market import DA, LIMITS, MAX_ORDERS_PER_SIDE, TARGET, TIME, MarketProblem
from sf_harness.strategies.v2rb_replay import V2RBReplay

FEATURES = ["base_limit", "signed_mw", "d_hat", "s_hat", *LIMITS]
WIDTH = 10.0
MIN_EDGE = 1.0
RIDGE = 20.0


@cache
def replay():
    original = MarketProblem("market_live", None).load_split("dev")
    forecasts = {}
    book = strategy_v2rd.book

    def capture(brief, pred, shift):
        forecasts.update(zip(brief["products"], zip(pred["d_hat"] + shift, pred["s_hat"])))
        return book(brief, pred, shift)

    strategy = V2RBReplay()
    with patch.object(strategy_v2rd, "book", side_effect=capture):
        orders = strategy.fit_predict(original, strategy.DEFAULTS)
        nominal = forecasts.copy()
        # The upstream replay and the captured features must preserve order-time causality.
        for period in (len(original.test_df) // 72, 2 * (len(original.test_df) // 72)):
            cutoff = period * 24
            forecasts.clear()
            variant = strategy.fit_predict(perturb_future(original, cutoff, period), strategy.DEFAULTS)
            end = cutoff + 24
            np.testing.assert_allclose(orders[:end], variant[:end], atol=1e-6, rtol=0)
            stamps = original.test_df[TIME].iloc[:end]
            np.testing.assert_allclose([nominal[t] for t in stamps], [forecasts[t] for t in stamps], atol=1e-6, rtol=0)
    frame = original.test_df.copy()
    if not frame[LIMITS[2]].eq(1).all() or np.any(orders[:, 1:, 1]):
        raise ValueError("Expected one order per product")
    frame[["base_limit", "signed_mw"]] = orders[:, 0]
    frame[["d_hat", "s_hat"]] = np.array([nominal[t] for t in frame[TIME]])
    return frame


def reference(frame):
    limits = frame["base_limit"].to_numpy()
    signed_mw = frame["signed_mw"].to_numpy()
    side = np.sign(signed_mw)
    shifted = np.clip(limits + WIDTH * side, frame[LIMITS[3]], frame[LIMITS[4]])
    return limits, signed_mw, side, shifted


def marginal_outcomes(frame):
    limits, signed_mw, side, shifted = reference(frame)
    da = frame[DA].to_numpy()
    band = (signed_mw != 0) & (side * (da - limits) > 0) & (side * (da - shifted) <= 0)
    return band, side * (frame[TARGET].to_numpy() - da)


def design(frame):
    price, _, side, _ = reference(frame)
    angle = frame[TIME].dt.hour.to_numpy() * np.pi / 12
    sin, cos = np.sin(angle), np.cos(angle)
    return np.column_stack((side, sin, cos, side * sin, side * cos,
                            price, side * (price - frame["d_hat"]), np.abs(frame["s_hat"])))


def marginal_prediction(train, test, *, calm_only=False):
    band, markout = marginal_outcomes(train)
    if band.sum() < 20:
        raise ValueError("Missing marginal training fills")
    if calm_only:
        calm_cutoff = np.quantile(np.abs(train[TARGET] - train[DA]), 0.25)
        markout = np.where(np.abs(train[TARGET] - train[DA]) <= calm_cutoff, markout, 0.0)
    inputs = design(train)[band]
    center = inputs.mean(axis=0)
    scale = inputs.std(axis=0)
    scale[scale < 1e-8] = 1.0
    inputs = (inputs - center) / scale
    target_mean = markout[band].mean()
    weights = np.linalg.solve(inputs.T @ inputs + RIDGE * np.eye(inputs.shape[1]),
                              inputs.T @ (markout[band] - target_mean))
    return target_mean + ((design(test) - center) / scale) @ weights


class SelectiveExecution:
    name = "calm_selective_limits"
    DEFAULTS = {"selective_limits": False}

    def fit_predict(self, split, params):
        frame = split.test_df
        limit, signed, _, moved = reference(frame)
        chosen = self.choose(split, params)
        result = np.zeros((len(frame), 2 * MAX_ORDERS_PER_SIDE, 2))
        result[:, 0, 0] = np.where(chosen, moved, limit)
        result[:, 0, 1] = signed
        return result

    def choose(self, split, params):
        if not params["selective_limits"]:
            return np.zeros(len(split.test_df), dtype=bool)
        return marginal_prediction(split.train_df, split.test_df) > MIN_EDGE


class CalmTargetedExecution(SelectiveExecution):
    name = "calm_targeted_markout"
    DEFAULTS = {"calm_targeted_markout": False}

    def choose(self, split, params):
        if not params["calm_targeted_markout"]:
            return np.zeros(len(split.test_df), dtype=bool)
        expected_edge = marginal_prediction(split.train_df, split.test_df)
        calm_edge = marginal_prediction(split.train_df, split.test_df, calm_only=True)
        return (expected_edge > MIN_EDGE) & (calm_edge > 0)


class MarginalDirectionExecution(SelectiveExecution):
    name = "calm_marginal_direction"
    DEFAULTS = {"marginal_direction": False}

    def choose(self, split, params):
        if not params["marginal_direction"]:
            return np.zeros(len(split.test_df), dtype=bool)
        train = split.train_df
        band, markout = marginal_outcomes(train)
        calm_cutoff = np.quantile(np.abs(train[TARGET] - train[DA]), 0.25)
        fit_rows = band & (np.abs(markout) <= calm_cutoff) & (markout != 0)
        returns = markout[fit_rows]
        won = returns > 0
        if not won.any() or won.all():
            raise ValueError("Direction fit requires both wins and losses")
        fit_features = design(train)[fit_rows]
        center = fit_features.mean(axis=0)
        scale = fit_features.std(axis=0)
        scale[scale < 1e-8] = 1.0
        inputs = np.column_stack((np.ones(len(fit_features)), (fit_features - center) / scale))

        def loss(weights):
            logits = inputs @ weights
            penalty = np.r_[0.0, RIDGE * weights[1:]]
            value = np.sum(np.logaddexp(0, logits) - won * logits) + 0.5 * weights @ penalty
            gradient = inputs.T @ (expit(logits) - won) + penalty
            return value, gradient

        optimized = minimize(loss, np.zeros(inputs.shape[1]), jac=True, method="L-BFGS-B")
        if not optimized.success:
            raise RuntimeError(f"Direction fit failed: {optimized.message}")

        volume = np.abs(train["signed_mw"].to_numpy()[fit_rows])
        win = np.average(returns[won], weights=volume[won])
        loss_size = np.average(-returns[~won], weights=volume[~won])
        threshold = max(0.5, loss_size / (win + loss_size)) + 0.05
        test_inputs = (design(split.test_df) - center) / scale
        predicted_win = expit(optimized.x[0] + test_inputs @ optimized.x[1:])
        return predicted_win > threshold


class PerfectMarginalFill(SelectiveExecution):
    ORACLE = True

    def choose(self, split, params):
        band, markout = marginal_outcomes(split.test_df)
        return band & (markout > 0)


class CalmMarket(MarketProblem):
    def __init__(self):
        super().__init__("market_live", None)

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("Dev only")
        frame = replay()
        stamp = frame[TIME]
        train = frame[stamp < pd.Timestamp("2025-05-01", tz="UTC")]
        test = frame[stamp >= pd.Timestamp("2025-05-03", tz="UTC")]
        assert train[TIME].max() + pd.Timedelta(hours=1) <= test["gate_utc"].min()
        return DatasetSplit(zone, train, test, TARGET, TIME, FEATURES)

    def score(self, split, orders):
        output = super().score(split, orders)
        frame = split.test_df
        prices, signed, _, _ = reference(frame)
        band, markout = marginal_outcomes(frame)
        changed = (orders[:, 0, 0] != prices) & (signed != 0)
        extra_fill = band & changed
        eligible, _ = marginal_outcomes(split.train_df)
        calm = np.abs(frame[TARGET] - frame[DA]) <= np.quantile(np.abs(frame[TARGET] - frame[DA]), .25)
        incremental = np.abs(signed) * markout
        return replace(output, extra_metrics={
            **output.extra_metrics,
            "train_marginal_fills": float(eligible.sum()),
            "quotes_moved": float(changed.sum()),
            "marginal_fills": float(extra_fill.sum()),
            "marginal_fill_MWh": float(np.abs(signed[extra_fill]).sum()),
            "marginal_calm_MWh": float(np.abs(signed[extra_fill & calm]).sum()),
            "marginal_calm_PnL": float(incremental[extra_fill & calm].sum()),
        })


class FreshCalmMarket(CalmMarket):
    def __init__(self):
        MarketProblem.__init__(self, "market_live_marginal_direction", None)

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("Dev only")
        train = replay()
        train = train[train[TIME] < pd.Timestamp("2025-06-07", tz="UTC")]
        test = pd.read_parquet(os.environ["SF_CALM_FRESH_BOOK"]).rename(columns=dict(zip(
            ["buy_cap", "sell_cap", "price_floor", "price_cap"],
            [LIMITS[0], LIMITS[1], LIMITS[3], LIMITS[4]],
        )))
        test = test.assign(**{LIMITS[2]: 1})
        test = test[test[TIME].dt.strftime("%Y-%m-%d").between("2025-06-24", "2025-07-06")]
        test = test.sort_values(TIME).reset_index(drop=True)
        if test[TIME].dt.floor("D").nunique() != 13 or len(test) != 13 * 24:
            raise ValueError("Expected all 13 complete fresh production rounds")
        return DatasetSplit(zone, train, test, TARGET, TIME, FEATURES)


if __name__ == "__main__":
    cli.get_problem = lambda name: FreshCalmMarket() if os.getenv("SF_CALM_FRESH_BOOK") else CalmMarket()
    raise SystemExit(cli.main())
