"""Live realised PnL by strategy name and period (local runs/live/pnl.jsonl + VM copies on disk). Read-only."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
rows = []
for f in [ROOT / "runs/live/pnl.jsonl", Path("/tmp/sf_r3x/fresh/pnl_vm.jsonl"), ROOT / "data/rev_jumpsize/pnl_vm_0441.jsonl"]:
    if not f.exists():
        continue
    for l in open(f):
        try:
            r = json.loads(l)
        except ValueError:
            continue
        if r.get("pnl_eur") is None:
            continue
        rows.append((r["day"], r.get("strategy", ""), float(r["pnl_eur"]), r.get("revision", 0), float(r.get("traded_mwh") or 0), str(f.name)))
d = pd.DataFrame(rows, columns=["day", "strat", "pnl", "rev", "mwh", "src"])
d = d.sort_values(["day", "rev"]).drop_duplicates("day", keep="last")
d["day"] = pd.to_datetime(d.day)
d = d[d.day >= "2026-11-23"]
def tag(s):
    if "rhatu0.6" in s: return "U60 2a9c2b4"
    if "rhatu0.55" in s: return "U55 1dc4ceb"
    if "rhat-mm" in s: return "rhat-mm"
    if "jump80" in s: return "book 80/40"
    if "jump60" in s: return "book 60/30"
    if "jump" in s: return "book jump<=40"
    return "older"
d["tag"] = d.strat.map(tag)
def st(x):
    x = x.pnl
    ex5 = x.drop(x.nlargest(5).index).mean() if len(x) > 6 else np.nan
    cum = x.cumsum(); dd = (cum - cum.cummax()).min()
    return pd.Series(dict(n=len(x), first=None, mean=x.mean(), t=x.mean() / x.std() * np.sqrt(len(x)) if len(x) > 2 else np.nan,
                          ex5=ex5, worst=x.min(), maxdd=dd, mwh=None))
g = d.groupby("tag", sort=False)
out = g.apply(st)
out["first"] = g.day.min().dt.date; out["last"] = g.day.max().dt.date; out["mwh"] = g.mwh.mean()
pd.set_option("display.width", 200)
print(out.round(0).to_string())
u = d[d.tag == "U60 2a9c2b4"].copy()
u["m"] = u.day.dt.to_period("M")
print("\nU60 by month:\n", u.groupby("m").pnl.agg(["size", "mean", "min"]).round(0).to_string())
print("\nlast 10 days:\n", d.tail(10)[["day", "tag", "pnl", "mwh"]].to_string())
