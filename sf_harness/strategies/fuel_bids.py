"""Measure the constant-fuel DA forecast as a v2 limit-price input."""

from __future__ import annotations

import numpy as np
import pandas as pd

from sf_harness.problems.market import TIME
from sf_harness.strategies.fuel_day_ahead import ConstantFuelDayAhead
from sf_harness.strategies.market_base import MarketV2


class FuelBidV2(MarketV2):
    name = "fuel_bid_v2"
    DEFAULTS = {"fuel_bid_anchor": False}

    def fit_predict(self, split, params):
        enabled = params["fuel_bid_anchor"]
        if enabled:
            prices = ConstantFuelDayAhead().fit_predict(split, {"fuel_stack": True})
            self.fuel_prices = pd.Series(prices, index=split.test_df[TIME])
        return super().fit_predict(split, {"enabled": enabled})

    def adjust(self, train, day, spread, da):
        return spread, self.fuel_prices.reindex(day[TIME]).to_numpy()


class FuelBidAttribution:
    """Emit both causal books for the paired fill scorer."""

    name = "fuel_bid_attribution"
    DEFAULTS = {}

    def fit_predict(self, split, params):
        strategy = FuelBidV2()
        return np.stack((
            strategy.fit_predict(split, {"fuel_bid_anchor": False}),
            strategy.fit_predict(split, {"fuel_bid_anchor": True}),
        ), axis=1)
