"""Re-clear the current bot on the first 180 MW days (released curves, our logged orders stripped), hours 06–23.

Which part of the 180 MW loss is the day direction (day-mean of Ŝ) and which the size?  Variants:
  base β 0.10 / 0.05 / 0.025 ; shape-only (Ŝ − day-mean Ŝ, β 0.10) ; day-only (day-mean Ŝ for every hour).
Decomposition of base PnL into day part 18·n̄·ȳ and intraday part Σ(n−n̄)(y−ȳ), with y = realised − own clearing price.
Control: same on the 60 MW era (pre-fresh 60a and fresh 60f).

  nice .venv/bin/python -I research/dayside3_cap/reclear180.py > research/dayside3_cap/out_reclear180.txt
"""
from __future__ import annotations

import pickle
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd

import fix_eval as fe

recs = pickle.load(open(fe.D / "recs.pkl", "rb"))
day = np.array([str(r["day"])[:10] for r in recs])
cap = np.array([r["cap"] for r in recs], float)
era = np.where(cap >= 180, "180", np.where(day >= fe.FRESH, "60f", np.where(cap >= 60, "60a", "20")))
s = np.array([r["s"] for r in recs], float)
sm = pd.Series(s).groupby(day).transform("mean").to_numpy()


def run(sv, beta, capv):
    fe.BETA = beta
    out = []
    for j, r in enumerate(recs):
        rr = dict(r, s=sv[j])
        out.append(rr)
    pnl, n = fe.run(out, capv, np.zeros(len(out)))
    return pnl, n


def daily(x, m):
    return pd.Series(x[m]).groupby(day[m]).sum()


for capv, label in ((180.0, "cap 180"), (60.0, "cap 60")):
    base, nb = run(s, 0.10, capv)
    print(f"\n######## book {label}")
    for e in ("60a", "60f", "180"):
        m = era == e
        if m.sum() == 0:
            continue
        b = daily(base, m)
        # decomposition
        real = np.array([r["real"] for r in recs])
        y = pd.Series(base[m] / np.where(nb[m] == 0, np.nan, nb[m]))  # per-MWh realised edge incl. own price
        df = pd.DataFrame({"d": day[m], "n": nb[m], "pnl": base[m]})
        df["y"] = np.where(df.n != 0, df.pnl / df.n.replace(0, np.nan), 0.0)
        g = df.groupby("d")
        dpart = g.apply(lambda x: len(x) * x.n.mean() * x.y.mean())
        ipart = g.pnl.sum() - dpart
        print(f"\n=== era {e}: {m.sum() // 18} days | base β0.10 {fe.stats(b)}")
        print(f"    decomposition €/d: day-mean part {dpart.mean():+8.0f} (t {fe.hac_t(dpart):+.2f}) | intraday part {ipart.mean():+8.0f} (t {fe.hac_t(ipart):+.2f})")
        for name, sv, beta in (("β 0.05", s, 0.05), ("β 0.025", s, 0.025), ("shape-only β0.10", s - sm, 0.10),
                               ("day-only β0.10", sm, 0.10)):
            alt, _ = run(sv, beta, capv)
            a = daily(alt, m)
            print(f"    {name:18s} level {a.mean():+8.0f} €/d | Δ vs base {fe.stats(a - b)}")
