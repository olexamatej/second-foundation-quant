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
from bot.features import PROVIDERS
from sf_harness import cli
from sf_harness.core import DatasetSplit
from sf_harness.evaluator import perturb_future
from sf_harness.problems.market import DA, LIMITS, MAX_ORDERS_PER_SIDE, TARGET, TIME, MarketProblem
from sf_harness.strategies.v2rb_replay import V2RBReplay

FEATURES = ["base_limit", "signed_mw", "d_hat", "s_hat", *LIMITS]
WIDTH = 10.0
MIN_EDGE = 1.0
RIDGE = 20.0
RESIDUAL_LOAD_FEATURES = [
    *(f"{tech}_{provider}" for tech in ("load", "wind", "solar") for provider in PROVIDERS),
    "load_da", "wind_da", "solar_da", "thermal_announced_mw",
]


@cache
def replay(single_order_reference=False):
    original = MarketProblem("market_live", None).load_split("dev")
    if single_order_reference:
        original = replace(original, test_df=original.test_df.assign(**{LIMITS[2]: 1}))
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


def marginal_outcomes(frame, new_limits=None):
    limits, signed_mw, side, shifted = reference(frame)
    if new_limits is not None:
        shifted = new_limits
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
        result = np.zeros((len(frame), 2 * MAX_ORDERS_PER_SIDE, 2))
        result[:, 0, 0] = self.quote_limits(split, params, limit, moved)
        result[:, 0, 1] = signed
        return result

    def quote_limits(self, split, params, limit, moved):
        return np.where(self.choose(split, params), moved, limit)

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
    flag = "marginal_direction"

    def choose(self, split, params):
        if not params[self.flag]:
            return np.zeros(len(split.test_df), dtype=bool)
        train = split.train_df
        band, markout = marginal_outcomes(train)
        calm_cutoff = np.quantile(np.abs(train[TARGET] - train[DA]), 0.25)
        fit_rows = band & (np.abs(markout) <= calm_cutoff) & (markout != 0)
        returns = markout[fit_rows]
        won = returns > 0
        if not won.any() or won.all():
            raise ValueError("Direction fit requires both wins and losses")
        fit_features = self.design(train)[fit_rows]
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
        test_inputs = (self.design(split.test_df) - center) / scale
        predicted_win = expit(optimized.x[0] + test_inputs @ optimized.x[1:])
        return predicted_win > threshold

    def design(self, frame):
        return design(frame)


def residual_load_design(frame):
    load, wind, solar = (
        frame[[f"{tech}_{provider}" for provider in PROVIDERS]].to_numpy()
        for tech in ("load", "wind", "solar")
    )
    provider_net_load = load - wind - solar
    net_load = pd.Series(provider_net_load.mean(axis=1), index=frame.index)
    da_net_load = frame["load_da"] - frame["wind_da"] - frame["solar_da"]
    ramp = net_load.groupby(frame[TIME].dt.floor("D")).diff().fillna(0.0)
    side = np.sign(frame["signed_mw"])
    return np.column_stack((
        design(frame),
        side * (net_load - da_net_load),
        side * (net_load - frame["thermal_announced_mw"]),
        side * ramp,
        provider_net_load.std(axis=1),
    ))


class ResidualLoadDirection(MarginalDirectionExecution):
    name = "calm_residual_load_direction"
    DEFAULTS = {"residual_load_direction": False}
    flag = "residual_load_direction"

    def design(self, frame):
        return residual_load_design(frame)


def forecast_calm_hours(train, test, training_quantile=None):
    features = residual_load_design(train)
    center = features.mean(axis=0)
    scale = features.std(axis=0)
    scale[scale < 1e-8] = 1.0
    features = (features - center) / scale
    target = np.log1p(np.abs(train[TARGET].to_numpy() - train[DA].to_numpy()))
    weights = np.linalg.solve(
        features.T @ features + RIDGE * np.eye(features.shape[1]),
        features.T @ (target - target.mean()),
    )
    forecast = ((residual_load_design(test) - center) / scale) @ weights
    ranks = pd.Series(forecast, index=test.index).groupby(test[TIME].dt.floor("D")).rank(method="first")
    eligible = ranks.to_numpy() <= 6
    if training_quantile is not None:
        eligible &= forecast <= np.quantile(features @ weights, training_quantile)
    return eligible


class ForecastCalmDirection(ResidualLoadDirection):
    name = "calm_forecast_mask"
    DEFAULTS = {"forecast_calm_mask": False}
    flag = "forecast_calm_mask"
    training_quantile = None

    def choose(self, split, params):
        selected = super().choose(split, params)
        if not params[self.flag]:
            return selected
        return selected & forecast_calm_hours(split.train_df, split.test_df, self.training_quantile)


class ConservativeCalmDirection(ForecastCalmDirection):
    name = "calm_absolute_quiet"
    DEFAULTS = {"absolute_quiet": False}
    flag = "absolute_quiet"
    training_quantile = 0.15


class PerfectFillInCalmForecast(SelectiveExecution):
    name = "calm_forecast_mask_oracle"
    ORACLE = True
    training_quantile = None

    def choose(self, split, params):
        band, markout = marginal_outcomes(split.test_df)
        return band & (markout > 0) & forecast_calm_hours(
            split.train_df, split.test_df, self.training_quantile
        )


