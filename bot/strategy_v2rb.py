"""Strategy v2rb: v2rd (bot/strategy_v2rd.py) + level-drift correction of Ŝ (bot/_v2rb_core.py).

Ŝ' = Ŝ_v2r + shift, shift = clip(K · EWMA_HL(daily mean of spread − Ŝ_v2r over settled days ≤ D−2), ±CAP).
Limits are then priced exactly as v2rd: off D̂ + bias (v2rd.bias / v2rd.remember / v2rd.book, unchanged), or off
D̂ when v2rd itself would trade plain v2r. The shift moves side and size; v2rd's bias moves the limits.

Falls back to exact strategy_v2rd.decide on any exception, when v2r has no prediction, or when fewer than
MIN_DAYS residual days are known. K = 0 reproduces v2rd exactly (research/drift_fix/parity.py).
"""

from __future__ import annotations

import os
from typing import Any

import numpy as np
import pandas as pd

from bot import _v1_core as v1
from bot import _v2rb_core as core_b
from bot import _v2_core as core, solar_geometry, solar_seasonality
from bot import strategy_v2 as v2
from bot import strategy_v2r as v2r
from bot import strategy_v2rd as v2rd

K = float(os.environ.get("SF_V2RB_K", "0.5"))
SEASONAL_SOLAR = os.environ.get("SF_V2RB_SOLAR_SEASONALITY") == "1"
PHYSICAL_SOLAR = os.environ.get("SF_V2RB_SOLAR_GEOMETRY") == "1"
HALF_LIFE = 10.0  # days
MIN_DAYS = 5
CAP = 15.0  # EUR/MWh


def warm() -> None:
    v2rd.warm()
    core_b.store()
    if PHYSICAL_SOLAR or SEASONAL_SOLAR:
        cutoff = int(core.training_arrays()["t"].max()) + 1
        for extras in (True, False):
            if PHYSICAL_SOLAR:
                solar_geometry.fitted(cutoff, extras)
            else:
                solar_seasonality.fitted(cutoff, extras, v2.LAM)


def drift_shift(brief: dict[str, Any], spreads: pd.DataFrame, pred: pd.DataFrame, k: float | None = None) -> float | None:
    """Record this day's Ŝ_v2r, return the additive Ŝ shift for it (None: too little residual history)."""
    core_b.record(pred["delivery_utc"], pred["s_hat"])
    day = pd.Timestamp(min(brief["products"])).tz_convert("UTC").floor("D")
    sp = spreads if len(spreads) else v1.history_spreads()
    return core_b.shift(sp, core_b.store(), day, K if k is None else k, HALF_LIFE, MIN_DAYS, CAP)


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    try:
        if not v2rd._loaded:
            v2rd.load()
        pred = v2r.predict(brief, spreads, seasonal_solar=SEASONAL_SOLAR, physical_solar=PHYSICAL_SOLAR)
        if pred is None:
            return v2rd.decide(brief, spreads)
        s = drift_shift(brief, spreads, pred)
        if (s is None or s == 0.0) and "solar_adjustment" not in pred:
            return v2rd.decide(brief, spreads)
        gate = v2._gate(brief)
        b, n = v2rd.bias(spreads, gate, v2rd._DHAT)
        v2rd.remember(pred, gate)
        if n < v2rd.MIN_HOURS or not np.isfinite(b) or abs(b) > v2rd.MAX_ABS_BIAS:
            b = 0.0  # v2rd would trade plain v2r: D̂ unadjusted
        return v2rd.book(brief, pred.assign(s_hat=pred["s_hat"] + (s or 0.0) + pred.get("solar_adjustment", 0.0)), b)
    except Exception:
        return v2rd.decide(brief, spreads)
