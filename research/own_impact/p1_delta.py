"""P(1.) sensitivity of the 180 MW phase to a constant daily PnL change of our book (research/crowd_sim/mc.py paths).

Our 'base' (v2rs) daily PnL in every simulated world is shifted by Δ EUR/day; same month-matched 720-day paths,
same world weights, H and L regimes, G0 = 0.

  uv run python -I research/own_impact/p1_delta.py --deltas -5000 -2000 -1000 0 500 1000
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/crowd_sim"))
import mc  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--deltas", nargs="+", type=float, default=[-5000, -2000, -1000, 0, 500, 1000])
    a = ap.parse_args()
    R = mc.load()
    days = next(iter(R.values())).index
    idx = mc.paths(days, np.random.default_rng(11))
    rows = []
    for (o, n, m, k), d in R.items():
        if o != "base" or k not in mc.PK or m == "none":
            continue
        w = mc.PN.get(n, 0) * mc.PK[k] * mc.PM.get(m, 0) if n else mc.PN[0] * mc.PK[k] * (m == "full")
        us, mx = d["us"].reindex(days).fillna(0).values, d["mix"].reindex(days).fillna(0).values
        su, sm = us[idx].sum(1), mx[idx].sum(1)
        for dl in a.deltas:
            rows.append(dict(N=n, mode=m, k=k, w=w, delta=dl, H=float((su + dl * mc.DAYS - sm > 0).mean()),
                             L=float((0.95 * (su + dl * mc.DAYS) - 1.24 * sm > 0).mean())))
    T = pd.DataFrame(rows)
    T = T[T.w > 0]
    out = T.groupby("delta").apply(lambda g: pd.Series({
        "E_P1_H": np.average(g.H, weights=g.w), "E_P1_L": np.average(g.L, weights=g.w),
        "min_P1_L": g.L.min(), "worlds": len(g)}), include_groups=False)
    print(out.round(4).to_string())


if __name__ == "__main__":
    main()
