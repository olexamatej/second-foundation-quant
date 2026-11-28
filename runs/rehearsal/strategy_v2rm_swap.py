"""Live strategy: v2rm (bot/strategy_v2rm.py: v2rb + marketable limits when |mean D−1 00–11 spread| > 20).
Rollback: cp runs/rehearsal/strategy_v2rb_swap.py bot/strategy.py (v2rb).

v2's fallback is v1, and v1's last resort calls bot.strategy.decide, which is this function. The guard sends that
re-entry to v0 instead of recursing back into v2rm.
"""

from typing import Any

import pandas as pd

from bot import strategy_v0, strategy_v2rm

NAME = "v2rm"
_active = False


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    global _active
    if _active:
        return strategy_v0.decide(brief, spreads)
    _active = True
    try:
        return strategy_v2rm.decide(brief, spreads)
    finally:
        _active = False


def warm() -> str:
    """Warm the active strategy's caches (called by run.warm_model). Returns its name for the log."""
    strategy_v2rm.warm()
    return "v2rm"
