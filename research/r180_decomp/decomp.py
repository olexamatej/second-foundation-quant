"""Actual logged PnL (runs/live/pnl.jsonl) split into day-mean part N·n̄·ȳ and intraday part Σ(n−n̄)(y−ȳ),
y = realised − DA, n = our signed filled MW per hour; last logged record per delivery day.  Eras: 60 MW (2025-07-31..
2026-11-22), 180 MW (2026-11-23..).  Linear proxy: impact of changing our size is not modelled.
  .venv/bin/python -I research/r180_decomp/decomp.py
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
ROOT = Path(__file__).resolve().parents[2]
last = {}
for line in open(ROOT / "runs/live/pnl.jsonl"):
    r = json.loads(line)
    if r.get("voided_by") or not r.get("hours"):
        continue
    last[r["day"]] = r
rows = []
for day, r in last.items():
    by = {}
    for h in r["hours"]:
        hh = int(h["hour"]); f = float(h.get("filled") or 0.0)
        n = f if h["side"] == "buy" else -f
        b = by.setdefault(hh, {"n": 0.0, "pnl": 0.0, "y": float(h["realised"]) - float(h["da"])})
        b["n"] += n; b["pnl"] += float(h.get("pnl") or 0.0)
    for hh, b in by.items():
        rows.append({"day": day, "hour": hh, **b, "strat": r["strategy"]})
H = pd.DataFrame(rows)
H = H[H.day >= "2025-07-31"]
H["era"] = np.where(H.day >= "2026-11-23", "180", "60")


def hac_t(x):
    x = np.asarray(x, float); n = len(x); L = int(np.floor(4 * (n / 100.0) ** (2 / 9)))
    e = x - x.mean(); v = e @ e / n + 2 * sum((1 - l / (L + 1)) * (e[l:] @ e[:-l]) / n for l in range(1, L + 1))
    return x.mean() / np.sqrt(v / n)


def dec(g):
    N = len(g); nb, yb = g.n.mean(), g.y.mean()
    return pd.Series({"pnl": g.pnl.sum(), "ny": (g.n * g.y).sum(), "dpart": N * nb * yb,
                      "intra": ((g.n - nb) * (g.y - yb)).sum(), "nbar": nb, "ybar": yb, "absn": g.n.abs().mean()})


D = H.groupby(["era", "day"]).apply(dec).reset_index()
for e, g in D.groupby("era"):
    print(f"\n=== {e} MW: {len(g)} days {g.day.min()}..{g.day.max()}")
    print(f"  logged pnl {g.pnl.mean():+8.0f} €/d (t {hac_t(g.pnl):+.2f}) | Σn·y {g.ny.mean():+8.0f}")
    print(f"  day-mean part {g.dpart.mean():+8.0f} €/d (t {hac_t(g.dpart):+.2f}) | intraday part {g.intra.mean():+8.0f} €/d (t {hac_t(g.intra):+.2f})")
    print(f"  mean |n| {g.absn.mean():.1f} MW | P(sign n̄ = sign ȳ) {(np.sign(g.nbar) == np.sign(g.ybar)).mean():.2f} | mean ȳ {g.ybar.mean():+.2f} €/MWh")
    if e == "180":
        g = g.assign(m=g.day.str[:7])
        print(g.groupby("m")[["pnl", "dpart", "intra"]].agg(["mean", "count"]).round(0).to_string())
        h = len(g) // 2
        for nm, s in (("first half", g.iloc[:h]), ("second half", g.iloc[h:])):
            print(f"  {nm}: pnl {s.pnl.mean():+.0f}  day {s.dpart.mean():+.0f} (t {hac_t(s.dpart):+.2f})  intra {s.intra.mean():+.0f} (t {hac_t(s.intra):+.2f})")
        print("  strategies:", g.merge(H.groupby('day').strat.first().reset_index(), on='day').strat.value_counts().to_dict())
