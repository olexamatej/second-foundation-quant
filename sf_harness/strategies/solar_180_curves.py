"""Re-clear the frozen daily solar model on captured 180 MW live auctions."""

from collections import Counter, defaultdict
from dataclasses import replace
from datetime import date
from functools import cache
import base64
import gzip
import hashlib
import json

import numpy as np
import pandas as pd

from bot._v2_backtest import clear_book
from bot.impact import _insert_level, clear_with_order
from sf_harness.core import compute_data_fingerprint
from sf_harness.problems.live_market import PRICE, SETTLEMENT
from sf_harness.strategies.solar_energy_ridge import SolarEnergyReplay

START = date(2026, 11, 23)
STOP = date(2026, 12, 22)
SETTLEMENT_IMPACTS = {"0087": 0.0, "0200": 0.0113, "0280": 0.0193}
PRIMARY = "0200"
PRICE_TOLERANCE = .011
FILL_TOLERANCE = .0016


@cache
def assets():
    from sf_harness.strategies._solar_180_curve_inputs import DATA

    raw = gzip.decompress(base64.b64decode(DATA))
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def signed_net(book, fills):
    return float(sum((1 if side == "buy" else -1) * q
                     for (side, _, _), q in zip(book, fills, strict=True)))


def cleared_book(price, supply, demand, trades):
    if len(trades) == 1:
        side, limit, size = trades[0]
        da, qty = clear_with_order(price, supply, demand, side, size, limit)
        return da, signed_net(trades, [qty])
    _, da, fills = clear_book(price, supply, demand, trades)
    if trades:
        side, limit, size = trades[0]
        for _, p, _ in trades:
            price, supply, demand = _insert_level(price, supply, demand, p)
        supply, demand = supply.copy(), demand.copy()
        for s, p, q in trades[1:]:
            if s == "buy":
                demand[price <= p] += q
            else:
                supply[price >= p] += q
        check_price, check_fill = clear_with_order(price, supply, demand, side, size, limit)
        if abs(check_price - da) > 1e-6 or abs(check_fill - fills[0]) > 1e-4:
            raise ValueError("joint_book_parity")
    return da, signed_net(trades, fills)


def residual_curve(product, receipts, recorded_da, recorded_settlement):
    price, supply, demand = (np.asarray(product[k], float) for k in
                             ("price_eur_mwh", "cumulative_supply_mw", "cumulative_demand_mw"))
    if (len(price) < 2 or not (len(price) == len(supply) == len(demand))
            or not np.isfinite([price, supply, demand]).all() or (np.diff(price) < 0).any()):
        raise ValueError("curve_axis")
    price, first, counts = np.unique(price, return_index=True, return_counts=True)
    # Inclusive at equal prices: last supply and first demand.
    supply = supply[first + counts - 1]
    demand = demand[first]
    original = [(r["side"], float(r["price_eur_mwh"]), float(r["volume_mw"])) for r in receipts]
    if any(s not in ("buy", "sell") for s, _, _ in original):
        raise ValueError("receipt_side")
    for side, limit, qty in original:
        if side == "buy":
            demand[price <= limit + 1e-8] -= qty
        else:
            supply[price >= limit - 1e-8] -= qty
    if min(supply.min(), demand.min()) < -.005:
        raise ValueError("strip_negative")
    supply = np.maximum(supply, 0)
    demand = np.maximum(demand, 0)
    _, add_back, expected = clear_book(price, supply, demand, original)
    fills = np.array([float(r["filled_mw"] or 0) for r in receipts])
    price_error = abs(add_back - recorded_da)
    fill_error = float(np.max(abs(expected - fills), initial=0))
    if not np.isfinite(add_back) or price_error > PRICE_TOLERANCE:
        raise ValueError("add_back_price")
    if fill_error > FILL_TOLERANCE:
        raise ValueError("add_back_fill")
    if any(abs(float(r["realised_price_eur_mwh"]) - recorded_settlement) > PRICE_TOLERANCE
           or abs(float(r["day_ahead_price_eur_mwh"]) - recorded_da) > PRICE_TOLERANCE for r in receipts):
        raise ValueError("receipt_price")
    return price, supply, demand, signed_net(original, fills), price_error, fill_error


