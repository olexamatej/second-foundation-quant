"""Strategy v2rs_crowd: v2rs (bot/strategy_v2rs.py) with Ŝ and D̂ moved for the expected lag-1 crowd. CANDIDATE, not live.

A cluster of 5–10 teams trades a full day on the sign of the last known day (research/rivals_live, research/crowd180).
Expected crowd flow F̂ = N · cap · sign(mean of the last 24 known spreads) MW per hour (buy +). It moves DA by
KDA·F̂ (mechanical, from the day-ahead curves: 0.0074–0.0083 EUR/MWh per MW) and possibly realised by −k_real·F̂.
So Ŝ' = Ŝ − KK·F̂ and D̂' = D̂ + KDA·F̂; the side may flip (contra-trade the crowd). Book = v2rs ladder on (Ŝ', D̂').

Env: SF_CROWD_N (teams in the cluster, default 0 = exactly v2rs), SF_CROWD_KK (EUR/MWh per MW, default 0.0075 = DA
only; 0.0175 if the live 60 MW round shows a realised shift), SF_CROWD_KDA (default 0.0075).
Gate engine, 550 days, research/crowd180/bt.py: world-dependent, see research/crowd180/REPORT.md before enabling.
"""

from __future__ import annotations

import os
from typing import Any

import numpy as np
import pandas as pd

from bot import strategy_v2 as v2
from bot import strategy_v2rb as v2rb
from bot import strategy_v2rs as v2rs

NAME = "v2rs_crowd"
N = float(os.environ.get("SF_CROWD_N", "0"))
KK = float(os.environ.get("SF_CROWD_KK", "0.0075"))
KDA = float(os.environ.get("SF_CROWD_KDA", "0.0075"))
_base_ladder = v2.ladder


def crowd_sign(spreads: pd.DataFrame) -> float:
    """Sign of the mean of the last 24 known hourly spreads (what the lag-1 crowd trades on)."""
    k = spreads.dropna(subset=["spread"]).sort_values("delivery_utc").tail(24)
    return float(np.sign(k["spread"].mean())) if len(k) >= 12 else 0.0


def crowd_ladder(f_hat: float):
    def ladder(s_hat, d_hat, cap_mw, n, lo, hi):
        if not (np.isfinite(s_hat) and np.isfinite(d_hat)):
            return []
        return v2rs.ladder(s_hat - KK * f_hat, d_hat + KDA * f_hat, cap_mw, n, lo, hi)
    return ladder


def warm() -> None:
    v2rs.warm()


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    if N <= 0:
        return v2rs.decide(brief, spreads)
    try:
        cap = float(brief["order_constraints"]["max_buy_mw_per_product"])
        f_hat = N * cap * crowd_sign(spreads)
        if f_hat == 0.0:
            return v2rs.decide(brief, spreads)
        v2.ladder = crowd_ladder(f_hat)
        return v2rb.decide(brief, spreads)
    except Exception:
        v2.ladder = _base_ladder
        return v2rs.decide(brief, spreads)
    finally:
        v2.ladder = _base_ladder
