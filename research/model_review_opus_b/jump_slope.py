"""Slope of the spread (own impact removed, K 0.0195) on the gate-known midnight wind jump z, per era and hour block,
vs the EUR/z centre shift the live unified book applies (0.6*MW/z + extra EUR/z). Read-only.
Data: research/opp180_jump loader (archive 2023-24, r1, r2, r3 to 2027-06-29) + /tmp/sf_r3x/fresh/h/base*.parquet."""
import importlib.util
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("ev", ROOT / "research/opp180_jump/eval.py")
ev = importlib.util.module_from_spec(spec); spec.loader.exec_module(ev)
m = ev.load()
m["yc"] = m.y + 0.0195 * m.q_us
m = m[["t", "day", "h", "yc", "z"]]
# extend game days after 2027-06-29 from the newest harness base (same z definition per audit_2a9c2b4 §1)
for f in ["/tmp/sf_r3x/fresh/h/base_0510.parquet", "/tmp/sf_r3x/fresh/h/base.parquet"]:
    try:
        b = pd.read_parquet(f)
    except Exception:
        continue
    b = b[b.t > m.t.max()]
    if len(b):
        b = b.assign(yc=b.y + 0.0195 * b.q_us.fillna(0), z=b.jz)[["t", "day", "h", "yc", "z"]]
        b["day"] = b.day.astype(str)
        m = pd.concat([m, b], ignore_index=True)
        print("extended with", f, b.t.min(), b.t.max())
print("data", m.t.min(), m.t.max(), "days", m.day.nunique())
live_eur = {"00-05": 0.6 * 40 + 25, "06-11": 0.6 * 80, "12-17": 0.6 * 40, "18-23": 12.0}
blk = pd.cut(m.h, [-1, 5, 11, 17, 23], labels=list(live_eur))
eras = [("arch23", "2023-01-01", "2024-01-01"), ("arch24", "2024-01-01", "2025-01-01"), ("r1", "2025-01-01", "2025-07-31"),
        ("r2", "2025-07-31", "2026-11-23"), ("r3<=03-31", "2026-11-23", "2027-04-01"),
        ("r3 04-08", "2027-04-01", "2027-09-01"), ("r3 >=09", "2027-09-01", "2030-01-01")]
def slope(g):
    g = g.dropna(subset=["yc", "z"])
    if g.day.nunique() < 20:
        return np.nan, np.nan, 0
    x, y = g.z.to_numpy(), g.yc.to_numpy()
    xm, ym = x - x.mean(), y - y.mean()
    b = (xm @ ym) / (xm @ xm)
    e = ym - b * xm
    sc = pd.Series(xm * e).groupby(g.day.to_numpy()).sum()   # day-clustered SE
    se = np.sqrt((sc ** 2).sum()) / (xm @ xm)
    return b, b / se, g.day.nunique()
rows = []
for name, a, c in eras:
    sel = (m.t >= pd.Timestamp(a, tz="UTC")) & (m.t < pd.Timestamp(c, tz="UTC"))
    for k in live_eur:
        b, t, n = slope(m[sel & (blk == k)])
        rows.append((name, k, n, b, t, live_eur[k]))
R = pd.DataFrame(rows, columns=["era", "block", "days", "slope_eur_per_z", "t", "live_shift_eur_per_z"])
R["live/slope"] = R.live_shift_eur_per_z / R.slope_eur_per_z
pd.set_option("display.width", 200)
print(R.round(2).to_string(index=False))
