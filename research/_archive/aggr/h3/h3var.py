"""H3: lag-1 overlay vs Ŝ_v2 sign disagreement -> shrink / zero / drop overlay. Shared variant logic (pure)."""
from __future__ import annotations

import numpy as np

from bot import strategy_v2 as v2
from bot import strategy_v2rs as v2rs

K = v2.K_REAL
VARS = ["base", "h_half", "h_zero", "h_drop", "d_half", "d_zero", "d_drop"]


def plan(s2, ov, sh):
    """s2: hourly Ŝ_v2 array, ov: hourly overlay array, sh: shift. -> {variant: (s array, size factor array)}."""
    s2, ov = np.asarray(s2, float), np.asarray(ov, float)
    s = s2 + ov + sh
    hd = np.sign(s2) != np.sign(ov)
    dd = np.full(len(s2), np.sign(s2.mean()) != np.sign(ov.mean()))
    one = np.ones(len(s2))
    out = {"base": (s, one)}
    for tag, m in (("h", hd), ("d", dd)):
        out[f"{tag}_half"] = (s, np.where(m, 0.5, 1.0))
        out[f"{tag}_zero"] = (s, np.where(m, 0.0, 1.0))
        out[f"{tag}_drop"] = (np.where(m, s2 + sh, s), one)
    return out, hd, dd[0] if len(dd) else False


def book(kind, s, dh, L, n, f, lo=-500.0, hi=4000.0):
    if f <= 0 or not np.isfinite(s) or s == 0:
        return []
    cap = f * min(L, abs(s) / (2 * K)) if f < 1 else L
    fn = v2.ladder if kind == "rb" else v2rs.ladder
    lad = fn(s, dh, cap, n, lo, hi)
    sg = 1.0 if s > 0 else -1.0
    return sorted(lad, key=lambda o: -sg * o[1])  # most aggressive first
