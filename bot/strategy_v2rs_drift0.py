"""Replay-only drift ablation: fuel-enabled current code with K=0 (drift, wind and solar bypassed)."""

from bot import strategy_v2rb, strategy_v2rs


def decide(brief, spreads):
    original = strategy_v2rb.K
    try:
        strategy_v2rb.K = 0.0
        return strategy_v2rs.decide(brief, spreads, wind=True)
    finally:
        strategy_v2rb.K = original
