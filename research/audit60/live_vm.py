"""Our live 20 vs 60 MW decomposition from VM logs (read-only copies): DA - D_hat bias, S_hat vs spread, fill, edge.

  uv run python -I research/audit60/live_vm.py /tmp/audit60/vm
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

vm = Path(sys.argv[1])
dh = pd.DataFrame([json.loads(l) for l in open(vm / "v2rd_dhat.jsonl")]).drop_duplicates("delivery_utc", keep="last").set_index("delivery_utc")["d_hat"]
sh = pd.DataFrame([json.loads(l) for l in open(vm / "v2rb_shat.jsonl")]).drop_duplicates("delivery_utc", keep="last").set_index("delivery_utc")["s_hat"]
rows = []
last = {}
for l in open(vm / "pnl.jsonl"):
    r = json.loads(l)
    if r.get("voided_by"):
        continue
    last[r["day"]] = r  # latest revision per day
for day, r in last.items():
    hs = pd.DataFrame(r["hours"])
    if hs.empty:
        continue
    for h, g in hs.groupby("hour"):
        side = 1 if g.side.iloc[0] == "buy" else -1
        rows.append(dict(day=day, hour=int(h), da=g.da.iloc[0], real=g.realised.iloc[0], side=side,
                         bid=g.mw.sum(), fill=g.filled.sum(), pnl=g.pnl.sum(), strategy=r["strategy"]))
H = pd.DataFrame(rows)
H["delivery_utc"] = pd.to_datetime(H.day) + pd.to_timedelta(H.hour, "h")
H["delivery_utc"] = H.delivery_utc.dt.strftime("%Y-%m-%dT%H:00:00+00:00")
H["dhat"] = H.delivery_utc.map(dh)
H["shat"] = H.delivery_utc.map(sh)
H["spread"] = H.real - H.da
H["cap"] = np.where(H.day >= "2025-07-31", 60, 20)
H = H[H.day >= "2025-04-01"]
for cap, g in H.groupby("cap"):
    d = g.groupby("day").agg(pnl=("pnl", "sum")).pnl / cap
    e = g.dropna(subset=["dhat", "shat"])
    print(f"--- {cap} MW: {g.day.nunique()} days, PnL/MW/d {d.mean():.1f} ± {d.std(ddof=1)/np.sqrt(len(d)):.1f}")
    print(f"  DA - D_hat bias {(e.da - e.dhat).mean():+.2f} (sd {(e.da-e.dhat).std():.1f}); buy hours {((e.da-e.dhat)[e.side>0]).mean():+.2f}, sell hours {((e.da-e.dhat)[e.side<0]).mean():+.2f}")
    print(f"  bid/cap {g.bid.mean()/cap:.2f}  fill/bid {g.fill.sum()/g.bid.sum():.2f}  share buy hours {(g.side>0).mean():.2f}")
    print(f"  sign hit side vs spread {(np.sign(g.spread)==g.side).mean():.3f}; corr(S_hat, spread) {e.shat.corr(e.spread):.3f}")
    print(f"  edge per filled MWh {(g.pnl.sum()/g.fill.sum()):.2f} EUR; filled-side spread  {(g.side*g.spread*g.fill).sum()/g.fill.sum():.2f}; mean spread {g.spread.mean():+.2f}")
    print(f"  strategies: {g.groupby('strategy').day.nunique().to_dict()}")

# sim_curves claim: D_hat error acts as a fill filter (filled hours have better directional spread than unfilled)
print("--- fill filter (directional spread side*spread, hours with >=1 order)")
H["dir"] = H.side * H.spread
H["filled_any"] = H.fill > 1e-6
for cap, g in H.groupby("cap"):
    a, b = g[g.filled_any].dir, g[~g.filled_any].dir
    print(f"  {cap} MW: filled {a.mean():+.2f} (n {len(a)})  unfilled {b.mean():+.2f} (n {len(b)})  diff {a.mean()-b.mean():+.2f}")
