"""Test fill-aware limit prices while preserving the upstream nuclear spread book."""

from dataclasses import replace
from functools import cache
from hashlib import sha256
from unittest.mock import patch

import numpy as np
import pandas as pd

from bot import strategy_v2, strategy_v2rd, strategy_v2rs
from bot._v2_backtest import clear_book
from bot.impact import REALISED_K_IMBALANCE
from research.scripts.nuclear_comparison import NuclearComparisonProblem, SharedBook
from research.scripts.nuclear_merit_eval import exposed_hours
from sf_harness.core import compute_data_fingerprint
from sf_harness.problems.market import DA, LIMITS, TARGET, TIME, archive_curves
from sf_harness.strategies.v2rb_replay import SPREAD

FILL_PANEL = "market_archive_nuclear_fill_20"
IMPACT_COLS = ("taker_sell_impact", "taker_buy_impact")
LIMIT_OFFSETS = (0.0, -5.0, 5.0)
LOOKBACK = pd.Timedelta(days=90)
MIN_HOURS = 24
MIN_DAYS = 10
CAP = 20.0


def quote_limits(price, floor, cap):
    return np.clip(price + np.asarray(LIMIT_OFFSETS), floor, cap)


@cache
def taker_impact():
    rows = {}
    for stamp, curve in archive_curves().items():
        base, sell_price, _ = clear_book(*curve, [("sell", -500.0, CAP)])
        _, buy_price, _ = clear_book(*curve, [("buy", 1200.0, CAP)])
        rows[stamp] = (sell_price - base, buy_price - base)
    return pd.DataFrame.from_dict(rows, orient="index", columns=IMPACT_COLS)


def observe(trace, side, nuclear, split):
    rows = split.test_df
    impacts = rows[IMPACT_COLS[1 if side > 0 else 0]].to_numpy()
    clearing_error = rows[DA].to_numpy() - nuclear[:, 1]
    spread_error = rows[SPREAD].to_numpy() - trace[:, 0]
    return clearing_error, spread_error, impacts


def improve_limits(book, trace, day_ahead, split):
    rows = split.test_df
    active = exposed_hours(split)
    time = rows[TIME].array.as_unit("ns").asi8
    days = rows[TIME].dt.floor("D").array.as_unit("ns").asi8
    end = rows["end_utc"].array.as_unit("ns").asi8
    volume = book[:, 0, 1]
    result = book.copy()
    for side in (-1, 1):
        eligible = active & (np.sign(volume) == side)
        clearing_error, spread_error, impact = observe(trace, side, day_ahead, split)
        for i in np.flatnonzero(eligible):
            gate = rows["gate_utc"].iloc[i]
            lo = time.searchsorted((gate - LOOKBACK).value)
            hi = end.searchsorted(gate.value, side="right")
            past = np.flatnonzero(eligible[lo:hi]) + lo
            unique_days, first = np.unique(days[past], return_index=True)
            if len(past) < MIN_HOURS or len(unique_days) < MIN_DAYS:
                continue

            current_limit = book[i, 0, 0]
            limits = quote_limits(current_limit, rows[LIMITS[3]].iloc[i], rows[LIMITS[4]].iloc[i])
            q = abs(volume[i])
            da_impact = impact[past] * (q / CAP)
            implied_clear = day_ahead[i, 1] + clearing_error[past] + da_impact
            fill = side * (limits[None, :] - implied_clear[:, None]) >= 0
            pnl_if_filled = q * (side * (trace[i, 0] + spread_error[past] - da_impact) - REALISED_K_IMBALANCE * q)
            paired = (fill[:, 1:].astype(float) - fill[:, :1]) * pnl_if_filled[:, None]
            n_per_day = np.diff(np.r_[first, len(past)])
            daily = np.add.reduceat(paired, first, axis=0) / n_per_day[:, None]
            mean = daily.mean(axis=0)
            error = daily.std(axis=0, ddof=1) / np.sqrt(len(daily))
            lower = mean - error
            choice = int(np.argmax(lower))
            if lower[choice] > 0:
                result[i, 0, 0] = limits[choice + 1]
    return result


def exact_fill(curve, actual_spread, price, signed_mw):
    side = "buy" if signed_mw > 0 else "sell"
    base, clearing, filled = clear_book(*curve, [(side, price, abs(signed_mw))])
    net = np.copysign(float(filled[0]), signed_mw)
    pnl = net * (actual_spread - (clearing - base) - REALISED_K_IMBALANCE * net)
    return abs(net), pnl


