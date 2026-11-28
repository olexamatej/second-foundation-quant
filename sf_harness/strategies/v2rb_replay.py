"""Walk-forward replay of the upstream v2rb book with fold-local forecast state."""

from __future__ import annotations

import numpy as np
import pandas as pd

from bot import _v2_core as v2, _v2r_core as v2r, _v2rb_core as v2rb
from bot import strategy_v2, strategy_v2rb, strategy_v2rd
from bot.run import clip
from sf_harness.core import DatasetSplit
from sf_harness.problems.market import DA, LIMITS, MAX_ORDERS_PER_SIDE, TIME
from sf_harness.strategies.market_base import _recent

SPREAD = "spread_eur_mwh"


def hourly_bias(
    observed_da: pd.DataFrame, forecasts: dict[pd.Timestamp, float], pooled: float
) -> np.ndarray:
    """Estimate hour deviations with adjacent-hour pooling and shrinkage to the weekly mean."""
    hours = observed_da[TIME].dt.hour
    errors = observed_da["da"] - observed_da[TIME].map(forecasts)
    grouped = errors.groupby(hours).agg(["sum", "count"]).reindex(range(24), fill_value=0)
    count = grouped["count"].to_numpy()
    centered = grouped["sum"].to_numpy() - pooled * count
    # Pool neighboring clock hours. Four prior observations pull thin hours to the global mean.
    total = centered + 0.5 * (np.roll(centered, 1) + np.roll(centered, -1))
    weight = count + 0.5 * (np.roll(count, 1) + np.roll(count, -1))
    return pooled + total / (weight + 4)


class V2RBReplay:
    name = "v2rb_replay"
    DEFAULTS = {"hourly_da_bias": False}

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        return spread

    def adjust_day_ahead(self, split, params, day, da, cutoff):
        return da

    def fit_predict(self, split: DatasetSplit, params: dict) -> np.ndarray:
        test = split.test_df
        train = split.train_df
        # Reconstruct recent v2rb state from real historical gates. Live input starts at
        # the archive boundary, so replay starts without unpublished live forecasts.
        archive_panel = test[TIME].min() <= train[TIME].max() + pd.Timedelta(hours=1)
        features = [TIME, *split.feature_cols]
        if archive_panel and all(c in train for c in v2.EXTRA_COLS) and v2.EXTRA_COLS[0] in features:
            cutoff = test[TIME].min() - pd.Timedelta(days=30)
            warmup = train[train[TIME].ge(cutoff)].assign(**test.iloc[0][list(LIMITS)].to_dict())
            frame = pd.concat([warmup[features], test[features]], ignore_index=True)
        else:
            frame = test[features].copy()

        observed = (
            pd.concat([train[[TIME, DA, SPREAD]], test[[TIME, DA, SPREAD]]], ignore_index=True)
            .rename(columns={DA: "da", SPREAD: "spread"})
        )
        observed[TIME] = pd.to_datetime(observed[TIME], utc=True)
        observed = observed.sort_values(TIME)
        frame[TIME] = pd.to_datetime(frame[TIME], utc=True)
        days = frame[TIME].dt.floor("D")
        recent = _recent(observed.rename(columns={"spread": SPREAD}), days)
        morning = v2r.lag1_features(observed, days)
        known = frame.merge(recent, on=TIME, validate="one_to_one").merge(
            morning, on=TIME, validate="one_to_one"
        )
        known[LIMITS[2]] = known[LIMITS[2]].clip(1, MAX_ORDERS_PER_SIDE).astype(int)

        result = np.zeros((len(test), 2 * MAX_ORDERS_PER_SIDE, 2))
        index_by_stamp = dict(zip(test[TIME], test.index))
        da_store: dict[pd.Timestamp, float] = {}
        spread_store: dict[pd.Timestamp, float] = {}
        fit_end = int(v2.training_arrays()["t"].max()) + 1
        for date, day in known.groupby(days.to_numpy(), sort=False):
            gate = pd.Timestamp(day["gate_utc"].iloc[0])
            cutoff = min(gate.value, fit_end)
            extras = all(c in day and day[c].notna().all() for c in v2.EXTRA_COLS)
            model = v2r.fitted(cutoff, extras, strategy_v2.LAM)
            spread, da = v2.predict(model["base"], day)
            da = self.adjust_day_ahead(split, params, day, da, cutoff)
            lag = day[list(v2r.LAG1_COLS)].to_numpy()
            has_morning = np.isfinite(lag).all()
            if has_morning:
                spread = spread + v2r.overlay(model, lag)

            gate_end = gate - pd.Timedelta(hours=1)
            begin = observed[TIME].searchsorted(gate - pd.Timedelta(days=120))
            end = observed[TIME].searchsorted(gate_end, side="right")
            released = observed.iloc[begin:end]
            recent_da = released[released[TIME].ge(gate - strategy_v2rd.WINDOW)]
            bias, count = strategy_v2rd.bias(recent_da, gate, da_store)
            bias_is_valid = count >= strategy_v2rd.MIN_HOURS and abs(bias) <= strategy_v2rd.MAX_ABS_BIAS
            adjustment = 0.0
            if has_morning:
                if bias_is_valid:
                    adjustment = bias
                    if params["hourly_da_bias"]:
                        adjustment = hourly_bias(recent_da, da_store, bias)[day[TIME].dt.hour.to_numpy()]
                # Store the raw v2r forecast for later drift updates, before changing today's book.
                spread_store.update(zip(day[TIME], spread))
                shift = v2rb.shift(
                    released, pd.Series(spread_store), date, strategy_v2rb.K, strategy_v2rb.HALF_LIFE,
                    strategy_v2rb.MIN_DAYS, strategy_v2rb.CAP,
                )
                if shift is not None:
                    spread = spread + shift
            da_store.update(zip(day[TIME], da))
            if day[TIME].iloc[0] not in index_by_stamp:
                continue
            if has_morning:
                spread = self.adjust_spread(split, params, day, spread, cutoff, extras)
            limits = day.iloc[0][list(LIMITS)].to_dict()
            products = day[TIME].tolist()
            brief = {"products": products, "order_constraints": limits}
            pred = pd.DataFrame({"s_hat": spread, "d_hat": da + adjustment})
            counts = dict.fromkeys(products, 0)
            for order in clip(strategy_v2rd.book(brief, pred, 0.0), limits, set(products)):
                stamp = order.delivery_utc
                signed = order.volume_mw if order.side == "buy" else -order.volume_mw
                result[index_by_stamp[stamp], counts[stamp]] = [order.price_eur_mwh, signed]
                counts[stamp] += 1
        return result
