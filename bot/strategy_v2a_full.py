"""Ablation wrapper v2a_full for bot.strategy_v2_adaptive."""
from bot.strategy_v2_adaptive import decide_adaptive

def decide(brief, spreads):
    return decide_adaptive(brief, spreads, drop_wind_level=True, online_no_lags=True, online_dhat=True, soft_sizing=True)
