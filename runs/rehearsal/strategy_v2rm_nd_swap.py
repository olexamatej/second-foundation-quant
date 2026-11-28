"""Live strategy: v2rm on the v2rb_no_dhat base (v2r + drift shift, limits off plain D̂) + marketable limits when
|mean D−1 00–11 spread| > 20 (bot/strategy_v2rm.apply).
Hot-swap: cp runs/rehearsal/strategy_v2rm_nd_swap.py bot/strategy.py.
Rollback: cp runs/rehearsal/strategy_v2rb_no_dhat.py bot/strategy.py (v2rb_no_dhat).

The base is runs/rehearsal/strategy_v2rb_no_dhat.py's _decide verbatim; only the apply() call is new. The guard
sends v1's re-entry to v0.
"""

from typing import Any

import pandas as pd

from bot import strategy_v0, strategy_v2r, strategy_v2rb, strategy_v2rd, strategy_v2rm

NAME = "v2rm_nd"
_active = False


def _base(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    try:
        pred = strategy_v2r.predict(brief, spreads)
        if pred is None:
            return strategy_v2r.decide(brief, spreads)
        s = strategy_v2rb.drift_shift(brief, spreads, pred) or 0.0
        return strategy_v2rd.book(brief, pred.assign(s_hat=pred["s_hat"] + s), 0.0)
    except Exception:
        return strategy_v2r.decide(brief, spreads)


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    global _active
    if _active:
        return strategy_v0.decide(brief, spreads)
    _active = True
    try:
        return strategy_v2rm.apply(brief, spreads, _base(brief, spreads))
    finally:
        _active = False


def warm() -> str:
    """Warm the active strategy's caches (called by run.warm_model). Returns its name for the log."""
    strategy_v2rm.warm()
    return "v2rm_nd"
