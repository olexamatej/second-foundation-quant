"""Gate-legal consensus priors per delivery hour (pre-registered in README.md). Pure: spread series in, dict out.

spread: pd.Series indexed by tz-aware UTC delivery hour, value = realised − DA.
Returns {name: {delivery_utc: +1/-1/0}} for the delivery days requested.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

HB = {h: 1.0 for h in range(6, 17)} | {h: -1.0 for h in range(20, 24)}


def priors(spread: pd.Series, days) -> dict[str, dict]:
    s = spread.dropna().sort_index()
    out = {"hb": {}, "dr": {}, "l1": {}}
    for day in days:
        D = pd.Timestamp(day, tz="UTC") if pd.Timestamp(day).tzinfo is None else pd.Timestamp(day)
        gate = D - pd.Timedelta(hours=12)
        dr = s[(s.index < gate) & (s.index >= gate - pd.Timedelta(days=90))]
        l1 = s[(s.index >= D - pd.Timedelta(days=1)) & (s.index < gate)]
        p_dr = float(np.sign(dr.mean())) if len(dr) else 0.0
        p_l1 = float(np.sign(l1.sum())) if len(l1) else 0.0
        for h in range(24):
            t = D + pd.Timedelta(hours=h)
            out["hb"][t] = HB.get(h, 0.0)
            out["dr"][t] = p_dr
            out["l1"][t] = p_l1
    return out


def mult(prior: float, s_hat: float, m: float) -> float:
    return m if prior != 0 and np.sign(s_hat) != 0 and np.sign(s_hat) != prior else 1.0
