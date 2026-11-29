"""Summarise out/sim: Δ vs base (EUR/day, Newey-West t, lag 5) and P(1.) vs Mixstars proxy on the 720-day MC
(research/crowd_sim/mc.paths: month-matched 5-day blocks, regime H = as is, L = us ×0.95, Mixstars ×1.24; G0 = 0).

  uv run python -I research/crowd_hours/summ.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "research/crowd_sim"))
from mc import paths  # noqa: E402

RUNS = HERE / "out/sim"




def tstat(d: np.ndarray, lag: int = 5) -> float:
    n = len(d)
    e = d - d.mean()
    v = e @ e / n
    for j in range(1, lag + 1):
        v += 2 * (1 - j / (lag + 1)) * (e[j:] @ e[:-j]) / n
    return float(d.mean() / np.sqrt(v / n)) if v > 0 else 0.0


def main() -> None:
    R = {}
    for f in RUNS.glob("*.csv"):
        o, w, k = f.stem.split("_")
        R[(o, w, float(k[1:]))] = pd.read_csv(f).set_index("day")
    days = next(iter(R.values())).index
    idx = paths(days, np.random.default_rng(11))
    rows = []
    for (o, w, k), d in sorted(R.items()):
        b = R[("base", w, k)]
        us, mx = d.us.reindex(days).fillna(0).values, d.mix.reindex(days).fillna(0).values
        dd = us - b.us.reindex(days).fillna(0).values
        su, sm = us[idx].sum(1), mx[idx].sum(1)
        rows.append(dict(world=w, k=k, ours=o, us_k_day=us.mean() / 1e3, mix_k_day=mx.mean() / 1e3,
                         d_k_day=dd.mean() / 1e3, t=tstat(dd) if o != "base" else np.nan,
                         gap_k_day=(us - mx).mean() / 1e3, P1_H=float((su - sm > 0).mean()),
                         P1_L=float((0.95 * su - 1.24 * sm > 0).mean())))
    T = pd.DataFrame(rows)
    T.to_csv(HERE / "out/sim_summary.csv", index=False)
    pd.set_option("display.width", 200)
    s = T.round(3).to_string(index=False)
    (HERE / "out/sim_summary.txt").write_text(s)
    print(s)


if __name__ == "__main__":
    main()
