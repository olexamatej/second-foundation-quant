"""Use fuel-aware bid limits when recent settled fills support them by side."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from sf_harness.problems.fuel_attribution import filled_volume
from sf_harness.problems.market import DA, TARGET, TIME
from sf_harness.strategies.fuel_bids import FuelBidAttribution, FuelBidV2

WINDOW_DAYS = 28
MIN_DAYS = 7


def warmup_split(split):
    first = split.test_df[TIME].iloc[0]
    train = split.train_df
    recent = train.loc[train[TIME].ge(first - pd.Timedelta(days=WINDOW_DAYS + 2))]
    recent = recent.reindex(columns=split.test_df.columns)
    recent = recent.astype({col: split.test_df[col].dtype for col in (TIME, "gate_utc")})
    recent = recent.dropna(subset=[*split.feature_cols, DA, TARGET])
    counts = recent.groupby(recent[TIME].dt.floor("D"))[TIME].transform("size")
    warmup = recent.loc[counts.eq(24)]
    if warmup.empty:
        return split
    return replace(
        split, train_df=train.loc[~train[TIME].isin(warmup[TIME])],
        test_df=pd.concat([warmup, split.test_df], ignore_index=True),
    )


def daily_side_delta(rows, baseline, fuel):
    da, realised = rows[DA].to_numpy(), rows[TARGET].to_numpy()
    changed = filled_volume(fuel, da, realised) - filled_volume(baseline, da, realised)
    pnl = changed * (realised - da)[:, None]
    daily = pd.DataFrame({
        "buy": np.where(baseline[..., 1] > 0, pnl, 0).sum(axis=1),
        "sell": np.where(baseline[..., 1] < 0, pnl, 0).sum(axis=1),
    }).groupby(rows[TIME].dt.floor("D")).sum()
    return daily


class FuelTrailingEdge(FuelBidV2):
    name = "fuel_trailing_edge"
    DEFAULTS = {"fuel_bid_anchor": False, "trailing_edge": False}

    def fit_predict(self, split, params):
        if not params["trailing_edge"]:
            return super().fit_predict(split, params)
        expanded = warmup_split(split)
        books = FuelBidAttribution().fit_predict(expanded, {})
        baseline, fuel = books[:, 0], books[:, 1]
        rows = expanded.test_df
        daily = daily_side_delta(rows, baseline, fuel)
        allowed = self.allowed_sides(daily, rows)
        anchor = np.where(baseline[..., 1] > 0, allowed[:, :1], allowed[:, 1:])
        orders = np.where(anchor[..., None], fuel, baseline)
        return orders[-len(split.test_df):]

    def allowed_sides(self, daily, rows):
        market_days = rows[TIME].dt.floor("D")
        gates = rows["gate_utc"].groupby(market_days).first().reindex(daily.index)
        start = daily.index.searchsorted(daily.index - pd.Timedelta(days=WINDOW_DAYS))
        end = (daily.index + pd.Timedelta(days=1)).searchsorted(gates, side="right")
        totals = np.vstack((np.zeros(2), daily.to_numpy().cumsum(axis=0)))
        allowed = (totals[end] - totals[start] > 0) & ((end - start)[:, None] >= MIN_DAYS)
        return pd.DataFrame(allowed, index=daily.index).reindex(market_days).to_numpy()


class FuelSideOracle(FuelTrailingEdge):
    """Use the fuel anchor on a side when today's shadow PnL would improve."""

    name = "fuel_side_oracle"
    ORACLE = True

    def fit_predict(self, split, params):
        return super().fit_predict(split, params | {"trailing_edge": True})

    def allowed_sides(self, daily, rows):
        return daily.gt(0).reindex(rows[TIME].dt.floor("D")).to_numpy()
