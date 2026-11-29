"""Rung-level PnL of the live v2rs book from runs/live/pnl.jsonl (per-order rows). Read-only log analysis.

  python3 research/sf60_fills/rungs.py /tmp/sf60f/snap
Rung r = rank of the order within its hour by aggressiveness (0 = most aggressive). On 10-order hours r 0-4 is the
+20 half, r 5-9 the passive half. Per rung: fill rate, filled MWh, PnL, PnL/MWh, split by |Ŝ| proxy and by side.
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd

snap = Path(sys.argv[1])
best = {}
for line in (snap / "pnl.jsonl").read_text().splitlines():
    r = json.loads(line)
    if r.get("voided_by") is None and (r["day"] not in best or r["revision"] >= best[r["day"]]["revision"]):
        best[r["day"]] = r
rows = []
for d, r in best.items():
    for h in r["hours"]:
        rows.append(dict(day=d, **h))
O = pd.DataFrame(rows)
O["hour"] = O.hour.astype(int)
n = O.groupby(["day", "hour"]).price.transform("size")
O["n"] = n
sg = np.where(O.side == "buy", 1, -1)
O["aggp"] = sg * O.price
O["rung"] = O.groupby(["day", "hour"]).aggp.rank(ascending=False, method="first").astype(int) - 1
O["cap"] = O.groupby(["day", "hour"]).mw.transform("sum")
O["spr"] = O.realised - O.da
O["sg"] = sg
# limit distance from DA in our favour: how far DA was inside the limit (>0 = filled with room)
O["room"] = sg * (O.price - O.da)
O60 = O[(O.n == 10) & (O.day >= "2025-07-31")].copy()
days = sorted(O60.day.unique())
print(f"10-order days since 07-31: {len(days)} ({days[0]}..{days[-1]}), order rows {len(O60)}")
# per-hour: aggressive vs passive price gap, and hit
H = O60.groupby(["day", "hour"]).apply(lambda g: pd.Series(dict(
    side=g.sg.iloc[0], gap=(g.aggp[g.rung < 5].min() - g.aggp[g.rung >= 5].max()),
    fill_a=g.filled[g.rung < 5].sum() / g.mw[g.rung < 5].sum(), fill_p=g.filled[g.rung >= 5].sum() / g.mw[g.rung >= 5].sum(),
    pnl_a=g.pnl[g.rung < 5].sum(), pnl_p=g.pnl[g.rung >= 5].sum(), hit=float(g.sg.iloc[0] * g.spr.iloc[0] > 0),
    cap=g.mw.sum(), spr=g.spr.iloc[0], room=g.room[g.rung == 9].iloc[0])), include_groups=False).reset_index()
print("median aggr-passive price gap €:", H.gap.median().round(2), " total mw/hour median", H.cap.median())
print("\n== per rung (60 MW days) ==")
R = O60.groupby("rung").agg(fill=("filled", "sum"), mw=("mw", "sum"), pnl=("pnl", "sum"))
R["fill_rate"] = R.fill / R.mw
R["eur_per_mwh"] = R.pnl / R.fill
print(R.round(2).to_string())
print("\n== half x passive-filled? (does the passive half filling signal adverse selection?) ==")
H["pf"] = H.fill_p > 0.5
H["af"] = H.fill_a > 0.5
for k, g in H.groupby(["af", "pf"]):
    print(f"aggr_filled={k[0]!s:5} pass_filled={k[1]!s:5} hours {len(g):4d} hit {g.hit.mean():.2f} pnl_a {g.pnl_a.sum():9.0f} pnl_p {g.pnl_p.sum():9.0f}  €/h aggr {g.pnl_a.mean():7.0f}")
# |Ŝ| proxy: q = cap... q is capped at 60 for most hours; use passive room-free proxy: passive limit - D̂ unknown here.
# Fill-only-aggr hours = DA between the two halves: DA moved against passive limit
print("\n== aggressive half PnL by passive-fill state and side ==")
print(H.groupby(["pf", "side"]).agg(h=("hit", "size"), hit=("hit", "mean"), pnl_a=("pnl_a", "sum"), pnl_p=("pnl_p", "sum")).round(2))
H["month"] = H.day.str[:7]
print("\n== per day: hit, fill_a, fill_p, pnl_a, pnl_p ==")
D = H.groupby("day").agg(hit=("hit", "mean"), fa=("fill_a", "mean"), fp=("fill_p", "mean"), pa=("pnl_a", "sum"), pp=("pnl_p", "sum"))
print(D.round(2).to_string())
print("\nsum pnl_a", D.pa.sum().round(), "pnl_p", D.pp.sum().round(), " t(pnl_a daily)", (D.pa.mean() / D.pa.std() * np.sqrt(len(D))).round(2))
H.to_csv(Path(__file__).parent / "hours.csv", index=False)
