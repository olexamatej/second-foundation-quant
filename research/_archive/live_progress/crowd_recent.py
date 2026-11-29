"""Others' filled net flow per hour from cached live DA curves (read-only, cache from live_impact/fetch.py).
Usage: python crowd_recent.py /tmp/sfl FROM_DAY"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/scripts/live_impact")); sys.path.insert(0, str(ROOT))
from teams import flows  # noqa
C = ROOT / "research/scripts/live_impact/cache"
D = Path(sys.argv[1]); FROM = sys.argv[2] if len(sys.argv) > 2 else "2025-01-14"
P = {}
for l in open(D / "pnl.jsonl"):
    r = json.loads(l); P[r["day"]] = r
rows = []
for f in sorted(C.glob("orders_*.csv")):
    day = f.stem[7:]
    if day < FROM or day not in P: continue
    cv = json.loads((C / f"curves_{day}.json").read_text())
    o = pd.read_csv(f)
    # drop thermal steps misread as team sells (sf-live-status Crowd): step > 20 MW and price > -89.85
    o = o[~((o.side != "buy_cap_est") & (o.mw > 20.001) & (o.price > -89.85))]
    fl = flows(cv["products"], o)
    hrs = {int(h["hour"]): h for h in P[day]["hours"]}
    for r in fl.itertuples():
        hr = pd.Timestamp(r.delivery_start).hour; h = hrs.get(hr)
        if h is None: continue
        own = h["filled"] * (1 if h["side"] == "buy" else -1)
        rows.append(dict(day=day, hour=hr, lim_net=r.buy_filled - r.sell_filled - own, cap=r.buy_cap_est,
                         own=own, sp=h["realised"] - h["da"], nb=r.n_buy, ns=r.n_sell))
X = pd.DataFrame(rows)
X["oth"] = X.lim_net + X.cap
print("days", X.day.nunique(), X.day.min(), X.day.max(), "hours", len(X))
print("others filled net (limit only) mean/sd", X.lim_net.mean().round(1), X.lim_net.std().round(1), "| incl cap est", X.oth.mean().round(1))
print("n team orders/h buy,sell", X.nb.mean().round(1), X.ns.mean().round(1))
for c in ["lim_net", "oth"]:
    s = np.sign(X[c]); ok = s != 0
    print(c, "same side as us:", (np.sign(X[c]) == np.sign(X.own))[X.own != 0].mean().round(3),
          "| crowd right (sign=spread):", (s[ok] == np.sign(X.sp[ok])).mean().round(3),
          "| corr(net, sp):", np.corrcoef(X[c], X.sp)[0, 1].round(3))
print("our right:", (np.sign(X.own) == np.sign(X.sp))[X.own != 0].mean().round(3))
# crowd PnL proxy: net*sp
X["crowd_pnl"] = X.lim_net * X.sp; X["our_pnl"] = X.own * X.sp
d = X.groupby("day")[["crowd_pnl", "our_pnl", "lim_net", "sp"]].agg({"crowd_pnl": "sum", "our_pnl": "sum", "lim_net": "mean", "sp": "mean"})
print("crowd (all others, limit) pnl/day", d.crowd_pnl.mean().round(0), " ours", d.our_pnl.mean().round(0))
print("by hour: others net, our net, sp")
print(X.groupby("hour")[["lim_net", "own", "sp"]].mean().round(1).T.to_string())
big = d.sp.abs() > d.sp.abs().quantile(0.7)
print("big-spread days: crowd pnl/d", d.crowd_pnl[big].mean().round(0), "ours", d.our_pnl[big].mean().round(0), "| rest crowd", d.crowd_pnl[~big].mean().round(0), "ours", d.our_pnl[~big].mean().round(0))
