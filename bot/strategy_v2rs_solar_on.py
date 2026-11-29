"""Replay-only solar ablation: explicitly enable the default-off solar geometry."""

from bot import strategy_v2rb, strategy_v2rs


def decide(brief, spreads):
    original = strategy_v2rb.SOLAR
    try:
        strategy_v2rb.SOLAR = True
        return strategy_v2rs.decide(brief, spreads, wind=True)
    finally:
        strategy_v2rb.SOLAR = original
