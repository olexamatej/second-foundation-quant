"""Paired comparison of seasonal-prior variants vs base (v2rs book agg20_0.5 on v2rb's Ŝ), 60/180 MW, 10 orders.

Reads runs/research/season_prior/ev/<variant>/agg20_0.5_<L>_10.csv (research/sizing/evaluate.py output).
  .venv/bin/python research/season_prior/report.py [variants...]
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
EV = ROOT / "runs/research/season_prior/ev"
SEAS = {12: "DJF", 1: "DJF", 2: "DJF", 3: "MAM", 4: "MAM", 5: "MAM", 6: "JJA", 7: "JJA", 8: "JJA", 9: "SON", 10: "SON", 11: "SON"}


def load(v: str, L: int) -> pd.Series:
    d = pd.read_csv(EV / v / f"agg20_0.5_{L}_10.csv", parse_dates=["day"])
    return d.set_index("day")["pnl"]


def tstat(x: pd.Series) -> float:
    return float(x.mean() / x.std() * np.sqrt(len(x))) if len(x) > 1 and x.std() > 0 else 0.0


def stats(p: pd.Series) -> dict:
    c = p.cumsum()
    return {"total": p.sum(), "maxdd": float((c - c.cummax()).min()), "worst": p.min()}


def main() -> None:
    vs = sys.argv[1:] or sorted(x.name for x in EV.iterdir() if x.name != "base")
    for L in (60, 180):
        b = load("base", L)
        sb = stats(b)
        print(f"\n=== {L} MW | base total {sb['total']/1e6:.3f}M maxDD {sb['maxdd']/1e3:.0f}k worst {sb['worst']/1e3:.0f}k")
        print(f"{'variant':10s} {'Δtot k':>8s} {'t':>5s} {'Δ24 k':>7s} {'t24':>5s} {'ΔmaxDD':>7s} {'Δworst':>7s} {'Δ30d':>6s} {'Δ90d':>6s} | "
              "Δ/day by season 2024 (DJF MAM JJA SON) | 2023H2")
        for v in vs:
            try:
                p = load(v, L)
            except FileNotFoundError:
                continue
            d = (p - b.reindex(p.index)).dropna()
            s = stats(p)
            d24 = d[d.index.year == 2024]
            d23 = d[d.index.year == 2023]
            seas = d24.groupby(d24.index.month.map(SEAS)).mean()
            print(f"{v:10s} {d.sum()/1e3:8.0f} {tstat(d):5.2f} {d24.sum()/1e3:7.0f} {tstat(d24):5.2f} "
                  f"{(s['maxdd']-sb['maxdd'])/1e3:7.0f} {(s['worst']-sb['worst'])/1e3:7.0f} {d.tail(30).sum()/1e3:6.0f} "
                  f"{d.tail(90).sum()/1e3:6.0f} | " + " ".join(f"{seas.get(k, np.nan):6.0f}" for k in ("DJF", "MAM", "JJA", "SON"))
                  + f" | {d23.mean():6.0f} (t {tstat(d23):.2f})")
    if len(sys.argv) == 2:
        v = sys.argv[1]
        for L in (60, 180):
            b, p = load("base", L), load(v, L)
            d = (p - b).dropna()
            m = d.groupby(d.index.to_period("M")).agg(["sum", "mean", "count"])
            m["t"] = d.groupby(d.index.to_period("M")).apply(tstat)
            m["base"] = b.groupby(b.index.to_period("M")).sum()
            print(f"\n{v} @ {L} MW monthly Δ (EUR):\n", m.round(0).to_string())


if __name__ == "__main__":
    main()
