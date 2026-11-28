"""Live strategy: v2 (bot/strategy_v2.py). Rollback: cp bot/strategy_v0.py bot/strategy.py.

v2's fallback is v1, and v1's last resort calls bot.strategy.decide, which is this function. The guard sends that
re-entry to v0 instead of recursing back into v2.
"""

from typing import Any

import pandas as pd

from bot import strategy_v0, strategy_v2

_active = False


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    global _active
    if _active:
        return strategy_v0.decide(brief, spreads)
    _active = True
    try:
        return strategy_v2.decide(brief, spreads)
    finally:
        _active = False
