"""Re-clear the frozen Round 2 Saturday books on reconciled organizer curves."""

from __future__ import annotations

from collections import defaultdict
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from bot._v2_backtest import clear_book
from bot.impact import clear
from research.round2_saturday.official import OfficialSaturdayReplay
from sf_harness.core import EvaluationOutput, compute_data_fingerprint
from sf_harness.problems.live_market import PRICE, SETTLEMENT

IMPACTS = (0.0087, 0.02, 0.028)
TICK_TOLERANCE = 0.005
MW_TOLERANCE = 0.0011


def read_bundle(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def accepted_book(asset, official_dir):
    book = asset["book"]
    archive = official_dir / f"{asset['day']}.json.gz"
    if book is None and archive.exists():
        reference = read_bundle(archive)
        if str(reference["release"]["source_round_id"]) != str(asset["round"]):
            return None
        book = reference.get("book")
    if book is None or book.get("voided_by") or str(book["round_id"]) != str(asset["round"]):
        return None
    if str(book["game_id"]) != str(asset["game"]):
        return None
    orders = book.get("orders") or []
    if not book["revision"] and not orders:
        return orders
    score = book.get("score") or {}
    if not score.get("pnl_complete") or any(not r.get("pnl_available") for r in orders):
        return None
    if abs(sum(r["pnl_eur"] for r in orders) - score["pnl_eur"]) > TICK_TOLERANCE:
        return None
    return orders


def residual_curves(product, accepted, price_observed, team_net):
    price, supply, demand = (np.asarray(product[k], float) for k in
                             ("price_eur_mwh", "cumulative_supply_mw", "cumulative_demand_mw"))
    if len(price) < 2 or not (len(price) == len(supply) == len(demand)):
        return None
    if not np.isfinite([price, supply, demand]).all() or np.any(np.diff(price) <= 0):
        return None
    da_full = clear(price, supply, demand)[0]
    if not np.isfinite(da_full) or abs(da_full - price_observed) > TICK_TOLERANCE:
        return None
    own_book = [(order["side"], order["price_eur_mwh"], order["volume_mw"]) for order in accepted]
    for side, limit, volume in own_book:
        if side == "buy":
            demand -= np.where(price <= limit + 1e-8, volume, 0.0)
        elif side == "sell":
            supply -= np.where(price >= limit - 1e-8, volume, 0.0)
        else:
            return None
    if min(supply.min(), demand.min()) < -MW_TOLERANCE:
        return None
    supply = np.maximum(supply, 0)
    demand = np.maximum(demand, 0)
    _, expected_price, expected_fill = clear_book(price, supply, demand, own_book)
    actual_fill = [order["filled_mw"] or 0.0 for order in accepted]
    actual_net = sum((1 if side == "buy" else -1) * qty
                     for (side, _, _), qty in zip(own_book, actual_fill))
    if np.isfinite(team_net) and abs(team_net - actual_net) > MW_TOLERANCE:
        return None
    if not np.isfinite(expected_price) or abs(expected_price - price_observed) > TICK_TOLERANCE:
        return None
    if not np.allclose(actual_fill, expected_fill, atol=MW_TOLERANCE, rtol=0):
        return None
    return price, supply, demand, actual_net


def replay_hour(residual, orders, settlement):
    price, supply, demand, actual_net = residual
    hypothetical = [("buy" if side == 1 else "sell", float(limit), float(volume))
                    for side, limit, volume in orders if volume > 0 and side in (-1, 1)]
    _, da, fills = clear_book(price, supply, demand, hypothetical)
    energy = sum((1 if side == "buy" else -1) * fill
                 for (side, _, _), fill in zip(hypothetical, fills))
    if not np.isfinite(da):
        raise ValueError("Hypothetical book has no finite clearing price")
    return energy, [energy * (settlement - da - k * (energy - actual_net)) for k in IMPACTS]


class CurveSaturdayReplay(OfficialSaturdayReplay):
    name = "round2_saturday_curves"
    weekday = 5
    weekday_label = "Saturday"

    def score(self, split, y_pred):
        frame = split.test_df
        curve_dir = Path(os.environ["SF_ROUND2_CURVES"])
        official_dir = Path(os.environ["SF_ROUND2_OFFICIAL"])
        periods, versions, daily = [], [], []
        timestamps, pnl_trace, volume_trace = [], [], []
        saturday_count = released_count = book_count = complete = 0
        for offset in range(0, len(frame), 24):
            day = frame["delivery_utc"].iloc[offset]
            if day.day_of_week != self.weekday:
                continue
            saturday_count += 1
            period = day.strftime("%Y-%m-%d")
            path = curve_dir / f"{period}.json.gz"
            if not path.is_file():
                continue
            asset = read_bundle(path)
            response = asset["curves"]
            market_days = response.get("days") or []
            if len(market_days) != 1:
                continue
            release = market_days[0]
            if (asset["day"] != period or str(release.get("source_round_id")) != str(asset["round"])
                    or not release["available"] or release.get("voided_by")
                    or str(response.get("game_id", asset["game"])) != str(asset["game"])
                    or response.get("history_revision", asset["revision"]) != asset["revision"]):
                continue
            released_count += 1
            orders = accepted_book(asset, official_dir)
            if orders is None:
                continue
            book_count += 1
            products = {pd.Timestamp(p["delivery_start"]): p for p in response["products"]}
            by_time = defaultdict(list)
            for order in orders:
                by_time[pd.Timestamp(order["delivery_utc"])].append(order)
            valid, pnl = [], []
            for ordinal in range(offset + 6, offset + 24):
                row = frame.iloc[ordinal]
                t = row["delivery_utc"]
                product = products.get(t)
                if product is None:
                    continue
                residual = residual_curves(product, by_time[t], row[PRICE], row["team_mwh"])
                if residual is None:
                    continue
                volume, values = replay_hour(residual, y_pred[ordinal], row[SETTLEMENT])
                valid.append(t)
                timestamps.append(t.isoformat())
                pnl_trace.append(values[1])
                volume_trace.append(volume)
                pnl.append(values)
            if not valid:
                continue
            periods.append(period)
            daily.append(np.sum(pnl, axis=0))
            versions.append([period, sha256(path.read_bytes()).hexdigest(), [t.hour for t in valid]])
            complete += len(valid) == 18
        if not daily:
            raise ValueError(f"No {self.weekday_label} curves reproduced the final accepted books")
        values = np.asarray(daily)
        fp = compute_data_fingerprint(self.name, split.zone, periods,
                                      np.column_stack((frame[PRICE], frame[SETTLEMENT])),
                                      {"snapshot": self.snapshot, "curves": versions, "impacts": IMPACTS})
        extras = {f"total_pnl_k_{k:g}": float(values[:, j].sum()) for j, k in enumerate(IMPACTS)}
        days = f"{self.weekday_label.lower()}s"
        extras.update({f"{days}_scored": len(periods), f"{days}_in_panel": saturday_count,
                       f"{days}_with_released_curves": released_count,
                       f"{days}_with_accepted_book": book_count,
                       f"{days}_with_all_active_hours": complete,
                       "validated_trading_hours": len(timestamps)})
        return EvaluationOutput(
            self.metric_name, True, periods, values[:, 1], fp, timestamps=timestamps,
            regimes=[self.weekday_label] * len(periods), extra_metrics=extras,
            hourly_results={"pnl_eur": pnl_trace, "net_energy_mwh": volume_trace},
        )


def main():
    import sf_harness.cli as cli
    from sf_harness import problems

    registry = problems._build_registry
    with patch.object(problems, "_build_registry",
                      side_effect=lambda: {**registry(), CurveSaturdayReplay.name: CurveSaturdayReplay()}):
        return cli.main()


if __name__ == "__main__":
    raise SystemExit(main())
