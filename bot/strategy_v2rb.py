"""Strategy v2rb: v2rd with a level-drift correction and the geometry-based solar forecast.

Ŝ' = Ŝ_v2r + shift, shift = clip(K · EWMA_HL(daily mean of spread − Ŝ_v2r over settled days ≤ D−2), ±CAP).
Limits are then priced exactly as v2rd: off D̂ + bias (v2rd.bias / v2rd.remember / v2rd.book, unchanged), or off
D̂ when v2rd itself would trade plain v2r. The shift moves side and size; v2rd's bias moves the limits.

Without enough residual history, apply only the solar adjustment (SOLAR=False: nothing). Fall back to
strategy_v2rd.decide on exception or when v2r cannot produce a forecast.

SF_V2RB_K=0 is the kill switch: it returns strategy_v2rd.decide unchanged, dropping both the drift shift
and the solar adjustment. research/drift_fix/parity.py asserts that equality order by order. The guard is
keyed on K rather than on a zero shift so that a zero shift from a short residual history still gets the
solar adjustment. It sits after drift_shift so the Ŝ store keeps recording while the switch is thrown.
"""

from __future__ import annotations

import os
from typing import Any

import numpy as np
import pandas as pd

from bot import _v1_core as v1
from bot import _v2rb_core as core_b
from bot import _v2_core as core, fuel_live, solar_geometry, thermal_merit, wind_level
from bot import strategy_v2 as v2
from bot import strategy_v2r as v2r
from bot import strategy_v2rd as v2rd

K = float(os.environ.get("SF_V2RB_K", "0.5"))
# Solar off by default: live the geometry term carries no information (research/solar_live_eval, 013ab27 —
# corr(adjustment, residual) -0.002, flip-hour hit rate 36.6 % on 134 h p 0.001, +-2h placebo as negative).
# SF_V2RB_SOLAR=1 puts it back without a code change; bot/solar_geometry.py stays in the tree.
SOLAR = os.environ.get("SF_V2RB_SOLAR", "0") == "1"
HALF_LIFE = 10.0  # days
MIN_DAYS = 5
CAP = 15.0  # EUR/MWh


def warm() -> None:
    v2rd.warm()
    core_b.store()
    cutoff = int(core.training_arrays()["t"].max()) + 1
    for extras in (True, False):
        solar_geometry.fitted(cutoff, extras)


def drift_shift(brief: dict[str, Any], spreads: pd.DataFrame, pred: pd.DataFrame, k: float | None = None) -> float | None:
    """Record this day's Ŝ_v2r, return the additive Ŝ shift for it (None: too little residual history)."""
    core_b.record(pred["delivery_utc"], pred["s_hat"])
    day = pd.Timestamp(min(brief["products"])).tz_convert("UTC").floor("D")
    sp = spreads if len(spreads) else v1.history_spreads()
    return core_b.shift(sp, core_b.store(), day, K if k is None else k, HALF_LIFE, MIN_DAYS, CAP)


def decide(
    brief: dict[str, Any], spreads: pd.DataFrame, *, wind: bool = False, thermal: bool = False
) -> list[dict[str, Any]]:
    try:
        if not v2rd._loaded:
            v2rd.load()
        pred = v2r.predict(brief, spreads, physical_solar=SOLAR)
        if pred is None:
            return v2rd.decide(brief, spreads)
        s = drift_shift(brief, spreads, pred)
        if K == 0.0:
            return v2rd.decide(brief, spreads)
        gate = v2._gate(brief)
        b, n = v2rd.bias(spreads, gate, v2rd._DHAT)
        v2rd.remember(pred, gate)
        if n < v2rd.MIN_HOURS or not np.isfinite(b) or abs(b) > v2rd.MAX_ABS_BIAS:
            b = 0.0  # v2rd would trade plain v2r: D̂ unadjusted
        spread = pred["s_hat"] + (s or 0.0) + (pred["solar_adjustment"] if SOLAR else 0.0)
        if wind:
            try:
                spread = spread + wind_level.spread_adjustment(brief, spreads)
            except (KeyError, TypeError, ValueError, np.linalg.LinAlgError):
                pass  # A calibration failure leaves the underlying book usable.
        if thermal:
            try:
                spread = spread + thermal_merit.spread_adjustment(brief, spreads)
            except (KeyError, TypeError, ValueError, np.linalg.LinAlgError):
                pass  # A calibration failure leaves the underlying book usable.
        pred = pred.assign(s_hat=spread)
        base = v2rd.book(brief, pred, b)
        if "_fuel_status" in brief:
            return fuel_live.apply(brief, spreads, pred, base, v2rd.book)
        return base
    except Exception:
        return v2rd.decide(brief, spreads)
