"""S8 placebo: leg circularly shifted by k days (k = 5..60) within the R2+R3 series, re-clear on summer 2026+2027, k 0.02."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
import reclear as M
rc = M.rc
d = pd.concat([M.load("/tmp/sfk/full_r2.csv"), M.load("/tmp/sfk/full_r3.csv")], ignore_index=True).sort_values("t").reset_index(drop=True)
L, _ = M.legs(d); d["S8"] = L["S8"]; d["rt"] = d.da + d.s
piv = d.pivot_table(index="day", columns="h", values="S8").fillna(0)
books, nets = rc.own_books(); cf = rc.curves()
F = d.set_index("t")
cache = []
for day, f in sorted(cf.items()):
    m = int(day[5:7])
    if day not in books or not (4 <= m <= 9) or day < "2026-05-06":
        continue
    cap = 180.0 if day >= rc.R180 else 60.0; sc = 1.0 if cap == 180 else 1 / 3
    for pr in json.loads(Path(f).read_text())["products"]:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
        if t not in F.index or not np.isfinite(F.loc[t].rt):
            continue
        pp = np.asarray(pr["price_eur_mwh"], float); S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
        live = books[day].get(t.hour, []); q_own = nets[day].get(t.hour, 0.0)
        Sb, Db = rc.strip(pp, S, D, live); q0, cp0 = rc.reclear(pp, Sb, Db, live)
        cache.append((day, t.hour, cap, sc, q_own, F.loc[t].rt, pp, Sb, Db, live, q0 * (F.loc[t].rt - 0.02 * (q0 - q_own) - cp0)))
mkt = lambda q: [("buy", 1200.0, q)] if q > 0 else [("sell", -500.0, -q)]
days = list(piv.index); pos = {x: i for i, x in enumerate(days)}
def run(k):
    out = {}
    for day, h, cap, sc, q_own, rt, pp, Sb, Db, live, p0 in cache:
        src = days[(pos[day] - k) % len(days)]
        leg = float(np.clip(q_own + sc * piv.loc[src, h], -cap, cap) - q_own)
        if abs(leg) < 0.1:
            p = p0
        else:
            q, cp = rc.reclear(pp, Sb, Db, live + mkt(leg)); p = q * (rt - 0.02 * (q - q_own) - cp)
        out[day] = out.get(day, 0.0) + p - p0
    x = pd.Series(out); return x.mean(), x.mean() / x.std() * np.sqrt(len(x))
real = run(0); print("real k=0: mean %+.0f t %+.2f" % real)
pl = np.array([run(k) for k in range(5, 61, 3)])
print("placebo n %d: mean of means %+.0f, sd %.0f; share of placebo t >= real t: %.2f; placebo t pctl 50/90/max %.2f %.2f %.2f"
      % (len(pl), pl[:, 0].mean(), pl[:, 0].std(), (pl[:, 1] >= real[1]).mean(), *np.percentile(pl[:, 1], [50, 90, 100])))
