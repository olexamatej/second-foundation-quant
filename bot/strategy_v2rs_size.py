"""Strategy v2rs_size: v2rs (bot/strategy_v2rs.py) with its own sizing constant SIZE_K. Sizing only.

v2rs sizes each product q = min(cap, |Ŝ|/(2·K_REAL)) with K_REAL = 0.0195, so it sits at the full cap in ~94 % of
60 MW hours. Here q = min(cap, |Ŝ|/(2·SIZE_K)): the v2rs ladder is called with cap' = min(cap, |Ŝ|/(2·SIZE_K)),
so the rung spacing (2·K_REAL per MW of q), the +20 / H13 aggressive half and every v2rb path stay exactly v2rs.
SIZE_K < K_REAL cannot grow q past |Ŝ|/(2·K_REAL); the flag is meant for SIZE_K ≥ K_REAL (smaller books).

SIZE_K = K_REAL (default) reproduces v2rs exactly. Env SF_V2RS_SIZE_K overrides it.
Gate: research/size_k/README.md (FINDINGS `size-k-180`).
"""

from __future__ import annotations

import os
from typing import Any

import numpy as np
import pandas as pd

from bot import strategy_v2 as v2
from bot import strategy_v2rs as rs

SIZE_K = float(os.environ.get("SF_V2RS_SIZE_K", str(v2.K_REAL)))  # EUR/MWh per MW, sizing only
WEAK_S = rs.WEAK_S  # bot/strategy.py reads it for NAME
_rs_ladder = rs.ladder


def ladder(s_hat: float, d_hat: float, cap_mw: float, n: int, lo: float, hi: float) -> list[tuple[str, float, float]]:
    cap = min(cap_mw, abs(s_hat) / (2 * SIZE_K)) if np.isfinite(s_hat) and s_hat != 0 else cap_mw
    return _rs_ladder(s_hat, d_hat, cap, n, lo, hi)


def warm() -> None:
    rs.warm()


def decide(
    brief: dict[str, Any], spreads: pd.DataFrame, *, wind: bool = False, thermal: bool = False
) -> list[dict[str, Any]]:
    """strategy_v2rs.decide with its ladder swapped for the SIZE_K one during the call."""
    rs.ladder = ladder
    try:
        return rs.decide(brief, spreads, wind=wind, thermal=thermal)
    finally:
        rs.ladder = _rs_ladder
