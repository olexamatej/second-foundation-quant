"""Candidate 60 MW ladders (limit-only: same side, same total q = min(cap, |Ŝ|/2K), same Ŝ). Pure functions.

book(name, s, d, cap, n, lo, hi) -> [(side, limit, mw)]
  A        live v2rs: half of q on 5 rungs at +20 EUR, half on 5 rungs on the v2 ladder (rung spacing 2K·q/m ≈ 0.23 EUR)
  T<x>     A, but OFF = 0 (v2rb ladder, full q passive) when |Ŝ| < x                       (a: drop +20 on low |Ŝ|)
  H<x>     A, but OFF = 10 when |Ŝ| < x                                                     (a: shrink +20 on low |Ŝ|)
  W<s>     A, passive rung j (j = 0..m−1) moved a further s·j EUR passive                    (b: wider passive spacing)
  P<s>     A, the whole passive half moved s EUR passive                                     (b: passive half deeper)
"""
from __future__ import annotations

import numpy as np

K0 = 0.0195
MIN_TR = 0.1


def _tr(s, d, q, n, lo, hi, off=0.0, step=0.0):
    if not (np.isfinite(s) and np.isfinite(d) and np.isfinite(q)) or s == 0 or q <= 0 or n < 1:
        return []
    sgn = 1.0 if s > 0 else -1.0
    m = max(1, min(n, int(q // MIN_TR)))
    vol = np.floor(q / m * 1000) / 1000
    if vol <= 0:
        return []
    side = "buy" if sgn > 0 else "sell"
    return [(side, round(float(min(hi, max(lo, d + sgn * (abs(s) - 2 * K0 * (i - 0.5) * q / m + off - step * (i - 1))))), 2),
             float(vol)) for i in range(1, m + 1)]


def book(name: str, s, d, cap, n, lo=-500.0, hi=4000.0):
    q = min(cap, abs(s) / (2 * K0)) if np.isfinite(s) else 0.0
    off, step, poff = 20.0, 0.0, 0.0
    a = abs(s)
    if name.startswith("T") and a < float(name[1:]):
        off = 0.0
    elif name.startswith("H") and a < float(name[1:]):
        off = 10.0
    elif name.startswith("W"):
        step = float(name[1:])
    elif name.startswith("P"):
        poff = float(name[1:])
    if n < 2 or off == 0.0:
        return _tr(s, d, q, n, lo, hi)
    na = min(n, max(1, round(n * 0.5)))
    return _tr(s, d, q * 0.5, na, lo, hi, off=off) + _tr(s, d, q * 0.5, n - na, lo, hi, off=-poff, step=step)


CANDS = ["A", "T6", "T13", "H13", "W2", "W5", "P5", "P10"]
