"""Live strategy: v2rb without D̂ limits = v2r + drift shift of Ŝ (bot/_v2rb_core.py), limits off plain D̂.
Falls back to v2r. Hot-swap: cp runs/rehearsal/strategy_v2rb_no_dhat.py bot/strategy.py.
Rollback to v2rb: cp runs/rehearsal/strategy_v2rb_swap.py bot/strategy.py.

All logic lives in this file and calls modules the live process has already imported, so a hot reload of
bot/strategy.py is enough and v2rb's in-memory Ŝ store is kept. The guard sends v1's re-entry to v0.
"""

from typing import Any

import pandas as pd

from bot import strategy_v0, strategy_v2r, strategy_v2rb, strategy_v2rd

NAME = "v2rb_no_dhat"
_active = False


def _decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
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
        return _decide(brief, spreads)
    finally:
        _active = False


def warm() -> str:
    """Warm the active strategy's caches (called by run.warm_model). Returns its name for the log."""
    strategy_v2rb.warm()
    return "v2rb_no_dhat"
