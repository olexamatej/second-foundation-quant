"""H4: hourly crowd net flow from released live DA curves (attribution-free) vs realised spread, 20 vs 60 MW.
Crowd net = sum of decoded team steps (limit + market sells + merged buys, excl. ambig) minus our own fill
(data/orders_decode/pnl.jsonl). Hidden buys at 1200 are missed (merge with load). Output: out/flow.csv.
  .venv/bin/python -I research/sf60_h4/crowd_flow.py
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/orders_decode"))
import decode  # noqa

own = decode._our_log()
rows = []
for cp in sorted((ROOT / "data/orders_decode/curves").glob("curves_*.json")):
    day = cp.stem.split("_")[1]
    tp = ROOT / f"data/orders_decode/teams/teams_{day}.json"
    if not tp.exists():
        continue
    tj = json.loads(tp.read_text())
    cap = float(tj["cap_mw"])
    orders, hrs = decode.extract_day(json.loads(cp.read_text())["products"], cap)
    h = orders.assign(s=np.where(orders.side == "buy", 1, -1) * orders.fill_mw)
    h = h[h.kind != "ambig"]
    agg = h.groupby("hour").s.sum().reindex(range(24), fill_value=0.0)
    mkt = h[h.kind == "market"].groupby("hour").s.sum().reindex(range(24), fill_value=0.0)
    q = np.zeros(24)
    for o in (own.get(day, {}) or {}).get("hours", []) or []:
        q[int(o["hour"])] += float(o.get("filled") or 0) * (1 if o["side"] == "buy" else -1)
    th = pd.DataFrame(tj["hours"]).sort_values("hour_utc")
    for hh in range(24):
        r = th.iloc[hh]
        rows.append(dict(day=day, hour=hh, cap=cap, net=agg[hh], mkt_sell=mkt[hh], ours=q[hh],
                         crowd=agg[hh] - q[hh], da=r.day_ahead_price_eur_mwh, rp=r.realised_price_eur_mwh,
                         spread=r.spread_eur_mwh, has_own=day in own))
out = ROOT / "research/sf60_h4/out"; out.mkdir(exist_ok=True)
pd.DataFrame(rows).to_csv(out / "flow.csv", index=False)
print(len(rows))
