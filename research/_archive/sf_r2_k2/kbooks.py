"""H13 ladder with the ladder K0 split into a size K (q = min(cap, |Ŝ|/2·ks)) and a spacing K (rung step 2·kp·q/m).

Name "H13_<ks>_<kp>". ks = kp = 0.0195 reproduces research/sf60_fills/books.py 'H13' (= live v2rs+H13) exactly.
Pure functions; the engine's own impact model (evaluate.py --kreal, clear_book) is untouched.
"""
from __future__ import annotations

import numpy as np

MIN_TR = 0.1
BASE = 0.0195


def _tr(s, d, q, n, lo, hi, kp, off=0.0):
    if not (np.isfinite(s) and np.isfinite(d) and np.isfinite(q)) or s == 0 or q <= 0 or n < 1:
        return []
    sgn = 1.0 if s > 0 else -1.0
    m = max(1, min(n, int(q // MIN_TR)))
    vol = np.floor(q / m * 1000) / 1000
    if vol <= 0:
        return []
    side = "buy" if sgn > 0 else "sell"
    return [(side, round(float(min(hi, max(lo, d + sgn * (abs(s) - 2 * kp * (i - 0.5) * q / m + off)))), 2), float(vol))
            for i in range(1, m + 1)]


def parse(name):
    _, ks, kp = name.split("_")
    return float(ks), float(kp)


def book(name, s, d, cap, n, lo=-500.0, hi=4000.0):
    ks, kp = parse(name)
    q = min(cap, abs(s) / (2 * ks)) if np.isfinite(s) else 0.0
    off = 10.0 if abs(s) < 13 else 20.0
    if n < 2:
        return _tr(s, d, q, n, lo, hi, kp)
    na = min(n, max(1, round(n * 0.5)))
    return _tr(s, d, q * 0.5, na, lo, hi, kp, off=off) + _tr(s, d, q * 0.5, n - na, lo, hi, kp)


def nm(ks, kp):
    return f"H13_{ks:g}_{kp:g}"


COUPLED = [0.002, 0.004, 0.0077, 0.012, 0.03, 0.05, 0.08]
CANDS = [nm(BASE, BASE)] + [nm(k, k) for k in COUPLED] + \
    [nm(BASE, k) for k in (0.002, 0.0077, 0.03)] + [nm(k, BASE) for k in (0.002, 0.0077, 0.03)]
