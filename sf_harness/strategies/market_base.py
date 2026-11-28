"""V2 order baseline and extension points for the market research panel."""

from __future__ import annotations

import numpy as np
import pandas as pd

from bot import _v1_core as v1, _v2_core as v2
from bot import strategy_v2
from bot.run import clip
from sf_harness.problems.market import DA, LIMITS, MAX_ORDERS_PER_SIDE, TARGET, TIME, archive_frame


def _recent(frame: pd.DataFrame, days: pd.Series) -> pd.DataFrame:
    spreads = frame[[TIME, "spread_eur_mwh"]].rename(columns={"spread_eur_mwh": "spread"})
    return v1.recent_spreads(spreads, days)


class MarketV2:
    name = "market_v2"
    DEFAULTS: dict = {}

    def adjust(self, train, day, spread, da):
        return spread, da

    def ladder(self, spread, da, cap, n, lo, hi):
        return strategy_v2.ladder(spread, da, cap, n, lo, hi)

    def make_book(self, train, day, spread, da):
        limits = day.iloc[0]
        lo, hi = limits["price_floor_eur_mwh"], limits["price_cap_eur_mwh"]
        n = int(limits["max_orders_per_side_per_product"])
        orders = []
        for stamp, s, d in zip(day[TIME], spread, da):
            side = "buy" if s > 0 else "sell"
            cap = limits[f"max_{side}_mw_per_product"]
            for side, price, volume in self.ladder(s, d, cap, n, lo, hi):
                orders.append(dict(delivery_utc=stamp, side=side, price_eur_mwh=price, volume_mw=volume))
        return orders

    def fit_predict(self, split, params):
        test = split.test_df
        slots = 2 * MAX_ORDERS_PER_SIDE
        result = np.zeros((len(test), slots, 2))
        days = test[TIME].dt.floor("D")
        observed = pd.concat([split.train_df[[TIME, "spread_eur_mwh"]], test[[TIME, "spread_eur_mwh"]]])
        known = test[[TIME, *split.feature_cols]].merge(_recent(observed, days), on=TIME)
        known[LIMITS[2]] = known[LIMITS[2]].clip(1, MAX_ORDERS_PER_SIDE).astype(int)
        enabled = bool(params.get("enabled"))
        if enabled:
            archive = archive_frame()
            train_frame = archive.merge(_recent(archive, archive[TIME].dt.floor("D")), on=TIME)
            train_frame = train_frame.dropna(subset=[TARGET, DA, "spread_eur_mwh"])
        last_train_ns = int(v2.training_arrays()["t"].max()) + 1
        fit_cache = {}
        for _, day in known.groupby(days.to_numpy(), sort=False):
            gate = pd.Timestamp(day["gate_utc"].iloc[0])
            cutoff = min(gate.value, last_train_ns)
            extras = all(col in day and day[col].notna().all() for col in v2.EXTRA_COLS)
            key = (cutoff, extras)
            if key not in fit_cache:
                fit_cache[key] = v2.fitted(cutoff, extras, strategy_v2.LAM)
            spread, da = v2.predict(fit_cache[key], day)
            if enabled:
                train = train_frame.iloc[:int(train_frame["end_utc"].searchsorted(gate, side="right"))]
                spread, da = self.adjust(train, day, spread, da)
                orders = self.make_book(train, day, spread, da)
            else:
                orders = MarketV2.make_book(MarketV2(), None, day, spread, da)
            positions = dict(zip(day[TIME], day.index))
            counts = dict.fromkeys(positions, 0)
            limits = day.iloc[0][list(LIMITS)].to_dict()
            for order in clip(orders, limits, set(positions)):
                stamp = order.delivery_utc
                index, slot = positions[stamp], counts[stamp]
                signed = order.volume_mw if order.side == "buy" else -order.volume_mw
                result[index, slot] = [order.price_eur_mwh, signed]
                counts[stamp] += 1
        return result
