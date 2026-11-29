"""Replay-only fuel ablation: current drift/wind code without the fuel overlay."""

from bot import fuel_live, strategy_v2rs


def decide(brief, spreads):
    original = fuel_live.apply
    try:
        fuel_live.apply = lambda _brief, _spreads, _pred, base, _book: base
        return strategy_v2rs.decide(brief, spreads, wind=True)
    finally:
        fuel_live.apply = original
