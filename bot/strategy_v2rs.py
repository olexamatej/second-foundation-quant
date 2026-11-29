"""Strategy v2rs: v2rb (bot/strategy_v2rb.py) with a split book: half of q aggressive, half on the v2 ladder.

Same side and total q = min(cap, |Ŝ|/2K) as v2.ladder. With n ≥ 2 orders, round(n·FRAC) tranches carry FRAC·q at
limits OFF EUR/MWh more aggressive (v2 ladder on FRAC·q, shifted by sgn·OFF), and the remaining tranches carry the
rest on the v2 ladder. With n < 2 it is exactly v2.ladder.

Why: live DA − D̂ does not predict the spread (live β ≈ 0, research/why_live/fills), so passive limits only skip
hours that would have paid. Live replay at 60/180 MW, 10 orders (research/sizing/live_replay.py, 39 days):
+2.0k/+6.1k EUR/day vs the v2rb ladder (t 2.8/3.3). The 550-day engine is about neutral: −53/−531 EUR/day
(t −0.3/−0.9), and better over the last 90 days (research/sizing/evaluate.py, variant agg20_0.5).

The book comes from one strategy_v2rb.decide call, with v2.ladder swapped for the split ladder during it, so
every v2rb path (v2rb, v2rd, v2r) gets the same book and v2rb's stores update once. On any exception the swap is
undone and the result is plain strategy_v2rb.decide. OFF = 0 or FRAC = 0 reproduces v2rb (env SF_V2RS_OFF / SF_V2RS_FRAC).
"""

from __future__ import annotations

import os
from typing import Any

import numpy as np
import pandas as pd

from bot import strategy_v2 as v2
from bot import strategy_v2rb as v2rb

OFF = float(os.environ.get("SF_V2RS_OFF", "20"))  # EUR/MWh
FRAC = float(os.environ.get("SF_V2RS_FRAC", "0.5"))
# H13 (research/sf60_fills, research/sf_re_re6): when |Ŝ| < WEAK_S the aggressive half sits WEAK_OFF EUR over the
# ladder instead of OFF. Live re-clear 60 MW 120 d +426 EUR/day (t 2.41); history 550 d t 1.41. WEAK_S = 0 disables it.
WEAK_S = float(os.environ.get("SF_V2RS_WEAK_S", "13"))  # EUR/MWh
WEAK_OFF = float(os.environ.get("SF_V2RS_WEAK_OFF", "10"))  # EUR/MWh
SATURDAY_WEAK_BUY_NO_EXTRA = os.environ.get("SF_V2RS_SATURDAY_WEAK_BUY_NO_EXTRA", "0") == "1"
_base_ladder = v2.ladder


def _tranches(s: float, d: float, q: float, n: int, lo: float, hi: float, off: float) -> list[tuple[str, float, float]]:
    """v2.ladder's tranches for an explicit total q, every limit moved sgn·off (off > 0 = more aggressive)."""
    if q <= 0 or n < 1:
        return []
    sgn = 1.0 if s > 0 else -1.0
    m = max(1, min(n, int(q // v2.MIN_TRANCHE_MW)))
    vol = np.floor(q / m * 1000) / 1000
    if vol <= 0:
        return []
    side = "buy" if sgn > 0 else "sell"
    out = []
    for i in range(1, m + 1):
        p = d + sgn * (abs(s) - 2 * v2.K_REAL * (i - 0.5) * q / m + off)
        out.append((side, round(float(min(hi, max(lo, p))), 2), float(vol)))
    return out


def aggressive_offset(s_hat: float) -> float:
    """Extra price offset for the aggressive tranche of the current product."""
    if SATURDAY_WEAK_BUY_NO_EXTRA and 0 < s_hat < WEAK_S:
        product = v2.ladder_delivery.get()
        if product is not None:
            delivery = pd.Timestamp(product)
            if delivery.tzinfo is not None and delivery.tz_convert("UTC").day_of_week == 5:
                return 0.0
    return WEAK_OFF if abs(s_hat) < WEAK_S else OFF


def ladder(s_hat: float, d_hat: float, cap_mw: float, n: int, lo: float, hi: float) -> list[tuple[str, float, float]]:
    if n < 2 or OFF == 0 or FRAC <= 0 or v2.BETA != 1.0:
        return _base_ladder(s_hat, d_hat, cap_mw, n, lo, hi)
    if not (np.isfinite(s_hat) and np.isfinite(d_hat)) or s_hat == 0 or cap_mw <= 0:
        return []
    q = min(cap_mw, abs(s_hat) / (2 * v2.K_REAL))
    na = min(n, max(1, round(n * FRAC)))
    off = aggressive_offset(s_hat)
    out = _tranches(s_hat, d_hat, q * FRAC, na, lo, hi, off)
    if na < n and FRAC < 1:
        out += _tranches(s_hat, d_hat, q * (1 - FRAC), n - na, lo, hi, 0.0)
    return out


def warm() -> None:
    v2rb.warm()


def decide(
    brief: dict[str, Any], spreads: pd.DataFrame, *, wind: bool = False, thermal: bool = False
) -> list[dict[str, Any]]:
    kw: dict[str, bool] = {}
    if wind:
        kw["wind"] = True
    if thermal:
        kw["thermal"] = True
    try:
        v2.ladder = ladder
        return v2rb.decide(brief, spreads, **kw)
    except Exception:
        v2.ladder = _base_ladder
        return v2rb.decide(brief, spreads, **kw)
    finally:
        v2.ladder = _base_ladder
