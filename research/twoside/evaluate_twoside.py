"""Two-sided book: live v2rs (agg20_0.5) plus the negative branch of v2's demand curve on the opposite side.

v2 wants V(p) = (|Ŝ| − β·sgn·(p − D̂)) / (2K) MW at DA clearing price p and truncates V < 0 to zero, so the
opposite side's 10 orders and 60 MW stay unused. Variant two<X>_<B> adds an opposite ladder of `cap` MW in m
tranches at D̂ + sgn·(|Ŝ| + X + B·2K·(j − ½)·cap/m): it fills only when DA clears beyond every v2rs limit
(X ≥ 20 keeps it clear of the +20 aggressive tranches, so our own buy and sell never cross).
B is the price spacing multiplier (1 = the K-implied curve, larger = spread over a wider DA range).

  nice -n 19 .venv/bin/python research/twoside/evaluate_twoside.py --limits 60 180 \
      --variants agg20_0.5 two20_1 two40_1 two20_20 --out runs/research/twoside/ev
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sizing"))
import evaluate as ev  # noqa: E402

_orig = ev._sizer


def _sizer(name: str):
    if not name.startswith("two"):
        return _orig(name)
    x, b = (float(v) for v in name[3:].split("_"))
    live = _orig("agg20_0.5")

    def fn(s, d, cap, n, lo, hi):
        book = live(s, d, cap, n, lo, hi)
        if not book:
            return book
        sgn = 1.0 if s > 0 else -1.0
        side = "sell" if sgn > 0 else "buy"
        m = max(1, min(n, int(cap // ev.MIN_TR)))
        vol = np.floor(cap / m * 1000) / 1000
        for j in range(1, m + 1):
            p = d + sgn * (abs(s) + x + b * 2 * ev.K0 * (j - 0.5) * cap / m)
            book.append((side, round(float(min(hi, max(lo, p))), 2), float(vol)))
        return book
    return fn


ev._sizer = _sizer

if __name__ == "__main__":
    ev.main()
