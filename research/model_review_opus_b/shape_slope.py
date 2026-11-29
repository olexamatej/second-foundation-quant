"""Slope of the spread (own impact removed) on shape14 (gate-known hour shape, D-15..D-2), per era. Read-only.
Live unified centre shift from shape = 0.6 EUR/MW * 2 MW/EUR = 1.2 EUR per EUR of shape."""
import importlib.util
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("ev", ROOT / "research/opp180_jump/eval.py")
ev = importlib.util.module_from_spec(spec); spec.loader.exec_module(ev)
m = ev.load()
m["yc"] = m.y + 0.0195 * m.q_us
m["rel"] = m.yc - m.groupby("day").yc.transform("mean")
eras = [("arch23", "2023-01-01", "2024-01-01"), ("arch24", "2024-01-01", "2025-01-01"), ("r1", "2025-01-01", "2025-07-31"),
        ("r2", "2025-07-31", "2026-11-23"), ("r3<=03-31", "2026-11-23", "2027-04-01"), ("r3 04-06", "2027-04-01", "2027-07-01")]
def ols(g, ycol):
    x, y = g["shape"].to_numpy(), g[ycol].to_numpy()
    xm, ym = x - x.mean(), y - y.mean()
    b = (xm @ ym) / (xm @ xm); e = ym - b * xm
    sc = pd.Series(xm * e).groupby(g.day.to_numpy()).sum()
    return b, b / (np.sqrt((sc ** 2).sum()) / (xm @ xm))
for name, a, c in eras:
    g = m[(m.t >= pd.Timestamp(a, tz="UTC")) & (m.t < pd.Timestamp(c, tz="UTC")) & (m["shape"] != 0)]
    b1, t1 = ols(g, "yc"); b2, t2 = ols(g, "rel")
    print(f"{name:10s} days {g.day.nunique():4d}  spread~shape b {b1:+.2f} (t {t1:+.1f})   rel-spread~shape b {b2:+.2f} (t {t2:+.1f})   live 1.2")
