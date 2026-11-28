"""Live strategy: v2r (bot/strategy_v2r.py, v2 + lag-1 overlay; falls back to v2). Rollback: git checkout bot/strategy.py.

v2's fallback is v1, and v1's last resort calls bot.strategy.decide, which is this function. The guard sends that
re-entry to v0 instead of recursing back into v2r.
"""

from typing import Any

import pandas as pd

from bot import strategy_v0, strategy_v2r

_active = False


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    global _active
    if _active:
        return strategy_v0.decide(brief, spreads)
    _active = True
    try:
        return strategy_v2r.decide(brief, spreads)
    finally:
        _active = False