class PerfectFillInQuietForecast(PerfectFillInCalmForecast):
    name = "calm_absolute_quiet_oracle"
    training_quantile = ConservativeCalmDirection.training_quantile


class FairLimitExecution(SelectiveExecution):
    name = "calm_fair_limit"
    DEFAULTS = {"fair_limit": False}

    def quote_limits(self, split, params, limit, moved):
        if not params["fair_limit"]:
            return limit
        train = split.train_df
        train_limit, _, train_side, _ = reference(train)
        da_error = train[DA].to_numpy() - train_limit
        spread = train[TARGET].to_numpy() - train[DA].to_numpy()
        calm_cutoff = np.quantile(np.abs(spread), 0.25)
        target = train_side * (da_error + np.clip(spread, -calm_cutoff, calm_cutoff))
        sample_weight = np.exp(-np.abs(da_error) / WIDTH) * (train_side != 0)
        inputs = residual_load_design(train)
        center = np.average(inputs, axis=0, weights=sample_weight)
        scale = np.sqrt(np.average((inputs - center) ** 2, axis=0, weights=sample_weight))
        scale[scale < 1e-8] = 1.0
        normalized = (inputs - center) / scale
        weighted = normalized * sample_weight[:, None]
        target_mean = np.average(target, weights=sample_weight)
        coefficients = np.linalg.solve(
            weighted.T @ normalized + RIDGE * np.eye(inputs.shape[1]),
            weighted.T @ (target - target_mean),
        )
        frame = split.test_df
        estimate = target_mean + ((residual_load_design(frame) - center) / scale) @ coefficients
        increase = np.clip(estimate - MIN_EDGE, 0.0, np.abs(moved - limit))
        side = np.sign(frame["signed_mw"].to_numpy())
        return np.round(limit + side * increase, 2)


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
        changed = (orders[:, 0, 0] != prices) & (signed != 0)
        extra_fill, markout = marginal_outcomes(frame, orders[:, 0, 0])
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


class LaterOpeningCalmMarket(CalmMarket):
    def __init__(self):
        self.fresh = bool(os.getenv("SF_CALM_QUIET_FRESH"))
        name = "market_live_quiet_fresh" if self.fresh else "market_live_calm_residual_load"
        MarketProblem.__init__(self, name, None)

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("Dev only")
        frame = replay()
        delivery = frame[TIME].dt.strftime("%Y-%m-%d")
        # June 6 was still delivering at the first gate of the original panel.
        train = frame[delivery <= "2025-06-05"]
        if self.fresh:
            test = frame[delivery >= "2025-07-12"]
            if test.empty or not test[TIME].is_unique:
                raise ValueError("Expected fresh, unique opening rounds after July 11")
        else:
            test = frame[delivery.between("2025-06-07", "2025-07-11")
                         & ~delivery.between("2025-06-24", "2025-07-06")]
            if not test[TIME].is_unique or len(test) != 22 * 24:
                raise ValueError("Expected all 22 previously unscored opening rounds")
        if train[TIME].max() + pd.Timedelta(hours=1) > test["gate_utc"].min():
            raise ValueError("Training outcomes must settle before the first scored gate")
        return DatasetSplit(zone, train, test, TARGET, TIME, FEATURES + RESIDUAL_LOAD_FEATURES)


class CalmPnLMarket(LaterOpeningCalmMarket):
    metric_name = "daily_calm_PnL"

    def __init__(self):
        self.fresh = bool(os.getenv("SF_CALM_QUIET_FRESH"))
        name = "market_live_fresh_quiet_pnl" if self.fresh else "market_live_forecast_calm_pnl"
        MarketProblem.__init__(self, name, None)

    def score(self, split, orders):
        output = super().score(split, orders)
        frame = split.test_df
        da = frame[DA].to_numpy()
        spread = frame[TARGET].to_numpy() - da
        calm = np.abs(spread) <= np.quantile(np.abs(spread), 0.25)
        predicted_calm = forecast_calm_hours(split.train_df, frame)
        predicted_quiet = forecast_calm_hours(
            split.train_df, frame, ConservativeCalmDirection.training_quantile
        )
        signed = orders[:, 0, 1]
        fills = np.sign(signed) * (orders[:, 0, 0] - da) >= 0
        pnl = np.where(calm & fills, signed * spread, 0.0)
        return replace(output, period_scores=pnl.reshape(-1, 24).sum(axis=1), extra_metrics={
            **output.extra_metrics,
            "actual_calm_hours": float(calm.sum()),
            "forecast_calm_hours": float(predicted_calm.sum()),
            "correct_calm_hours": float((calm & predicted_calm).sum()),
            "forecast_quiet_hours": float(predicted_quiet.sum()),
            "correct_quiet_hours": float((calm & predicted_quiet).sum()),
        })


def load_market(_name):
    if os.getenv("SF_CALM_PNL"):
        return CalmPnLMarket()
    if os.getenv("SF_CALM_LATER_OPENING") or os.getenv("SF_CALM_QUIET_FRESH"):
        return LaterOpeningCalmMarket()
    if os.getenv("SF_CALM_FRESH_BOOK"):
        return FreshCalmMarket()
    return CalmMarket()


if __name__ == "__main__":
    cli.get_problem = load_market
    raise SystemExit(cli.main())
