"""Test a marginal-buy veto from the nuclear day-ahead forecast."""

from dataclasses import replace
from functools import cache
from hashlib import sha256
import json
import os
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from bot import strategy_v2, strategy_v2rs
from bot.nuclear_day_ahead import (
    BLOCK_CALIBRATION_GATE, HOUR, OUTAGE, predict_from_day, refit_day_ahead,
)
from research.scripts.nuclear_comparison import NuclearComparisonProblem, SharedBook
from research.scripts.nuclear_fill_eval import exact_fill
from sf_harness.core import DatasetSplit, EvaluationOutput, compute_data_fingerprint
from sf_harness.problems.market import DA, MAX_ORDERS_PER_SIDE, TARGET, TIME, MarketProblem, archive_curves

ARCHIVE = "market_archive_nuclear_buy_veto_20"
LIVE = "market_live_nuclear_buy_veto"
SLOTS = 2 * MAX_ORDERS_PER_SIDE


def eligible(outage, baseline, nuclear, limit, volume):
    return ((outage[:, None] > 0) & (volume > 0)
            & (baseline[:, None] < limit) & (limit <= nuclear[:, None]))


class VetoBook(SharedBook):
    def fit_predict(self, split, params):
        self.forecasts = {}
        return super().fit_predict(split, params)

    def adjust_day_ahead(self, split, params, day, da, cutoff):
        if params["buy_veto"]:
            gate = day["gate_utc"].iloc[0]
            block_cutoff = (min(gate, BLOCK_CALIBRATION_GATE) - HOUR).value + 1
            block, fitted = refit_day_ahead(cutoff, block_cutoff)
            nuclear = predict_from_day(day, fitted, block, self.available_mw(day, block))
            self.forecasts.update(zip(day[TIME], zip(da, nuclear)))
        return da


class ArchiveBuyVeto:
    name = "archive_nuclear_buy_veto"
    DEFAULTS = {"buy_veto": False}

    def fit_predict(self, split, params):
        model = VetoBook()
        with patch.object(strategy_v2, "ladder", strategy_v2rs.ladder):
            base = model.fit_predict(split, params | {
                "hourly_da_bias": False, "their_spread": True, "nuclear_merit_order": False,
            })
        candidate = base.copy()
        if params["buy_veto"]:
            rows = split.test_df
            baseline, nuclear = np.array([model.forecasts[stamp] for stamp in rows[TIME]]).T
            mask = eligible(rows[OUTAGE].to_numpy(), baseline, nuclear, base[:, :, 0], base[:, :, 1])
            candidate[self.choose(split, base, mask)] = 0
        return np.stack((base, candidate), axis=1)

    def choose(self, split, base, mask):
        return mask


class PerfectBuyVeto(ArchiveBuyVeto):
    name = "perfect_nuclear_buy_veto"
    ORACLE = True

    def fit_predict(self, split, params):
        return super().fit_predict(split, params | {"buy_veto": True})

    def choose(self, split, base, mask):
        if np.any(base[:, 1:, 1]):
            raise ValueError("Archive veto expects one order per hour")
        rows = split.test_df
        curves = archive_curves()
        keep = np.zeros_like(mask)
        for i in np.flatnonzero(mask[:, 0]):
            row = rows.iloc[i]
            fill, pnl = exact_fill(curves[row[TIME]], row[TARGET] - row[DA], *base[i, 0])
            keep[i, 0] = fill > 0 and pnl < 0
        return keep


class ArchiveVetoMarket(NuclearComparisonProblem):
    def score(self, split, predictions):
        base, candidate = predictions[:, 0], predictions[:, 1]
        control = super().score(split, base)
        result = super().score(split, candidate)
        removed = removed_mask(base, candidate)
        if np.any(base[:, 1:, 1]):
            raise ValueError("Archive veto expects one order per hour")
        rows = split.test_df
        curves = archive_curves()
        pnl = []
        filled = []
        for i in np.flatnonzero(removed[:, 0]):
            row = rows.iloc[i]
            volume, profit = exact_fill(curves[row[TIME]], row[TARGET] - row[DA], *base[i, 0])
            pnl.append(profit)
            filled.append(volume)
        extras = attribution(pnl, filled, result.period_ids)
        if not np.isclose(-sum(pnl), (result.period_scores - control.period_scores).sum(), atol=1e-5):
            raise ValueError("Vetoed-order PnL does not reconcile to the archive scorer")
        return replace(result, extra_metrics=result.extra_metrics | extras)


def removed_mask(base, candidate):
    removed = (base[:, :, 1] != 0) & (candidate[:, :, 1] == 0)
    if not np.array_equal(candidate, np.where(removed[:, :, None], 0.0, base)):
        raise ValueError("A veto must leave every retained order identical")
    return removed


def attribution(pnl, filled, periods):
    pnl = np.asarray(pnl)
    return {
        "vetoed_orders": float(len(pnl)),
        "vetoed_filled_orders": float(np.count_nonzero(filled)),
        "avoided_losses_EUR_per_day": float(-pnl[pnl < 0].sum() / len(periods)),
        "forfeited_profits_EUR_per_day": float(pnl[pnl > 0].sum() / len(periods)),
    }


