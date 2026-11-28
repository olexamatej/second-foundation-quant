"""Live strategy: v2rs on the no-D̂ base = v2r + drift shift of Ŝ (bot/_v2rb_core.py), limits off plain D̂,
book split as bot/strategy_v2rs.ladder (half of q 20 EUR more aggressive, rest on the v2 ladder; n < 2 = v2 ladder).
Hot-swap: cp runs/rehearsal/strategy_v2rs_no_dhat.py bot/strategy.py.
Rollback to no-D̂ v2rb: cp runs/rehearsal/strategy_v2rb_no_dhat.py bot/strategy.py.

The no-D̂ book is computed once with v2.ladder swapped for strategy_v2rs.ladder during the call (v2rd.book and
v2r.decide look v2.ladder up at call time). On any exception the swap is undone and the book is the plain no-D̂ one.
The guard sends v1's re-entry to v0.
"""

from typing import Any

import pandas as pd

from bot import strategy_v0, strategy_v2, strategy_v2r, strategy_v2rb, strategy_v2rd, strategy_v2rs

NAME = "v2rs_no_dhat"
_active = False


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
    base = strategy_v2rs._base_ladder
    try:
        strategy_v2.ladder = strategy_v2rs.ladder
        return _no_dhat(brief, spreads)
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
    return "v2rs_no_dhat"
