"""Strategy v3: v2 + calendar structure (weekend × hour, day of week) in the spread, imbalance and DA ridges.

Same inputs, sizing and limit-price ladder as v2 (bot/strategy_v2.py); only the model is bot/_v3_core.py.
Any failure in the v3 path falls back to strategy_v2.decide (never bot.strategy, which may import this module).
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from bot import _v2_core as core
from bot import _v3_core as core3
from bot import strategy_v2 as v2


def predict(brief: dict[str, Any], spreads: pd.DataFrame) -> pd.DataFrame | None:
    day = v2.day_frame(brief, spreads)
    if day is None:
        return None
    t_end = int(core.training_arrays()["t"].max()) + 1
    cutoff = min(int(v2._gate(brief).value), t_end)
    extras = all(c in day.columns and day[c].notna().all() for c in core.EXTRA_COLS)
    model = core3.fitted(cutoff, extras, v2.LAM)
    s_hat, d_hat = core3.predict(model, day)
    return pd.DataFrame({"delivery_utc": day["delivery_utc"], "s_hat": s_hat, "d_hat": d_hat})


def _book(brief: dict[str, Any], pred: pd.DataFrame) -> list[dict[str, Any]]:
    lim = brief["order_constraints"]
    lo, hi = lim["price_floor_eur_mwh"], lim["price_cap_eur_mwh"]
    n = int(lim.get("max_orders_per_side_per_product") or 1)
    orders = []
    for product, r in zip(brief["products"], pred.itertuples(index=False)):
        side = "buy" if r.s_hat > 0 else "sell"
        cap = float(lim.get(f"max_{side}_mw_per_product") or 0.0)
        for sd, price, vol in v2.ladder(r.s_hat, r.d_hat, cap, n, lo, hi):
            orders.append({"delivery_utc": product, "side": sd, "price_eur_mwh": price, "volume_mw": vol})
    return orders


_active = False


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    global _active
    if _active:  # v2 → v1's last resort imports bot.strategy; if that is v3, stop at v0 instead of looping
        from bot import strategy_v0

        return strategy_v0.decide(brief, spreads)
    try:
        pred = predict(brief, spreads)
        if pred is not None:
            return _book(brief, pred)
    except Exception:  # noqa: BLE001 — any v3 failure: v2 decides
        pass
    _active = True
    try:
        return v2.decide(brief, spreads)
    finally:
        _active = False