LIVE_FORECASTS = ("baseline_da", "nuclear_da", "nuclear_unavailable")
LIMIT_NAMES = [f"limit_{i}" for i in range(SLOTS)]
VOLUME_NAMES = [f"signed_mw_{i}" for i in range(SLOTS)]
PNL_NAMES = [f"settled_pnl_{i}" for i in range(SLOTS)]
FILL_NAMES = [f"settled_fill_{i}" for i in range(SLOTS)]
LIVE_INPUTS = [*LIVE_FORECASTS, *LIMIT_NAMES, *VOLUME_NAMES]


@cache
def live_settlements():
    source = Path(os.environ["SF_NUCLEAR_VETO_LIVE"])
    rounds = json.loads(source.read_text())
    cutoff = (BLOCK_CALIBRATION_GATE - HOUR).value + 1
    installed, _ = refit_day_ahead(cutoff, cutoff)
    records = []
    for round_ in rounds:
        forecast = {pd.Timestamp(r["delivery_utc"]): r for r in round_["forecast"]}
        if len(forecast) != 24:
            continue
        hours = sorted(forecast)
        if [stamp.hour for stamp in hours] != list(range(24)):
            raise ValueError("Expected a full UTC day of forecast hours")
        day = round_["day"]
        side_orders = [[] for _ in hours]
        for order in round_["orders"]:
            side_orders[int(order["hour"])].append(order)
        pnl_values = [float(order["pnl"] or 0) for orders in side_orders for order in orders]
        if not np.isclose(sum(pnl_values), float(round_["pnl_eur"]), atol=0.05, rtol=0):
            raise ValueError(f"Order PnL does not reconcile on {day}")
        for stamp, orders in zip(hours, side_orders):
            row = forecast[stamp]
            if len(orders) > SLOTS:
                raise ValueError(f"Too many live orders on {stamp}")
            limits, volumes, pnl, filled = (np.zeros(SLOTS) for _ in range(4))
            for i, order in enumerate(orders):
                limits[i] = order["price"]
                volumes[i] = order["mw"] if order["side"] == "buy" else -order["mw"]
                pnl[i] = order["pnl"] or 0
                filled[i] = order["filled"] or 0
            records.append({
                TIME: stamp, "pnl": pnl.sum(),
                "baseline_da": row["baseline_da_eur_mwh"], "nuclear_da": row["nuclear_da_eur_mwh"],
                "nuclear_unavailable": installed - row["announced_nuclear_available_mw"],
                **dict(zip(LIMIT_NAMES, limits)), **dict(zip(VOLUME_NAMES, volumes)),
                **dict(zip(PNL_NAMES, pnl)), **dict(zip(FILL_NAMES, filled)),
            })
    if not records:
        raise ValueError("No complete live rounds have matching forecasts and settlements")
    return pd.DataFrame(records).sort_values(TIME).reset_index(drop=True)


class LiveBuyVeto:
    name = "live_nuclear_buy_veto"
    DEFAULTS = {"buy_veto": False}

    def fit_predict(self, split, params):
        rows = split.test_df
        if not params["buy_veto"]:
            return np.zeros((len(rows), SLOTS))
        return eligible(
            rows["nuclear_unavailable"].to_numpy(), rows["baseline_da"].to_numpy(), rows["nuclear_da"].to_numpy(),
            rows[LIMIT_NAMES].to_numpy(), rows[VOLUME_NAMES].to_numpy(),
        )


class LiveVetoMarket(MarketProblem):
    metric_name = "daily_PnL_fixed_clearing"

    def __init__(self, name):
        super().__init__(name, None)

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("Veto shadow is a dev-only panel")
        rows = live_settlements()
        return DatasetSplit(zone, rows.iloc[:0], rows, "pnl", TIME, LIVE_INPUTS)

    def score(self, split, predictions):
        rows = split.test_df
        mask = np.asarray(predictions, dtype=bool)
        outcomes = rows[PNL_NAMES].to_numpy()
        filled = rows[FILL_NAMES].to_numpy()
        # Force the same floating-point reduction order for every veto mask.
        retained = outcomes.copy(order="C")
        retained[mask] = 0.0
        scores = retained.sum(axis=1).reshape(-1, 24).sum(axis=1)
        periods = rows[TIME].iloc[::24].dt.strftime("%Y-%m-%d").tolist()
        fingerprint = compute_data_fingerprint(self.name, split.zone, periods, outcomes.ravel(), {
            "rows": sha256(pd.util.hash_pandas_object(rows).to_numpy().tobytes()).hexdigest(),
        })
        extras = attribution(outcomes[mask], filled[mask], periods)
        outage = rows["nuclear_unavailable"].gt(0).to_numpy()
        extras["hours_with_announced_outage"] = float(outage.sum())
        buys = rows[VOLUME_NAMES].to_numpy() > 0
        extras["buy_orders_during_outages"] = float(np.count_nonzero(buys & outage[:, None]))
        return EvaluationOutput(
            self.metric_name, True, periods, scores, fingerprint,
            extra_metrics=extras,
        )