def matched_day(data, rows, round_id, version, game, revision):
    """Verify source round, outcome prices, full auction grid, and complete team book."""
    if (str(data["round_id"]) != str(round_id) or str(data["data_version"]) != str(version)
            or str(data["game"]) != str(game) or data["revision"] != revision):
        raise ValueError("round_or_release_version")
    book = data["book"]
    if str(book["round_id"]) != str(round_id) or str(book["game_id"]) != str(game) or book.get("voided_by"):
        raise ValueError("book_round")
    orders, score = book.get("orders") or [], book.get("score") or {}
    if book["revision"] or orders:
        if not score.get("pnl_complete") or any(not r.get("pnl_available") for r in orders):
            raise ValueError("unreleased_book")
        if abs(sum(r["pnl_eur"] for r in orders) - score["pnl_eur"]) > .005:
            raise ValueError("book_cash")
    by_hour = defaultdict(list)
    for order in orders:
        by_hour[pd.Timestamp(order["delivery_utc"])].append(order)
    curves = {pd.Timestamp(row["delivery_start"]): row for row in data["products"]}
    market = {pd.Timestamp(row["delivery_start"]): row for row in data["market"]}
    hours = set(rows["delivery_utc"])
    if set(curves) != hours or set(market) != hours or not set(by_hour) <= hours:
        raise ValueError("hour_grid")
    for stamp, da, settle in zip(rows["delivery_utc"], rows[PRICE], rows[SETTLEMENT], strict=True):
        raw = market[stamp]
        if (not raw["realised_available"] or abs(raw["day_ahead_price_eur_mwh"] - da) > 1e-6
                or abs(raw["settlement_price_eur_mwh"] - settle) > 1e-6):
            raise ValueError("market_release_price")
        yield stamp, settle, residual_curve(curves[stamp], by_hour[stamp], da, settle)


class SolarActual180(SolarEnergyReplay):
    name = "solar_energy_observed_180"

    def __init__(self):
        super().__init__()
        self.name = type(self).name
        self.start, self.stop = START, STOP


class SolarCurves180(SolarActual180):
    name = "solar_energy_curves_180"

    def score(self, split, orders):
        observed = super().score(split, orders)
        records, digest = assets()
        reasons = Counter()
        traces, periods = [], []
        price_error = fill_error = 0.0
        caps = split.test_df[["buy_cap", "sell_cap"]].to_numpy()
        for i, (day, pin) in enumerate(zip(observed.period_ids, self.snapshot["rounds"], strict=True)):
            if not np.all(caps[i*24:(i+1)*24] == 180):
                reasons["not_180_mw"] += 1
                continue
            if day not in records:
                reasons["missing_curve"] += 1
                continue
            rows = split.test_df.iloc[i * 24:(i + 1) * 24]
            book = orders[i * 24:(i + 1) * 24]
            round_id, _, version = pin
            try:
                day_trace = []
                market = matched_day(records[day], rows, round_id, version,
                                     self.snapshot["game"], self.snapshot["revision"])
                for (stamp, settlement, curve), tranches in zip(market, book, strict=True):
                    p, s, d, actual_net, dp, dq = curve
                    hypothetical = [("buy" if side > 0 else "sell", float(limit), float(vol))
                                    for side, limit, vol in tranches if side and vol > 0]
                    da, net = cleared_book(p, s, d, hypothetical)
                    if not np.isfinite(da):
                        raise ValueError("unpriced_hypothetical")
                    day_trace.append((stamp.isoformat(), net, dp, dq, *(
                        net * (settlement - da - k * (net - actual_net)) for k in SETTLEMENT_IMPACTS.values()
                    )))
            except (ValueError, KeyError, TypeError) as e:
                reasons[str(e)] += 1
                continue
            traces.extend(day_trace)
            periods.append(day)
            price_error = max(price_error, max(r[2] for r in day_trace))
            fill_error = max(fill_error, max(r[3] for r in day_trace))
        if not periods:
            raise ValueError(f"No 180 MW dates passed curve and add-back verification: {dict(reasons)}")
        trace_cols = ["timestamp", "net", "price_error", "fill_error", *SETTLEMENT_IMPACTS]
        trace = pd.DataFrame(traces, columns=trace_cols)
        metrics = {f"recleared_K{k}_mean_eur_day": float(trace[k].sum() / len(periods))
                   for k in SETTLEMENT_IMPACTS}
        metrics.update({f"rejected_{reason}_days": float(n) for reason, n in reasons.items()})
        config = dict(prices=observed.data_fingerprint, curves=digest, primary=PRIMARY)
        return replace(
            observed, period_ids=periods, period_scores=trace[PRIMARY].to_numpy().reshape(-1, 24).sum(axis=1),
            data_fingerprint=compute_data_fingerprint(self.name, split.zone, periods, None, config),
            timestamps=trace.timestamp.to_list(), regimes=["actual 180 MW"] * len(periods),
            extra_metrics=dict(observed.extra_metrics, **metrics, recleared_days=float(len(periods)),
                               observed_mean_eur_day=float(observed.period_scores.mean()),
                               curve_fixture_days=float(len(records)),
                               max_add_back_price_error_eur=float(price_error),
                               max_add_back_fill_error_mw=float(fill_error)),
            hourly_results={"pnl_eur": trace[PRIMARY].to_list(), "net_energy_mwh": trace.net.to_list(),
                            **{f"pnl_K{k}": trace[k].to_list() for k in SETTLEMENT_IMPACTS}},
        )
