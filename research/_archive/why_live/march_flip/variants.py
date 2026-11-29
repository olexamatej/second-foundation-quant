"""Shared Ŝ-variant definitions for the March-flip study (live replay + history). Read-only; no API.

A variant = (base Ŝ, shift params). base "v2r" = Ŝ_v2r (live), "v2" = Ŝ_v2r − γ-overlay (no lag-1 term).
The shift is bot/_v2rb_core.shift on the base's own residual store; "am" variants add D−1 00–11 (gate-known) as an
extra residual day at age 1 (needs ≥ 10 hours).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from bot import _v2rb_core as cb

# name -> (base, k, half_life, cap, use_D-1_morning)
VARIANTS = {
    "a_live": ("v2r", 0.5, 10.0, 15.0, False),
    "b_v2_shift": ("v2", 0.5, 10.0, 15.0, False),
    "b0_v2_noshift": ("v2", 0.0, 10.0, 15.0, False),
    "e_noshift": ("v2r", 0.0, 10.0, 15.0, False),
    "d_am": ("v2r", 0.5, 10.0, 15.0, True),
    "d_am_hl5_k1": ("v2r", 1.0, 5.0, 25.0, True),
}
for hl in (3.0, 5.0):
    for k in (0.5, 1.0):
        for cap in (15.0, 25.0):
            VARIANTS[f"c_hl{hl:g}_k{k:g}_cap{cap:g}"] = ("v2r", k, hl, cap, False)


def shift(gs: pd.DataFrame, store: pd.Series, day: pd.Timestamp, k: float, hl: float, cap: float, am: bool) -> float:
    if k == 0:
        return 0.0
    if not am:
        s = cb.shift(gs, store, day, k, hl, 5, cap)
        return 0.0 if s is None else s
    r = cb.daily_residuals(gs, store, day)
    sp = gs.dropna(subset=["spread"])
    t = pd.DatetimeIndex(pd.to_datetime(sp["delivery_utc"], utc=True))
    s = pd.Series(sp["spread"].to_numpy(float), index=t)
    d1 = day - pd.Timedelta(days=1)
    s = s[(s.index >= d1) & (s.index < d1 + pd.Timedelta(hours=12))]
    s = s[~s.index.duplicated(keep="last")]
    x = (s - store.reindex(s.index)).dropna()
    if len(x) >= 10:
        r = pd.concat([r, pd.Series([x.mean()], index=[d1])])
    if len(r) < 5:
        return 0.0
    age = ((day - r.index) / pd.Timedelta(days=1)).to_numpy(float)
    w = 0.5 ** (age / hl)
    return float(np.clip(k * np.sum(w * r.to_numpy()) / np.sum(w), -cap, cap))
