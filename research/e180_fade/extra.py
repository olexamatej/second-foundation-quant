"""Follow-ups on the pre-registered fade grid (labelled as post-hoc diagnostics, not for selection).

  .venv/bin/python -I research/e180_fade/extra.py [K]

1. F_dev / F_stat stacked on the live SHAPE tilt (baseline = logged net + SHAPE): is the fade more than the tilt?
2. F_dev with hours 09-14 removed (midday is another workflow's angle; is the r3 gain only midday?).
3. r3 per-hour-block attribution of F_dev and F_stat.
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import fade as fd  # noqa: E402


def incr_on(x: pd.DataFrame, base_add: np.ndarray, q: np.ndarray) -> pd.Series:
    n0 = x.n.values + base_add
    cap = x.cap.values
    n0 = np.clip(n0, -cap, cap)
    tot = np.clip(n0 + q, -cap, cap)
    q = tot - n0
    d = q * x.y.values - fd.K * q * (n0 + q)
    return pd.Series(d).groupby(x.day.values).sum()


def main() -> None:
    x = fd.load().sort_values(["day", "h"]).reset_index(drop=True)
    x = x[x.y.notna() & x.res.notna()].reset_index(drop=True)
    F = fd.signals(x)
    sh = fd.overlay(x, F, "SHAPE")
    print(f"K {fd.K}")
    print("## 1. stacked on live SHAPE tilt (baseline = logged net + 2*shape14)")
    for nm in ("F_stat", "F_dev"):
        print(fd.fmt(fd.report(f"{nm}|+SHAPE", incr_on(x, sh, fd.overlay(x, F, nm)))))
    print("## 2. hours 09-14 removed")
    for nm in ("F_stat", "F_dev"):
        q = fd.overlay(x, F, nm)
        q[(x.h.values >= 9) & (x.h.values <= 14)] = 0
        print(fd.fmt(fd.report(f"{nm} no09-14", fd.incr(x, q))))
    print("## 3. r3 attribution by block, EUR/day (t over days)")
    r3 = x.era.values == "r3"
    blocks = {"06-08": (6, 8), "09-14": (9, 14), "15-18": (15, 18), "19-23": (19, 23)}
    for nm in ("F_stat", "F_dev", "SHAPE"):
        q = fd.overlay(x, F, nm)
        line = f"  {nm:7s}"
        for b, (a, z) in blocks.items():
            m = r3 & (x.h.values >= a) & (x.h.values <= z)
            qq = np.where(m, q, 0.0)
            s = fd.incr(x, qq)
            s = s[s.index >= "2026-11-23"]
            line += f" {b} {s.mean():+6.0f} (t{fd.tstat(s):+.2f})"
        print(line)


if __name__ == "__main__":
    main()
