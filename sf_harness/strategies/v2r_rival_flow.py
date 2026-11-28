"""Replay v2r with an optional correction for estimated rival positions."""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import nnls

from bot import _v2_core as v2, _v2r_core as v2r, strategy_v2
from bot.run import clip
from sf_harness.core import harness_home
from sf_harness.problems.market import LIMITS, MAX_ORDERS_PER_SIDE, TIME
from sf_harness.strategies.market_base import MarketV2, _recent

RIVALS = ("Pastikari", "Mixstars")
MIN_FIT_DAYS = 14
FIT_WINDOW = 28
# Proxy fractions for historical zero-team data, based on the earlier live diagnostic.
ARCHIVE_FRACTIONS = np.array([0.5, 0.5, 0.3])


def load_cash() -> dict[str, tuple[float | None, ...]]:
    path = Path(os.environ.get("SF_RIVAL_PNL", harness_home() / "data/market_index/v2r-rival-pnl.json"))
    pnl = json.loads(path.read_text())["pnl"]
    if not pnl["reset"] or pnl["unavailable"] or pnl["released_day"] is None:
        raise ValueError("Rival PnL input must be a full public snapshot")
    ids = {team["team_name"]: team["team_id"] for team in pnl["teams"]}
    return {
        row["delivery_day"]: tuple(row["cash"].get(ids[name]) for name in RIVALS)
        for row in pnl["rounds"] if row["delivery_day"] < pnl["released_day"]
    }


def fit_rivals(samples: list[tuple[pd.Timestamp, np.ndarray, tuple]], gate: pd.Timestamp) -> np.ndarray:
    """Fit only days whose last hour had ended at this auction gate."""
    released = [(x, y) for end, x, y in samples if end <= gate][-FIT_WINDOW:]
    if len(released) < MIN_FIT_DAYS:
        return np.zeros(3)
    x, cash = map(np.asarray, zip(*released))
    pastikari = nnls(x[:, :1], cash[:, 0])[0].clip(0, 1)
    mixstars = nnls(x, cash[:, 1])[0]
    mixstars /= max(1.0, mixstars.sum())
    return np.r_[pastikari, mixstars]


class V2RRivalFlow(MarketV2):
    name = "v2r_rival_flow"
    DEFAULTS = {"rival_flow": False}

    def fit_predict(self, split, params):
        test = split.test_df
        enabled = params["rival_flow"]
        last_train_ns = int(v2.training_arrays()["t"].max()) + 1
        live = test[TIME].iloc[0].value >= last_train_ns
        cash = load_cash() if enabled and live else {}
        days = test[TIME].dt.floor("D")
        observed = pd.concat([split.train_df[[TIME, "spread_eur_mwh"]], test[[TIME, "spread_eur_mwh"]]])
        spreads = observed.rename(columns={"spread_eur_mwh": "spread"})
        known = (
            test[[TIME, *split.feature_cols]]
            .merge(_recent(observed, days), on=TIME, validate="one_to_one")
            .merge(v2r.lag1_features(spreads, days), on=TIME, validate="one_to_one")
        )
        known[LIMITS[2]] = known[LIMITS[2]].clip(1, MAX_ORDERS_PER_SIDE).astype(int)
        result = np.zeros((len(test), 2 * MAX_ORDERS_PER_SIDE, 2))
        samples = []
        for utc_day, day in known.groupby(days.to_numpy(), sort=False):
            limits = day.iloc[0][list(LIMITS)].to_dict()
            gate = pd.Timestamp(day["gate_utc"].iloc[0])
            cutoff = min(gate.value, last_train_ns)
            extras = all(col in day and day[col].notna().all() for col in v2.EXTRA_COLS)
            model = v2r.fitted(cutoff, extras, strategy_v2.LAM)
            base, da = v2.predict(model["base"], day)
            lag = day[list(v2r.LAG1_COLS)].to_numpy()
            has_morning = np.isfinite(lag).all()
            spread = base + v2r.overlay(model, lag) if has_morning else base
            if enabled and has_morning:
                # Each rival can use at most one market cap across the fitted signals.
                rival_base = v2.predict(v2.fitted(cutoff, False, strategy_v2.LAM), day)[0] if extras else base
                cap = min(limits["max_buy_mw_per_product"], limits["max_sell_mw_per_product"])
                fundamental = np.clip(rival_base / (2 * strategy_v2.K_REAL), -cap, cap)
                morning = np.full(len(day), cap * np.sign(lag[0, 0]))
                positions = np.column_stack([fundamental, morning])
                weights = fit_rivals(samples, gate) if live else ARCHIVE_FRACTIONS
                rival_mw = positions @ np.array([weights[0] + weights[1], weights[2]])
                spread -= strategy_v2.K_REAL * rival_mw
                rival_cash = cash.get(utc_day.date().isoformat())
                if rival_cash is not None and all(value is not None for value in rival_cash):
                    realised = test.loc[day.index, "spread_eur_mwh"].to_numpy()
                    samples.append((utc_day + pd.Timedelta(days=1), realised @ positions, rival_cash))

            index_by_stamp = dict(zip(day[TIME], day.index))
            counts = dict.fromkeys(index_by_stamp, 0)
            orders = self.make_book(None, day, spread, da)
            for order in clip(orders, limits, set(index_by_stamp)):
                stamp = order.delivery_utc
                signed = order.volume_mw if order.side == "buy" else -order.volume_mw
                result[index_by_stamp[stamp], counts[stamp]] = order.price_eur_mwh, signed
                counts[stamp] += 1
        return result
