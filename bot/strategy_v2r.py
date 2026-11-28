"""Strategy v2r: v2 + lag-1 spread overlay (bot/_v2r_core.py); D̂, sizing and ladder are v2's, unchanged.

Ŝ = Ŝ_v2 + γ0 + γ1·recent_y12 (mean spread of D−1 00–11 UTC, the hours released by the gate), γ refit per gate on
v2's residual. Fallback chain is v2r → strategy_v2.decide only: any exception, or a D−1 morning missing from
`spreads` (round-data read failed), returns exactly v2's book.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from bot import _v1_core as v1
from bot import _v2_core as core
from bot import _v2r_core as core_r, solar_geometry, solar_seasonality
from bot import strategy_v2 as v2


def warm() -> None:
    """Pre-fit everything a live decide needs (history frame, v2 fits with/without feeds, lag-1 overlay)."""
    t_end = int(core.training_arrays()["t"].max()) + 1
    for extras in (True, False):
        core_r.fitted(t_end, extras, v2.LAM)


def predict(
    brief: dict[str, Any], spreads: pd.DataFrame, *, seasonal_solar: bool = False, physical_solar: bool = False,
) -> pd.DataFrame | None:
    day = v2.day_frame(brief, spreads)
    if day is None:
        return None
    sp = spreads if len(spreads) else v1.history_spreads()
    lag = core_r.lag1_features(sp, day["delivery_utc"].dt.floor("D"))
    lag = day[["delivery_utc"]].merge(lag, on="delivery_utc", how="left")[list(core_r.LAG1_COLS)].to_numpy(float)
    if not pd.notna(lag).all():
        return None
    t_end = int(core.training_arrays()["t"].max()) + 1
    cutoff = min(int(v2._gate(brief).value), t_end)
    extras = all(c in day.columns and day[c].notna().all() for c in core.EXTRA_COLS)
    model = core_r.fitted(cutoff, extras, v2.LAM)
    s_hat, d_hat = core.predict(model["base"], day)
    prediction = pd.DataFrame({"delivery_utc": day["delivery_utc"], "s_hat": s_hat + core_r.overlay(model, lag),
                               "d_hat": d_hat, "s_v2": s_hat})
    if physical_solar:
        prediction["solar_adjustment"] = solar_geometry.spread_adjustment(day, cutoff, extras, v2.LAM)
    elif seasonal_solar:
        prediction["solar_adjustment"] = solar_seasonality.spread_adjustment(day, cutoff, extras, v2.LAM)
    return prediction


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    try:
        pred = predict(brief, spreads)
        if pred is None:
            return v2.decide(brief, spreads)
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
    except Exception:
        return v2.decide(brief, spreads)
