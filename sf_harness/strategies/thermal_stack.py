"""Test a day-ahead price curve with a transition to higher-priced thermal bids."""

from __future__ import annotations

import numpy as np

from bot import _v1_core as v1, strategy_v2
from sf_harness.problems.market import DA, TIME
from sf_harness.strategies.market_base import MarketV2


def stack_features(features):
    net_load_gw = features["rl"].to_numpy()
    # Archived cheap thermal supply spans roughly 5–9 GW. Allow a different
    # DA price slope through that range and on either side of it.
    return features.assign(
        cheap_thermal_entry=np.maximum(net_load_gw - 5.0, 0),
        cheap_thermal_exit=np.maximum(net_load_gw - 9.0, 0),
    ).to_numpy()


class ThermalStack(MarketV2):
    name = "thermal_stack"
    DEFAULTS = {"enabled": False}

    def adjust(self, train, day, spread, da):
        historical = v1.features(train, v1.providers(train.columns))
        outlook = v1.features(day, v1.providers(day.columns))
        model = v1.ridge_fit(stack_features(historical), train[DA].to_numpy(), strategy_v2.LAM)
        adjusted = v1.ridge_predict(model, stack_features(outlook))
        return spread, np.where(outlook["rl"] <= 9.0, adjusted, da)


class PerfectDayAhead(MarketV2):
    name = "thermal_stack_perfect_da"
    DEFAULTS = ThermalStack.DEFAULTS
    ORACLE = True

    def fit_predict(self, split, params):
        self.realised_da = split.test_df.set_index(TIME)[DA]
        return super().fit_predict(split, params | {"enabled": True})

    def adjust(self, train, day, spread, da):
        return spread, self.realised_da.reindex(day[TIME]).to_numpy()


class PerfectLowNetLoadDayAhead(PerfectDayAhead):
    name = "thermal_stack_perfect_low_da"

    def adjust(self, train, day, spread, da):
        outlook = v1.features(day, v1.providers(day.columns))
        _, exact = super().adjust(train, day, spread, da)
        return spread, np.where(outlook["rl"] <= 9.0, exact, da)
