"""Ablation wrapper v2a_pure_fast for bot.strategy_v2_adaptive."""
from bot.strategy_v2_adaptive import decide_adaptive

def decide(brief, spreads):
    return decide_adaptive(brief, spreads, drop_wind_level=True, online_pure_outlook=True, online_fast_hl=True)
