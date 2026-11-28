"""Run the market scorer on the full walk-forward archive from July 2023."""

from __future__ import annotations

import pandas as pd

from bot.features import OUTCOME_COLS
from sf_harness.core import DatasetSplit
from sf_harness.problems.da_price import FUEL_COLUMNS
from sf_harness.problems.market import DA, TARGET, TIME, MarketProblem, archive_frame


class FuelArchiveProblem(MarketProblem):
    def __init__(self, name):
        super().__init__(name, 20.0)

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("The full historical backtest is a dev-only panel")
        history = archive_frame()
        day = history[TIME].dt.floor("D")
        settled = history[[DA, TARGET, *FUEL_COLUMNS]].notna().all(axis=1)
        complete = settled.groupby(day).transform("sum").eq(24) & day.map(day.value_counts()).eq(24)
        history = history.loc[complete].assign(
            max_buy_mw_per_product=self.historical_cap,
            max_sell_mw_per_product=self.historical_cap,
            max_orders_per_side_per_product=1,
            price_floor_eur_mwh=-500.0,
            price_cap_eur_mwh=1200.0,
        )
        is_test = history[TIME].ge(pd.Timestamp("2023-07-01", tz="UTC"))
        outcomes = {*OUTCOME_COLS, "end_utc", TIME}
        features = [col for col in history if col not in outcomes]
        return DatasetSplit(
            zone, history.loc[~is_test].reset_index(drop=True), history.loc[is_test].reset_index(drop=True),
            TARGET, TIME, features,
        )
