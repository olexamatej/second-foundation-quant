"""Strategy v2rm: v2rb (bot/strategy_v2rb.py) with marketable limits on strong lag-1 regime days.

am = mean spread of D−1 00–11 UTC (bot/_v2r_core.lag1_features: only D−1 hours < 12, the products ended by
D's gate at D−1 12:00, need ≥ MIN_AM_HOURS of them). When |am| > AM_T, every order in v2rb's book keeps its side
and MW but its limit goes to the price cap (buy) or floor (sell), so it fills at the DA price. Otherwise, and on
any exception, the book is exactly strategy_v2rb.decide's (one call, so v2rb's Ŝ_v2r store is updated once).
`apply` does the same to any other v2r-based base book (runs/rehearsal/strategy_v2rm_nd_swap.py: v2rb_no_dhat).

Why: on regime days v2rb's side is right more often, but its D̂-priced limits leave those hours unfilled
(research/lag1m, research/why_live/gap_now). AM_T = 0 disables it (env SF_V2RM_T).
"""

from __future__ import annotations

import os
from typing import Any

import numpy as np
import pandas as pd

from bot import _v1_core as v1
from bot import _v2r_core as core_r
from bot import strategy_v2r as v2r
from bot import strategy_v2rb as v2rb

AM_T = float(os.environ.get("SF_V2RM_T", "20"))  # EUR/MWh


def warm() -> None:
    v2rb.warm()


def regime_am(brief: dict[str, Any], spreads: pd.DataFrame) -> float:
    """Mean spread of D−1 00–11 UTC known at D's gate (NaN when fewer than MIN_AM_HOURS are known)."""
    day = pd.Timestamp(min(brief["products"])).tz_convert("UTC").floor("D")
    sp = spreads if len(spreads) else v1.history_spreads()
    return float(core_r.lag1_features(sp, pd.Series([day]))["recent_y12"].iloc[0])


def marketable(orders: list[dict[str, Any]], lim: dict[str, Any]) -> list[dict[str, Any]]:
    lo, hi = float(lim["price_floor_eur_mwh"]), float(lim["price_cap_eur_mwh"])
    return [o | {"price_eur_mwh": hi if o["side"] == "buy" else lo} for o in orders]


def apply(brief: dict[str, Any], spreads: pd.DataFrame, orders: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """`orders` (any v2r-based book: v2rb, v2rb_no_dhat) made marketable on regime days, else unchanged."""
    try:
        am = regime_am(brief, spreads)
        # v2r.predict is None exactly when v2rb's chain fell back below v2r (v2 / v1 / v0): leave that book alone
        if AM_T > 0 and np.isfinite(am) and abs(am) > AM_T and v2r.predict(brief, spreads) is not None:
            return marketable(orders, brief["order_constraints"])
    except Exception:
        pass
    return orders


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    return apply(brief, spreads, v2rb.decide(brief, spreads))
