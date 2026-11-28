"""Crowd flow: predict other teams' net DA position per hour and shift Ŝ by its realised-price impact.

Hypothesis (research/discovery.md, bot/impact.py): realised is a linear imbalance price, −K per MW of net
undelivered position. If the simulator counts team positions, other teams' filled net MW F move realised by −K·F,
so the spread we trade is S − K·F (plus their DA impact, already in the live DA curve).

Measured on live rounds 2025-01-01..18 (research/crowd.md): F has mean +37 MW, sd 80 at 20 MW limits. The only
gate-known predictable part is the hour profile (buy 06–18 UTC, sell 20–23 UTC, the historical hourly spread
bias). Same-hour persistence between rounds and the previous spread add nothing out of sample.

Pure functions only. Inputs are per-hour rows of finished rounds; the caller filters to rounds settled before gate.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

K_REAL = 0.0195  # EUR/MWh realised move per MW of net imbalance (bot/impact.REALISED_K_IMBALANCE)
SHRINK_DAYS = 6.0  # hour mean is shrunk to the all-hour mean with weight n / (n + SHRINK_DAYS)
MIN_LAG_DAYS = 2  # D−1 curves/results are usually not released when D's book is due


def others_flow(team_net_mw: pd.Series, own_net_mw: pd.Series) -> pd.Series:
    """Other teams' filled net MW (buy +) = all-team net from the live curves minus our own fill."""
    return team_net_mw - own_net_mw.reindex(team_net_mw.index).fillna(0.0)


def flow_profile(past: pd.DataFrame, day: pd.Timestamp, limit_mw: float) -> pd.Series:
    """Predicted others' net MW for hours 0..23 of `day`.

    past: columns day (Timestamp, UTC midnight), hour (0..23), others_mw, limit_mw (per-product limit of that round).
    Uses rows with day <= day − MIN_LAG_DAYS. Flow is normalised by the round's limit (teams scale volume with it)
    and rescaled to `limit_mw`. Shrunk hour mean, so few days give a flat profile.
    """
    day = pd.Timestamp(day).normalize()
    p = past[past["day"] <= day - pd.Timedelta(days=MIN_LAG_DAYS)]
    hours = pd.RangeIndex(24, name="hour")
    if p.empty:
        return pd.Series(0.0, index=hours)
    x = p["others_mw"] / p["limit_mw"]
    g = x.groupby(p["hour"]).agg(["mean", "count"]).reindex(hours)
    mu = float(x.mean())
    n_days = g["count"].fillna(0.0)
    w = n_days / (n_days + SHRINK_DAYS)
    per_mw = mu + w * (g["mean"].fillna(mu) - mu)
    return (per_mw * limit_mw).astype(float)


def adjust_spread(s_hat: np.ndarray, flow_hat_mw: np.ndarray, k: float = K_REAL) -> np.ndarray:
    """Ŝ_adj = Ŝ − k·F̂ (others buying push realised down, so they lower our expected spread)."""
    return np.asarray(s_hat, float) - k * np.asarray(flow_hat_mw, float)


TWIN_MW_PER_LIMIT_MW = 17.3 / 20.0  # same-day flow aligned with our side, per MW of product limit (research/crowd.md §5)


def twin_adjust(s_hat: np.ndarray, limit_mw: float, k: float = K_REAL, share: float = TWIN_MW_PER_LIMIT_MW) -> np.ndarray:
    """Ŝ shrunk toward 0 by the realised impact of an aligned player trading share·limit MW on our side."""
    s = np.asarray(s_hat, float)
    return s - np.sign(s) * k * share * limit_mw
