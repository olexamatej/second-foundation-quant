"""Paired daily Δ vs base for each bt world (research/crowd180/out/bt_k*_a*/): mean €/day, NW t (lag 5), last 90 d, share of days > 0."""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

OUT = Path(__file__).parent / "out"


def nw_t(x, L=5):
    x = np.asarray(x) - np.mean(x); n = len(x)
    v = x @ x / n + 2 * sum((1 - l / (L + 1)) * (x[l:] @ x[:-l]) / n for l in range(1, L + 1))
    return np.mean(np.asarray(x) + 0) if v <= 0 else None, v


rows = []
for w in sorted(OUT.glob("bt_k*_a*")):
    if not w.is_dir():
        continue
    for f in sorted(w.glob("base_*.csv")):
        b = pd.read_csv(f)
        tag = f.stem[5:]
        for g in sorted(w.glob(f"*_{tag}.csv")):
            v = g.stem[: -len(tag) - 1]
            c = pd.read_csv(g)
            d = c.pnl.values - b.pnl.values
            dm = d - d.mean(); n = len(d)
            var = dm @ dm / n + 2 * sum((1 - l / 6) * (dm[l:] @ dm[:-l]) / n for l in range(1, 6))
            rows.append(dict(world=w.name[3:], cfg=tag, variant=v, base_day=round(b.pnl.mean()), d_day=round(d.mean()),
                             t=round(d.mean() / np.sqrt(var / n), 2) if v != "base" else np.nan,
                             d90=round(d[-90:].mean()), pos=round((d > 0).mean(), 2),
                             crowd_days_d=round(d[c.crowd_on.values].mean()) if c.crowd_on.any() else 0))
r = pd.DataFrame(rows)
r.to_csv(OUT / "bt_summary.csv", index=False)
pd.set_option("display.width", 250)
for (w, cfg), g in r.groupby(["world", "cfg"], sort=False):
    print(f"\n## world {w}  cfg {cfg}  base {g.base_day.iloc[0]:,} €/d")
    print(g[g.variant != "base"][["variant", "d_day", "t", "d90", "pos", "crowd_days_d"]].to_string(index=False))
