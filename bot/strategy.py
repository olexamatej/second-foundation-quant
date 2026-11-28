"""Live strategy: v2rb (bot/strategy_v2rb.py: v2rd + drift shift of Ŝ; falls back to v2rd).
Rollback: cp runs/rehearsal/strategy_pre_v2rb.py bot/strategy.py (v2rd).

v2's fallback is v1, and v1's last resort calls bot.strategy.decide, which is this function. The guard sends that
re-entry to v0 instead of recursing back into v2rb.
"""

from typing import Any

import pandas as pd

from bot import strategy_v0, strategy_v2rb

NAME = "v2rb"
_active = False


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    global _active
    if _active:
        return strategy_v0.decide(brief, spreads)
    _active = True
    try:
        return strategy_v2rb.decide(brief, spreads)
    finally:
        _active = False


def warm() -> str:
    """Warm the active strategy's caches (called by run.warm_model). Returns its name for the log."""
    strategy_v2rb.warm()
    return "v2rb"
