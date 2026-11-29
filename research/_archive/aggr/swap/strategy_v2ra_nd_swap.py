"""Live strategy candidate: v2ra on the no-D̂ base (runs/rehearsal/strategy_v2rb_no_dhat.py: v2r + drift shift of
Ŝ, limits off plain D̂), book split as strategy_v2ra_swap.ladder (AGGR_OFFSET / AGGR_FRACTION / AGGR_HOURS).
Hot-swap: cp research/aggr/swap/strategy_v2ra_nd_swap.py bot/strategy.py
Rollback to v2rs: cp runs/rehearsal/strategy_v2rs_swap.py bot/strategy.py
         or to no-D̂ v2rs: cp runs/rehearsal/strategy_v2rs_no_dhat.py bot/strategy.py

AGGR_OFFSET = 20, AGGR_FRACTION = 0.5, AGGR_HOURS = None reproduces runs/rehearsal/strategy_v2rs_no_dhat.py.
The no-D̂ book is computed once with v2.ladder swapped for this ladder; with AGGR_HOURS set, a ladder-call count
other than one per product discards the book. On any exception the swap is undone and the book is the plain
no-D̂ one (falls back to v2r). The guard sends v1's re-entry to v0. Self-contained: duplicates the ladder of
strategy_v2ra_swap.py so only this file needs to be copied.
"""

from typing import Any

import numpy as np
import pandas as pd

from bot import strategy_v0, strategy_v2, strategy_v2r, strategy_v2rb, strategy_v2rd, strategy_v2rs

NAME = "v2ra_nd"
AGGR_OFFSET = 40.0  # EUR/MWh
AGGR_FRACTION = 1.0  # share of q (and of the n tranches) made aggressive
AGGR_HOURS: set[int] | None = None  # UTC delivery hours; None = all

_active = False
_hours: list[int] = []  # UTC hour of each product of the current brief (only with AGGR_HOURS)
_calls = 0


def _aggr(s_hat: float, d_hat: float, cap_mw: float, n: int, lo: float, hi: float) -> list[tuple[str, float, float]]:
    """strategy_v2rs.ladder with OFF = AGGR_OFFSET, FRAC = AGGR_FRACTION."""
    base = strategy_v2rs._base_ladder
    off, frac = AGGR_OFFSET, min(1.0, AGGR_FRACTION)
    if n < 2 or off == 0 or frac <= 0 or strategy_v2.BETA != 1.0:
        return base(s_hat, d_hat, cap_mw, n, lo, hi)
    if not (np.isfinite(s_hat) and np.isfinite(d_hat)) or s_hat == 0 or cap_mw <= 0:
        return []
    q = min(cap_mw, abs(s_hat) / (2 * strategy_v2.K_REAL))
    na = min(n, max(1, round(n * frac)))
    out = strategy_v2rs._tranches(s_hat, d_hat, q * frac, na, lo, hi, off)
    if na < n and frac < 1:
        out += strategy_v2rs._tranches(s_hat, d_hat, q * (1 - frac), n - na, lo, hi, 0.0)
    return out


def ladder(s_hat: float, d_hat: float, cap_mw: float, n: int, lo: float, hi: float) -> list[tuple[str, float, float]]:
    global _calls
    if AGGR_HOURS is None:
        return _aggr(s_hat, d_hat, cap_mw, n, lo, hi)
    i, _calls = _calls, _calls + 1
    if i < len(_hours) and _hours[i] in AGGR_HOURS:
        return _aggr(s_hat, d_hat, cap_mw, n, lo, hi)
    return strategy_v2rs._base_ladder(s_hat, d_hat, cap_mw, n, lo, hi)


def _utc_hour(p: Any) -> int:
    t = pd.Timestamp(p)
    return int((t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")).hour)


def _no_dhat(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    try:
        pred = strategy_v2r.predict(brief, spreads)
        if pred is None:
            return strategy_v2r.decide(brief, spreads)
        s = strategy_v2rb.drift_shift(brief, spreads, pred) or 0.0
        return strategy_v2rd.book(brief, pred.assign(s_hat=pred["s_hat"] + s), 0.0)
    except Exception:
        return strategy_v2r.decide(brief, spreads)


def _decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    global _hours, _calls
    base = strategy_v2rs._base_ladder
    try:
        _calls = 0
        _hours = [_utc_hour(p) for p in brief["products"]] if AGGR_HOURS is not None else []
        strategy_v2.ladder = ladder
        out = _no_dhat(brief, spreads)
        if AGGR_HOURS is not None and _calls != len(_hours):
            raise RuntimeError(f"ladder calls {_calls} != products {len(_hours)}")
        return out
    except Exception:
        strategy_v2.ladder = base
        return _no_dhat(brief, spreads)
    finally:
        strategy_v2.ladder = base


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    global _active
    if _active:
        return strategy_v0.decide(brief, spreads)
    _active = True
    try:
        return _decide(brief, spreads)
    finally:
        _active = False


def warm() -> str:
    """Warm the active strategy's caches (called by run.warm_model). Returns its name for the log."""
    strategy_v2rb.warm()
    return "v2ra_nd"
