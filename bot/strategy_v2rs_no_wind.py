"""Replay-only wind ablation: current drift/fuel code without the wind-level correction."""

from bot import strategy_v2rs


def decide(brief, spreads):
    return strategy_v2rs.decide(brief, spreads, wind=False)
