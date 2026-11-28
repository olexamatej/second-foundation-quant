"""Compare noncrossing two-sided quotes with the incumbent fixed-side book."""

from dataclasses import replace

import numpy as np

from research.scripts.calm_limit_eval import LaterOpeningCalmMarket, SelectiveExecution
from sf_harness import cli
from sf_harness.problems.market import DA, LIMITS, TARGET, MarketProblem


def filled_position(orders, clearing):
    limits, quantity = orders.transpose(2, 0, 1)
    crosses = np.sign(quantity) * (limits - clearing[:, None]) >= 0
    return np.where(crosses, quantity, 0).sum(axis=1)


class TwoSidedQuotes(SelectiveExecution):
    name = "calm_two_sided_quotes"
    DEFAULTS = {"two_sided": False}

    def fit_predict(self, split, params):
        base = super().fit_predict(split, {"selective_limits": False})
        if not params["two_sided"]:
            return base
        return self.replace_quotes(split, base)

    def replace_quotes(self, split, base):
        frame = split.test_df
        center = self.quote_center(frame)
        lower, upper = frame[LIMITS[3]], frame[LIMITS[4]]
        bid = np.clip(np.round(center - 2, 2), lower, upper)
        ask = np.clip(np.round(center + 2, 2), lower, upper)
        quantity = np.abs(base[:, 0, 1])
        neutral = np.abs(frame["s_hat"]) <= np.quantile(np.abs(split.train_df["s_hat"]), 0.25)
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


class TwoSidedMarket(LaterOpeningCalmMarket):
    def __init__(self):
        super().__init__()
        self.name = "market_live_two_sided_fresh" if self.fresh else "market_live_two_sided"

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
        return replace(output, extra_metrics={
            **output.extra_metrics,
            "hours_quoted_both_sides": float(np.count_nonzero(orders[:, 1, 1])),
            "opposite_side_fills": float(np.count_nonzero(opposite)),
            "opposite_calm_fills": float(np.count_nonzero(opposite & calm)),
            "calm_filled_delta_MWh": float((np.abs(new_position[calm]) - np.abs(base_position[calm])).sum()),
            "calm_PnL_delta": float(delta[calm].sum()),
        })


if __name__ == "__main__":
    cli.get_problem = lambda name: TwoSidedMarket()
    raise SystemExit(cli.main())