class NuclearFillExecution:
    name = "nuclear_fill_execution"
    DEFAULTS = {"fill_rule": False, "nuclear_fill_forecast": False}

    def __init__(self):
        self.replays = {}

    def replay(self, split, nuclear):
        # Reuse only byte-equivalent evaluation inputs across ablation rows.
        digest = sha256()
        for frame in (split.train_df, split.test_df):
            digest.update(pd.util.hash_pandas_object(frame, index=True).to_numpy().tobytes())
        key = (digest.digest(), tuple(split.feature_cols), nuclear)
        if key not in self.replays:
            by_hour = {}
            original = strategy_v2rd.book

            def capture(brief, prediction, shift):
                entries = zip(prediction["s_hat"], prediction["d_hat"] + shift)
                by_hour.update(zip(brief["products"], entries))
                return original(brief, prediction, shift)

            with (
                patch.object(strategy_v2rd, "book", capture),
                patch.object(strategy_v2, "ladder", strategy_v2rs.ladder),
            ):
                orders = SharedBook().fit_predict(split, {
                    "hourly_da_bias": False, "their_spread": True, "nuclear_merit_order": nuclear,
                })
            trace = np.array([by_hour[stamp] for stamp in split.test_df[TIME]])
            self.replays[key] = orders, trace
        return self.replays[key]

    def fit_predict(self, split, params):
        base, trace = self.replay(split, False)
        if not params["fill_rule"]:
            return np.stack((base, base), axis=1)
        if params["nuclear_fill_forecast"]:
            _, day_ahead = self.replay(split, True)
        else:
            day_ahead = trace
        return np.stack((base, improve_limits(base, trace, day_ahead, split)), axis=1)


class PerfectFillChoice(NuclearFillExecution):
    name = "perfect_nuclear_fill_choice"
    ORACLE = True

    def fit_predict(self, split, params):
        base, _ = self.replay(split, False)
        amended = base.copy()
        rows = split.test_df
        curves = archive_curves()
        for i in np.flatnonzero(exposed_hours(split) & (base[:, 0, 1] != 0)):
            row = rows.iloc[i]
            price, volume = base[i, 0]
            limits = quote_limits(price, row[LIMITS[3]], row[LIMITS[4]])
            observed_spread = row[TARGET] - row[DA]
            pnl = [exact_fill(curves[row[TIME]], observed_spread, p, volume)[1] for p in limits]
            amended[i, 0, 0] = limits[int(np.argmax(pnl))]
        return np.stack((base, amended), axis=1)


class NuclearFillMarket(NuclearComparisonProblem):
    def load_split(self, zone):
        split = super().load_split(zone)
        impact = taker_impact()

        def join(frame):
            return frame.join(impact, on=TIME, validate="one_to_one")

        return replace(split, train_df=join(split.train_df), test_df=join(split.test_df))

    def score(self, split, predictions):
        control, candidate = predictions[:, 0], predictions[:, 1]
        if not np.array_equal(control[:, :, 1], candidate[:, :, 1]):
            raise ValueError("Fill execution may modify limits only")
        base = super().score(split, control)
        result = super().score(split, candidate)
        rows = split.test_df
        curves = archive_curves()
        changes = np.flatnonzero(control[:, 0, 0] != candidate[:, 0, 0])
        attribution = dict.fromkeys(("extra_profitable", "extra_unprofitable", "avoided_losses",
                                      "missed_profits", "same_fill"), 0.0)
        more = less = 0
        for i in changes:
            row = rows.iloc[i]
            curve = curves[row[TIME]]
            volume = control[i, 0, 1]
            observed_spread = row[TARGET] - row[DA]
            old_fill, old_pnl = exact_fill(curve, observed_spread, control[i, 0, 0], volume)
            new_fill, new_pnl = exact_fill(curve, observed_spread, candidate[i, 0, 0], volume)
            delta = new_pnl - old_pnl
            if new_fill > old_fill + 1e-9:
                key = "extra_profitable" if delta >= 0 else "extra_unprofitable"
                more += 1
            elif new_fill < old_fill - 1e-9:
                key = "avoided_losses" if delta >= 0 else "missed_profits"
                less += 1
            else:
                key = "same_fill"
            attribution[key] += delta
        delta = float((result.period_scores - base.period_scores).sum())
        if not np.isclose(sum(attribution.values()), delta, atol=1e-5):
            raise ValueError("Execution attribution does not reconcile with the official scorer")
        impact_hash = sha256(rows[list(IMPACT_COLS)].to_numpy().tobytes()).hexdigest()
        fingerprint = compute_data_fingerprint(
            self.name, split.zone, result.period_ids, None,
            {"market": result.data_fingerprint, "taker_impact": impact_hash},
        )
        extras = {
            "changed_limits": float(len(changes)), "more_fill_hours": float(more), "less_fill_hours": float(less),
            **{f"{key}_EUR_per_day": pnl / len(result.period_ids) for key, pnl in attribution.items()},
        }
        return replace(result, data_fingerprint=fingerprint, extra_metrics=result.extra_metrics | extras)
