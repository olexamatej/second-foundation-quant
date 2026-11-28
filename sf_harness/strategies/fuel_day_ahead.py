"""Fit the v2 day-ahead price ridge with a fuel-cost supply stack."""

from __future__ import annotations

import numpy as np
import pandas as pd

from bot import _v1_core as v1, _v2_core as v2, strategy_v2
from sf_harness.problems.da_price import FUEL_COLUMNS
from sf_harness.problems.market import TIME
from sf_harness.strategies.market_base import _recent


def fuel_costs(quotes):
    gas, coal, carbon = quotes.T
    # Representative thermal efficiencies and emissions in tonnes per MWh electric.
    gas_cost = gas / 0.55 + 0.37 * carbon
    coal_cost = coal / 0.40 + 0.85 * carbon
    return np.column_stack((np.minimum(gas_cost, coal_cost), np.abs(gas_cost - coal_cost)))


def fuel_stack(net_load_gw, quotes):
    # Price exposure moves from cheap thermal to the cheaper fossil fuel,
    # then to the more expensive one as residual demand rises.
    fossil_entry = np.clip((net_load_gw - 5.0) / 4.0, 0.0, 1.0)
    expensive_entry = np.clip((net_load_gw - 9.0) / 6.0, 0.0, 1.0)
    return fuel_costs(quotes) * np.column_stack((fossil_entry, expensive_entry))


class V2DayAhead:
    name = "v2_da_price"
    DEFAULTS = {}

    def commodity_features(self, net_load_gw, quotes):
        return fuel_stack(net_load_gw, quotes)

    def fit_predict(self, split, params):
        quotes = params.get("fuel_stack", False)
        test = split.test_df
        days = test[TIME].dt.floor("D")
        history = pd.concat([split.train_df, test], ignore_index=True)
        known = test[[TIME, *split.feature_cols]].merge(_recent(history, days), on=TIME, validate="one_to_one")
        data = v2.training_arrays()
        train_time = data["t"]
        features = data["F"]
        train_end = int(train_time.max()) + 1
        if quotes:
            fuel = v2.history_frame().reindex(pd.to_datetime(train_time, utc=True))[FUEL_COLUMNS].to_numpy()
            net_load = features[:, data["F_names"].index("rl")]
            features = np.column_stack((features, self.commodity_features(net_load, fuel)))
        valid = np.isfinite(features).all(axis=1)
        out = np.empty(len(test))
        fits = {}
        for _, day in known.groupby(days.to_numpy(), sort=False):
            cutoff = min(day["gate_utc"].iloc[0].value, train_end)
            outlook = v1.features(day, v1.providers(day.columns)).reindex(columns=data["F_names"])
            values = outlook.to_numpy()
            if quotes:
                fuel_features = self.commodity_features(outlook["rl"].to_numpy(), day[FUEL_COLUMNS].to_numpy())
                values = np.column_stack((values, fuel_features))
            if cutoff not in fits:
                past = (train_time < cutoff) & valid
                fits[cutoff] = v1.ridge_fit(features[past], data["d"][past], strategy_v2.LAM)
            out[day.index] = v1.ridge_predict(fits[cutoff], values)
        return out


class FuelDayAhead(V2DayAhead):
    name = "fuel_da_price"
    DEFAULTS = {"fuel_stack": False}


class ConstantFuelDayAhead(FuelDayAhead):
    """Control for the effect of supplying quotes without varying exposure by net load."""

    name = "constant_fuel_da_price"

    def commodity_features(self, net_load_gw, quotes):
        return fuel_costs(quotes)
