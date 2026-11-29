"""Placebo: leg (day x hour) circularly shifted by k days (5..59 step 3, 19 shifts), re-clear on summer 2026+2027 (months 4-9), k 0.02."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
import c2reclear as C
rc = C.rc
d = pd.read_parquet(Path(__file__).parent / "legs.parquet"); F = d.set_index("t")
books, nets = rc.own_books(); cf = rc.curves(); cache = []
for day, f in sorted(cf.items()):
    if day not in books or not (4 <= int(day[5:7]) <= 9) or day < "2026-05-06": continue
    cap = 180.0 if day >= rc.R180 else 60.0; sc = 1.0 if cap == 180 else 1 / 3
    for pr in json.loads(Path(f).read_text())["products"]:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
        if t not in F.index or not np.isfinite(F.loc[t].rt): continue
        pp = np.asarray(pr["price_eur_mwh"], float); S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
        live = books[day].get(t.hour, []); q_own = nets[day].get(t.hour, 0.0); rt = F.loc[t].rt
        Sb, Db = rc.strip(pp, S, D, live); q0, cp0 = rc.reclear(pp, Sb, Db, live)
        cache.append((day, t.hour, cap, sc, q_own, rt, pp, Sb, Db, live, q0 * (rt - 0.02 * (q0 - q_own) - cp0)))
mkt = lambda q: [("buy", 1200.0, q)] if q > 0 else [("sell", -500.0, -q)]
for n in C.NAMES:
    piv = d.pivot_table(index="day", columns="h", values=n).fillna(0); days = list(piv.index); pos = {x: i for i, x in enumerate(days)}
    def run(k):
        out = {}
        for day, h, cap, sc, q_own, rt, pp, Sb, Db, live, p0 in cache:
            leg = float(np.clip(q_own + sc * piv.loc[days[(pos[day] - k) % len(days)], h], -cap, cap) - q_own)
            if abs(leg) < 0.1: p = p0
            else: q, cp = rc.reclear(pp, Sb, Db, live + mkt(leg)); p = q * (rt - 0.02 * (q - q_own) - cp)
            out[day] = out.get(day, 0.0) + p - p0
        x = pd.Series(out); return x.mean(), x.mean() / x.std() * np.sqrt(len(x))
    real = run(0); pl = np.array([run(k) for k in range(5, 61, 3)])
    print(f"{n}: real {real[0]:+.0f} t{real[1]:+.2f} | placebo n{len(pl)} mean {pl[:,0].mean():+.0f} | share t>=real {(pl[:,1]>=real[1]).mean():.2f} | t p50/p90/max {np.percentile(pl[:,1],50):+.2f} {np.percentile(pl[:,1],90):+.2f} {pl[:,1].max():+.2f}", flush=True)
