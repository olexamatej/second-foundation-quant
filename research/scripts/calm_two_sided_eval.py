"""Compare noncrossing two-sided quotes with the incumbent fixed-side book."""

from dataclasses import replace
import os

import numpy as np
from scipy.optimize import minimize

from research.scripts.calm_limit_eval import (
    FEATURES,
    RESIDUAL_LOAD_FEATURES,
    RIDGE,
    LaterOpeningCalmMarket,
    SelectiveExecution,
    replay,
    residual_load_design,
)
from sf_harness import cli
from sf_harness.core import DatasetSplit
from sf_harness.problems.market import DA, LIMITS, TARGET, TIME, MarketProblem


def filled_position(orders, clearing):
    limits, quantity = orders.transpose(2, 0, 1)
    crosses = np.sign(quantity) * (limits - clearing[:, None]) >= 0
    return np.where(crosses, quantity, 0).sum(axis=1)


def near_neutral(train, frame):
    return np.abs(frame["s_hat"]) <= np.quantile(np.abs(train["s_hat"]), 0.25)


class TwoSidedQuotes(SelectiveExecution):
    name = "calm_two_sided_quotes"
    DEFAULTS = {"two_sided": False}

    def fit_predict(self, split, params):
        base = super().fit_predict(split, {"selective_limits": False})
        if not params["two_sided"]:
            return base
        return self.replace_quotes(split, base)

    def replace_quotes(self, split, base, center=None):
        frame = split.test_df
        if center is None:
            center = self.quote_center(frame)
        lower, upper = frame[LIMITS[3]], frame[LIMITS[4]]
        bid = np.clip(np.round(center - 2, 2), lower, upper)
        ask = np.clip(np.round(center + 2, 2), lower, upper)
        quantity = np.abs(base[:, 0, 1])
        neutral = near_neutral(split.train_df, frame)
        eligible = neutral & (bid < ask) & (quantity > 0)
        replacement = base.copy()
        replacement[eligible, 0] = np.column_stack((bid, np.minimum(quantity, frame[LIMITS[0]])))[eligible]
        replacement[eligible, 1] = np.column_stack((ask, -np.minimum(quantity, frame[LIMITS[1]])))[eligible]
        return replacement

    def quote_center(self, frame):
        return frame["d_hat"] + frame["s_hat"]


class PerfectQuoteChoice(TwoSidedQuotes):
    ORACLE = True
    name = "calm_two_sided_choice_oracle"

    def fit_predict(self, split, params):
        base = super().fit_predict(split, {"two_sided": False})
        alternative = self.replace_quotes(split, base)
        clearing = split.test_df[DA].to_numpy()
        markout = split.test_df[TARGET].to_numpy() - clearing
        delta = (filled_position(alternative, clearing) - filled_position(base, clearing)) * markout
        return np.where((delta > 0)[:, None, None], alternative, base)


class PerfectQuoteCenter(PerfectQuoteChoice):
    name = "calm_two_sided_center_oracle"

    def quote_center(self, frame):
        return frame[TARGET]


def settlement_design(frame):
    return np.column_stack((residual_load_design(frame), frame["d_hat"], frame["s_hat"]))


class CalibratedQuoteCenter(TwoSidedQuotes):
    name = "calm_direct_settlement"
    DEFAULTS = {"direct_settlement": False}

    def fit_predict(self, split, params):
        if not params["direct_settlement"]:
            return super().fit_predict(split, {"two_sided": True})
        base = super().fit_predict(split, {"two_sided": False})
        train = split.train_df
        train = train[near_neutral(train, train) & (train["signed_mw"] != 0)]
        raw = settlement_design(train)
        center = raw.mean(axis=0)
        scale = raw.std(axis=0)
        scale[scale < 1e-8] = 1.0
        inputs = np.column_stack((np.ones(len(train)), (raw - center) / scale))
        error = (train[TARGET] - self.quote_center(train)).to_numpy()
        median = np.median(error)
        transition = max(1.0, 1.4826 * np.median(np.abs(error - median)))

        def loss(coefficients):
            residual = inputs @ coefficients - error
            clipped = np.clip(residual, -transition, transition)
            tail = np.abs(residual - clipped)
            penalty = np.r_[0.0, RIDGE * coefficients[1:]]
            value = np.sum(0.5 * clipped**2 + transition * tail) + 0.5 * coefficients @ penalty
            return value, inputs.T @ clipped + penalty

        initial = np.r_[median, np.zeros(raw.shape[1])]
        fit = minimize(loss, initial, jac=True, method="L-BFGS-B")
        if not fit.success:
            raise RuntimeError(f"Settlement fit failed: {fit.message}")
        test = split.test_df
        correction = fit.x[0] + ((settlement_design(test) - center) / scale) @ fit.x[1:]
        return self.replace_quotes(split, base, self.quote_center(test) + correction)


class TwoSidedMarket(LaterOpeningCalmMarket):
    def __init__(self):
        super().__init__()
        self.name = "market_live_two_sided_fresh" if self.fresh else "market_live_two_sided"
        self.settlement_fresh = bool(os.getenv("SF_CALM_SETTLEMENT_FRESH"))
        if self.settlement_fresh:
            self.name = "market_live_direct_settlement_fresh"

    def load_split(self, zone):
        if not self.settlement_fresh:
            return super().load_split(zone)
        if zone != "dev":
            raise ValueError("Dev only")
        frame = replay(single_order_reference=True)
        delivery = frame[TIME].dt.strftime("%Y-%m-%d")
        train = frame[delivery <= "2025-06-05"]
        test = frame[delivery >= "2025-07-27"]
        if test.empty or not test[TIME].is_unique:
            raise ValueError("Expected fresh, unique rounds after July 26")
        return DatasetSplit(zone, train, test, TARGET, TIME, FEATURES + RESIDUAL_LOAD_FEATURES)

    def score(self, split, orders):
        output = MarketProblem.score(self, split, orders)
        frame = split.test_df
        clearing = frame[DA].to_numpy()
        markout = frame[TARGET].to_numpy() - clearing
        calm = np.abs(markout) <= np.quantile(np.abs(markout), 0.25)
        base = TwoSidedQuotes().fit_predict(split, {"two_sided": False})
        base_position = filled_position(base, clearing)
        new_position = filled_position(orders, clearing)
        delta = (new_position - base_position) * markout
        opposite = (new_position != 0) & (np.sign(new_position) != np.sign(base[:, 0, 1]))
        both = orders[:, 1, 1] != 0
        quote_center = orders[:, :2, 0].mean(axis=1)
        center_mae = np.abs(quote_center[both] - frame[TARGET].to_numpy()[both])
        buy_cap = frame[LIMITS[0]].to_numpy()
        cap_metrics = {
            f"calm_PnL_delta_at_{cap:g}MW": float(delta[calm & (buy_cap == cap)].sum())
            for cap in np.unique(buy_cap)
        }
        return replace(output, extra_metrics={
            **output.extra_metrics,
            "hours_quoted_both_sides": float(both.sum()),
            "opposite_side_fills": float(np.count_nonzero(opposite)),
            "opposite_calm_fills": float(np.count_nonzero(opposite & calm)),
            "calm_filled_delta_MWh": float((np.abs(new_position[calm]) - np.abs(base_position[calm])).sum()),
            "calm_PnL_delta": float(delta[calm].sum()),
            **cap_metrics,
            **({"quote_center_MAE": float(center_mae.mean())} if both.any() else {}),
        })


if __name__ == "__main__":
    cli.get_problem = lambda name: TwoSidedMarket()
    raise SystemExit(cli.main())
