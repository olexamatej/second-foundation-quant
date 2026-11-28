"""Hour-specific Ŝ correction on top of v2rb's uniform daily shift (pure functions).

M: residual matrix spread − Ŝ_v2r, index = UTC day (midnight), columns = UTC hour 0..23 (NaN = unknown).
For delivery day D, settled days are D−120d ≤ d < D−1 with ≥ MIN_HOURS known hours. Per settled day the profile
deviation is dev_{d,h} = r_{d,h} − mean_h r_{d,·} (hour mode) or the block mean of that (block mode: 0–5, 6–11,
12–17, 18–23). extra_h = clip(k · EWMA_hl(dev_{·,h}), ±cap), added to Ŝ_v2r + v2rb shift.
d1=True also uses D−1 hours < 12 (settled by the D−1 12:00 gate): dev = r_{D−1,h} − EWMA_hl(daily mean).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MIN_HOURS = 20
BLOCK = np.repeat(np.arange(4), 6)


def extras(M: pd.DataFrame, D: pd.Timestamp, mode: str, hl: float, k: float, d1: bool, cap: float = 15.0,
           min_days: int = 5) -> np.ndarray:
    lo, last = D - pd.Timedelta(days=120), D - pd.Timedelta(days=1)
    S = M[(M.index >= lo) & (M.index < last)]
    S = S[S.notna().sum(axis=1) >= MIN_HOURS]
    if len(S) < min_days or k == 0:
        return np.zeros(24)
    r = S.to_numpy(float)
    mean = np.nanmean(r, axis=1)
    dev = r - mean[:, None]
    age = ((D - S.index) / pd.Timedelta(days=1)).to_numpy(float)
    w = 0.5 ** (age / hl)
    rows, ws = [dev], [w]
    if d1 and last in M.index:
        level = np.sum(w * mean) / np.sum(w)
        x = M.loc[last].to_numpy(float).copy()
        x[12:] = np.nan
        rows.append((x - level)[None, :])
        ws.append(np.array([0.5 ** (1.0 / hl)]))
    dev, w = np.vstack(rows), np.concatenate(ws)
    if mode == "block":
        b = np.full_like(dev, np.nan)
        for j in range(4):
            sl = dev[:, BLOCK == j]
            ok = np.isfinite(sl).any(axis=1)
            b[ok, j * 6:(j + 1) * 6] = np.nanmean(sl[ok], axis=1)[:, None]
        dev = np.where(np.isfinite(dev) | np.isfinite(b), b, np.nan)
    W = np.where(np.isfinite(dev), w[:, None], 0.0)
    e = np.nansum(np.nan_to_num(dev) * W, axis=0) / np.maximum(W.sum(axis=0), 1e-12)
    return np.clip(k * e, -cap, cap)


VARIANTS = {f"{m}_hl{hl:g}_k{k:g}{'_d1' if d1 else ''}": (m, hl, k, d1)
            for m in ("hour", "block") for hl in (10.0, 30.0) for k in (0.5, 1.0) for d1 in (False, True)}
