"""Candidate strategy v2rs_thermal: live v2rs + wind_level + nuclear merit-order overlay.

NOT wired into bot/strategy.py. Wraps `strategy_v2rs.decide(..., wind=True)` and injects
`thermal_merit.spread_adjustment` at the exact same post-drift slot as `wind_level`, so:
  * `v2rb`'s drift store (`_v2rb_core`) stays clean (raw `Ŝ_v2r`), keeping rollback exact;
  * hours with `returning_nuc_mw == 0` are 100% untouched;
  * `SF_THERMAL_SCALE=0` reproduces `strategy_v2rs.decide(..., wind=True)` order-for-order.

Env:
  SF_THERMAL_SCALE  multiplier on the fitted nuclear merit-order slope (default 1.0; 0 = off).
"""

from __future__ import annotations

import os
from typing import Any

import numpy as np
import pandas as pd

from bot import strategy_v2rs as v2rs
from bot import thermal_merit, wind_level

NAME = "v2rs-wind-thermal-nuc"
SCALE = float(os.environ.get("SF_THERMAL_SCALE", "1.0"))


def warm() -> None:
    v2rs.warm()
    wind_level.warm()
    if SCALE != 0.0:
        thermal_merit.warm()


def decide(brief: dict[str, Any], spreads: pd.DataFrame, *, scale: float | None = None) -> list[dict[str, Any]]:
    sc = SCALE if scale is None else scale
    if sc == 0.0:
        return v2rs.decide(brief, spreads, wind=True)
    orig_wind = wind_level.spread_adjustment

    def combined_adjustment(b: dict[str, Any], sp: pd.DataFrame):
        w = orig_wind(b, sp)
        try:
            t = thermal_merit.spread_adjustment(b, sp, scale=sc)
            return w + t
        except Exception:
            return w

    wind_level.spread_adjustment = combined_adjustment
    try:
        return v2rs.decide(brief, spreads, wind=True)
    finally:
        wind_level.spread_adjustment = orig_wind
