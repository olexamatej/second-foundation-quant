"""Is our 60 MW drop us-specific? us minus top-3 mean, EUR/MW/day, 20 MW (Apr+) vs 60 MW, from teams?days=all.

  uv run python -I research/audit60/did.py research/audit60/data/teams.json
"""
import json
import sys

import numpy as np

d = json.load(open(sys.argv[1]))
cs = d["cumulative_series"]
days = cs["days"]
cap = {r["day"]: r["cap_mw"] for r in d["daily"]}
comp = {r["day"]: r["complete"] for r in d["daily"]}
us = np.array(cs["us"]["daily"])
riv = {r["team_name"]: np.array(r["daily"]) for r in cs["rivals"]}
top = np.mean(list(riv.values()), axis=0)
c = np.array([cap.get(x, np.nan) for x in days])
ok = np.array([bool(comp.get(x)) for x in days])
for lab, m in (("20 MW, 2025-04-01+", (c == 20) & ok & (np.array(days) >= "2025-04-01")), ("60 MW", (c == 60) & ok)):
    x = (us[m] - top[m]) / c[m]
    print(f"{lab:20s} n {m.sum():3d}  us {us[m].mean()/c[m][0]:6.1f}  top3 {top[m].mean()/c[m][0]:6.1f}  us-top3 {x.mean():+6.1f} ± {x.std(ddof=1)/np.sqrt(len(x)):.1f} EUR/MW/d")
a = (us - top) / c
m20 = (c == 20) & ok & (np.array(days) >= "2025-04-01"); m60 = (c == 60) & ok
dd = a[m60].mean() - a[m20].mean()
se = np.sqrt(a[m60].var(ddof=1) / m60.sum() + a[m20].var(ddof=1) / m20.sum())
print(f"change 60 vs 20: {dd:+.1f} ± {se:.1f} EUR/MW/d (t {dd/se:.1f}); top3 = {', '.join(riv)}")
