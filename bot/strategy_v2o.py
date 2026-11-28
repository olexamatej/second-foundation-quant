"""Candidate (NOT live): v2 plus a lag-1 regime overlay, hot-reloadable from bot/strategy.py.

Ŝ' = Ŝ + W · m, m = mean realised spread over D−1 00:00–11:00 UTC (the hours released by the gate). If any of those
12 hours is missing from `spreads`, m is unknown and the book is exactly v2's. Research: research/overlay/
(add_p, w=0.25 improves every history window at 20/60/180 MW; no gain on live 01-25..02-09).
"""

from __future__ import annotations

import os
from typing import Any

import numpy as np
import pandas as pd

from bot import strategy_v2 as v2

W = float(os.environ.get("SF_V2O_W", "0.25"))


def lag1_mean(brief: dict[str, Any], spreads: pd.DataFrame) -> float | None:
    """Mean spread of D−1 00–11 UTC, or None unless all 12 hours are known and finite."""
    if spreads is None or not len(spreads):
        return None
    day = pd.Timestamp(min(brief["products"])).tz_convert("UTC").floor("D")
    start = day - pd.Timedelta(days=1)
    hours = pd.date_range(start, periods=12, freq="h")
    s = spreads.drop_duplicates("delivery_utc", keep="last").set_index("delivery_utc")["spread"]
    vals = s.reindex(hours).to_numpy(dtype=float)
    if not np.isfinite(vals).all():
        return None
    return float(vals.mean())


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    pred = v2.predict(brief, spreads)
    if pred is None:
        return v2.decide(brief, spreads)
    m = lag1_mean(brief, spreads)
    shift = W * m if m is not None else 0.0
    lim = brief["order_constraints"]
    lo, hi = lim["price_floor_eur_mwh"], lim["price_cap_eur_mwh"]
    n = int(lim.get("max_orders_per_side_per_product") or 1)
    orders = []
    for product, r in zip(brief["products"], pred.itertuples(index=False)):
        s_hat = r.s_hat + shift
        side = "buy" if s_hat > 0 else "sell"
        cap = float(lim.get(f"max_{side}_mw_per_product") or 0.0)
        for sd, price, vol in v2.ladder(s_hat, r.d_hat, cap, n, lo, hi):
            orders.append({"delivery_utc": product, "side": sd, "price_eur_mwh": price, "volume_mw": vol})
    return orders
