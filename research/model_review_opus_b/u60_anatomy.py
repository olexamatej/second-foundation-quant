"""Anatomy of live U60 (2a9c2b4) PnL from runs/live/pnl.jsonl: by side, hour block, |DA-R| regime, and the worst days.
Per-line pnl is the game's own settlement. Read-only."""
import json
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
rows = [json.loads(l) for l in open(ROOT / "runs/live/pnl.jsonl")]
d = pd.DataFrame(rows).sort_values(["day", "revision"]).drop_duplicates("day", keep="last")
d = d[d.strategy.str.contains("rhatu0.6")]
L = []
for _, r in d.iterrows():
    for h in r["hours"]:
        L.append((r["day"], int(h["hour"]), h["side"], h["filled"] or 0.0, h["da"], h["realised"], h["pnl"] or 0.0))
X = pd.DataFrame(L, columns=["day", "h", "side", "filled", "da", "rt", "pnl"])
nd = X.day.nunique()
print(f"U60 live days {nd} ({X.day.min()}..{X.day.max()}), total {X.pnl.sum()/nd:+.0f}/day")
X["blk"] = pd.cut(X.h, [-1, 5, 11, 17, 23], labels=["00-05", "06-11", "12-17", "18-23"])
print("\nEUR/day by side x block:\n", (X.pivot_table(index="blk", columns="side", values="pnl", aggfunc="sum", observed=False) / nd).round(0).to_string())
print("\nMWh/day by side:", (X.groupby("side").filled.sum() / nd).round(0).to_dict())
H = X.groupby(["day", "h"]).agg(da=("da", "first"), rt=("rt", "first"), pnl=("pnl", "sum"),
                                 net=("filled", lambda s: 0)).reset_index()
net = X.assign(sg=np.where(X.side == "buy", 1, -1) * X.filled).groupby(["day", "h"]).sg.sum()
H["net"] = net.values
H["sp"] = H.rt - H.da
H["spbin"] = pd.cut(H.sp, [-1e9, -100, -40, -10, 10, 40, 100, 1e9])
print("\nby realised spread bin: hours, mean net MW, EUR/day contribution\n",
      H.groupby("spbin", observed=False).agg(n=("pnl", "size"), net=("net", "mean"), pnl=("pnl", "sum")).assign(pnl=lambda g: (g.pnl / nd).round(0)).round(1).to_string())
day = X.groupby("day").pnl.sum().sort_values()
print("\nworst 6 days:")
for dd in day.index[:6]:
    g = H[H.day == dd]
    print(f"  {dd} {day[dd]:+9.0f}  mean net {g.net.mean():+5.0f} MW  mean spread {g.sp.mean():+6.1f}  max|spread| {g.sp.abs().max():5.0f}  "
          f"worst hour {int(g.loc[g.pnl.idxmin(), 'h']):02d} {g.pnl.min():+8.0f}")
s = day.sort_values(ascending=False)
print(f"\nex-top-5 {s.iloc[5:].mean():+.0f}/day; top-5 share of total {s.iloc[:5].sum()/s.sum():.0%}; ex-top-10 {s.iloc[10:].mean():+.0f}")
