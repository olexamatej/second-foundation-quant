"""Descriptive residual-bias tables (spread − Ŝ), hours 06–23, by year × {month, hour block, weekday, d̂ q5, netload q5}.
  .venv/bin/python research/dayside_bias/diag.py > research/dayside_bias/out_diag.txt
Quintile cut points are per-year (descriptive only; the overlays use trailing cut points).
Cells: mean r (€/MWh) and a day-clustered t (day means within the cell).
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
A = pd.read_parquet(ROOT / "data/dayside_bias/panel.parquet")
A = A[(A.t.dt.hour >= 6) & A.r.notna()].copy()
A["yr"] = A.t.dt.year.astype(str)
A["blk"] = pd.cut(A.t.dt.hour, [5, 8, 15, 19, 23], labels=["06-08", "09-15", "16-19", "20-23"]).astype(str)
A["wd"] = A.t.dt.dayofweek.map(dict(enumerate("Mo Tu We Th Fr Sa Su".split())))
A["mo"] = A.t.dt.month
for c in ("dhat", "netload"):
    A[c + "_q"] = A.groupby("yr")[c].transform(lambda x: pd.qcut(x, 5, labels=False) + 1)


def cell(g):
    d = g.groupby("day").r.mean()
    t = d.mean() / d.std(ddof=1) * np.sqrt(len(d)) if len(d) > 2 else np.nan
    return f"{g.r.mean():+6.1f}({t:+4.1f})"


def tab(key):
    yrs = sorted(A.yr.unique())
    print(f"\n== r by {key} × year (mean (t), hours 06-23) ==")
    print(f"{key:>8s} " + " ".join(f"{y:>13s}" for y in yrs) + "   signs+")
    for k, g in A.groupby(key):
        vals = [g[g.yr == y] for y in yrs]
        sg = sum(v.r.mean() > 0 for v in vals if len(v))
        print(f"{str(k):>8s} " + " ".join(f"{cell(v):>13s}" if len(v) else " " * 13 for v in vals) + f"   {sg}/{sum(len(v) > 0 for v in vals)}")


D = A.groupby(["day", "era", "yr"]).agg(r=("r", "mean"), sp=("spread", "mean"), S=("S", "mean")).reset_index()
print("== day-level mean r by year (06-23) ==")
for y, g in D.groupby("yr"):
    print(f"{y} n {len(g):3d} r {g.r.mean():+6.2f} t {g.r.mean() / g.r.std() * np.sqrt(len(g)):+5.2f} | spread {g.sp.mean():+6.2f} S {g.S.mean():+6.2f}"
          f" | corr(S,spread) day {np.corrcoef(g.S, g.sp)[0, 1]:+.2f} | AR1 r {g.r.autocorr():+.2f}")
for e, g in D.groupby("era"):
    print(f"{e:4s} n {len(g):3d} r {g.r.mean():+6.2f} t {g.r.mean() / g.r.std() * np.sqrt(len(g)):+5.2f} AR1 {g.r.autocorr():+.2f}"
          f" | 30d-rolling r sd {g.r.rolling(30).mean().std():.2f}")
for k in ("mo", "blk", "wd", "dhat_q", "netload_q"):
    tab(k)
