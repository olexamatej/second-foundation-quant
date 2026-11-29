"""impact180 Q1: mechanical DA impact of a price-taker X MW buy/sell on the released live curves (bot.impact.impact_taker).

Curves: data/orders_decode/curves/curves_*.json (live, include all teams' orders incl. ours, so X is added on top of the
current crowd and our own 60 MW book). Output: out/q1_hours.csv and the tables printed to stdout.
Run: .venv/bin/python -I research/impact180/q1_curves.py
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot.impact import clear, impact_taker  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
VOLS = (20, 60, 120, 180, 540, 900, 1800)
rows = []
for f in sorted(glob.glob(str(ROOT / "data/orders_decode/curves/curves_*.json"))):
    c = json.load(open(f))
    day = c["days"][0]["delivery_day"]
    for pr in c["products"]:
        p = np.asarray(pr["price_eur_mwh"], float)
        S = np.asarray(pr["cumulative_supply_mw"], float)
        D = np.asarray(pr["cumulative_demand_mw"], float)
        da = clear(p, S, D)[0]
        b = impact_taker(p, S, D, "buy", VOLS)
        s = impact_taker(p, S, D, "sell", VOLS)
        r = dict(day=day, hour=pd.Timestamp(pr["delivery_start"]).hour, da=da)
        for v, x, y in zip(VOLS, b, s):
            r[f"k{v}"] = (x - y) / (2 * v)  # adverse move per MW, mean of buy and sell
        rows.append(r)
d = pd.DataFrame(rows)
d = d[d.day >= "2025-07-31"]  # 60 MW phase only
d.to_csv(OUT / "q1_hours.csv", index=False)
print(f"live 60 MW curves {d.day.min()}..{d.day.max()}, {d.day.nunique()} days, {len(d)} hours")


def q(x, p):
    return np.nanquantile(x, p)


def row(lab, g):
    return f"| {lab} | {len(g)} | " + " | ".join(
        f"{g[f'k{v}'].mean():.4f} / {g[f'k{v}'].median():.4f} / {q(g[f'k{v}'], .9):.4f}" for v in (60, 180, 540, 900)) + " |"


print("| hours | n | K60 mean / median / p90 | K180 | K540 (3×180) | K900 (5×180) |")
print("|---|---|---|---|---|---|")
print(row("all", d))
blocks = pd.cut(d.hour, [-1, 2, 5, 9, 15, 19, 23], labels=["00-02", "03-05", "06-09", "10-15", "16-19", "20-23"])
for b, g in d.groupby(blocks, observed=True):
    print(row(f"UTC {b}", g))
terc = pd.qcut(d.da, 3, labels=["DA low", "DA mid", "DA high"])
for b, g in d.groupby(terc, observed=True):
    print(row(f"{b} ({g.da.min():.0f}..{g.da.max():.0f})", g))
for m, g in d.groupby(d.day.str[:7]):
    print(row(m, g))
day = d.groupby("day")[[f"k{v}" for v in VOLS]].mean()
print("\nday-mean K180: median %.4f, p10 %.4f, p90 %.4f; share of hours with zero move at 180 MW: %.0f%%; at 60 MW: %.0f%%" % (
    day.k180.median(), day.k180.quantile(.1), day.k180.quantile(.9), 100 * (d.k180 == 0).mean(), 100 * (d.k60 == 0).mean()))
print("own 180 MW taker move EUR/MWh: mean %.2f, median %.2f, p90 %.2f, p99 %.2f" % tuple(
    180 * x for x in (d.k180.mean(), d.k180.median(), q(d.k180, .9), q(d.k180, .99))))
print("persistence: corr(day-mean K180, previous day) = %.2f" % day.k180.autocorr())
