"""Task 1b: what kind of days carry the leaders' May–June edge. data/krejzac only, read-only.

  .venv/bin/python research/sf_mayjun/gap.py > research/sf_mayjun/out_gap.txt
"""
import json, numpy as np, pandas as pd
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
TOP = ['Els Quantre Fantàstics', 'fritezovane opice', 'aLLMighty aLLMonds', 'Gaians', '2Good2BeTrue']
ov = json.loads((ROOT / "data/krejzac/overview_all.json").read_text())
Dd = pd.DataFrame(ov["daily"]).set_index("day"); Dd.index = pd.to_datetime(Dd.index); Dd = Dd[Dd.settled_hours == 24]
rows = []
for f in sorted((ROOT / "data/krejzac/days").glob("*.json")):
    d = json.loads(f.read_text())
    if d.get("complete"):
        rows += [dict(day=d["day"], team=t["team_name"], pnl=t["pnl_eur"]) for t in d["teams"]]
T = pd.DataFrame(rows).pivot(index="day", columns="team", values="pnl"); T.index = pd.to_datetime(T.index)
X = Dd.join(T[TOP].mean(axis=1).rename("top5")).join(T["bahnaci.cz"].rename("us"))
X["fb"] = X.full_buy_eur; X["absfb"] = X.fb.abs(); X["gap"] = X.top5 - X.us
X["us_dir_right"] = np.sign(X.our_net_mwh) == np.sign(X.fb)
for lab, a, b in [("S25 20MW 03-05..07-30", "2025-03-05", "2025-07-30"), ("60MW 07-31..03-04", "2025-07-31", "2026-03-04"),
                  ("CTRL26", "2026-03-05", "2026-05-03"), ("MJ26", "2026-05-04", "2026-06-06")]:
    x = X.loc[a:b]
    bu = np.polyfit(x.absfb / 1e3, x.us / 1e3, 1); bt = np.polyfit(x.absfb / 1e3, x.top5 / 1e3, 1)
    print(f"{lab:22s} n={len(x):3d} |full_buy|/d {x.absfb.mean()/1e3:5.1f}k  oracle/d {x.oracle_eur.mean()/1e3:5.1f}k | us {x.us.mean()/1e3:5.1f}k top5 {x.top5.mean()/1e3:5.1f}k "
          f"| slope on |fb|: us {bu[0]:+.2f} (icpt {bu[1]:+.1f}k) top5 {bt[0]:+.2f} (icpt {bt[1]:+.1f}k) | our net on right daily side {x.us_dir_right.mean():.2f} "
          f"| corr(us,fb) {x.us.corr(x.fb):+.2f} corr(top5,fb) {x.top5.corr(x.fb):+.2f}")
print("\nMJ26 per-day: us, top5, full_buy, our net MWh (sorted by |full_buy|)")
x = X.loc["2026-05-04":"2026-06-06"].sort_values("absfb", ascending=False)
print((x[["us", "top5", "fb", "our_net_mwh", "our_gross_mwh", "regime"]].assign(us=lambda z: (z.us/1e3).round(1), top5=lambda z: (z.top5/1e3).round(1), fb=lambda z: (z.fb/1e3).round(1))).head(14).to_string())
print("\nshare of the MJ26 gap (top5 − us, sum) by |full_buy| tercile:")
x = X.loc["2026-05-04":"2026-06-06"].copy(); x["terc"] = pd.qcut(x.absfb, 3, labels=["low", "mid", "high"])
g = x.groupby("terc", observed=True).agg(n=("gap", "size"), gap_k=("gap", lambda s: s.sum() / 1e3), us_k=("us", lambda s: s.sum() / 1e3), top5_k=("top5", lambda s: s.sum() / 1e3))
print(g.round(0).to_string())
