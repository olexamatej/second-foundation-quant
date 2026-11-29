"""Per-team PnL per MW per day in the 60 MW phase from /api/teams/day snapshots (audit60/data/td_*.json)."""
import json, glob, sys
from collections import defaultdict
import numpy as np
P = defaultdict(dict); meta = {}
for f in sorted(glob.glob(sys.argv[1] + "/td_*.json")):
    d = json.load(open(f))
    if not d.get("complete"): continue
    meta[d["day"]] = d
    for t in d["teams"]: P[t["team_name"]][d["day"]] = t["pnl_eur"]
    P["bahnaci.cz"][d["day"]] = d["our_team"]["pnl_eur"]
days = sorted(meta)
names = sorted(P, key=lambda n: -sum(P[n].values()))
print("days", len(days), days[0], days[-1])
print(f"{'team':24s} {'sum60':>9s} {'EUR/MW/d':>8s} {'se':>5s} {'last14':>7s} {'od0805':>8s}")
for n in names[:12]:
    v = np.array([P[n].get(x, 0.0) for x in days])
    l14 = v[-14:].mean() / 60
    od = sum(P[n].get(x, 0) for x in days if x >= "2025-08-05")
    print(f"{n[:24]:24s} {v.sum():9.0f} {v.mean()/60:8.1f} {v.std(ddof=1)/60/np.sqrt(len(v)):5.0f} {l14:7.1f} {od:8.0f}")
us = np.array([P["bahnaci.cz"][x] for x in days])
for n in ("aLLMighty aLLMonds", "Els Quantre Fantàstics", "gex", "Mixstars"):
    v = np.array([P[n].get(x, 0.0) for x in days]); dd = us - v
    print(f"us-{n[:10]:10s} mean {dd.mean():8.0f}/d  se {dd.std(ddof=1)/np.sqrt(len(dd)):6.0f}  corr {np.corrcoef(us, v)[0,1]:.2f}")
# clusters on our days
o = [meta[x]["our_team"] for x in days]
print("our fill% mean", np.mean([x["fill_pct"] for x in o]), "buy/sell/flat h", sum(x["buy_hours"] for x in o), sum(x["sell_hours"] for x in o), sum(x["flat_hours"] for x in o))
rank = [n for n in names]
tot = {n: sum(P[n].get(x, 0) for x in days) for n in names}
srt = sorted(tot, key=lambda n: -tot[n])
print("our 60MW rank", srt.index("bahnaci.cz") + 1, "of", len(srt), "sum", round(tot["bahnaci.cz"]), "EUR/MW/d", round(tot["bahnaci.cz"]/len(days)/60, 1), "median team", round(np.median(list(tot.values()))/len(days)/60, 1))
print("Mixstars", round(tot.get("Mixstars", 0)/len(days)/60, 1))
nb = sum(1 for x in o if x["net_mwh"] > 0); print("days net buy", nb, "net sell", sum(1 for x in o if x["net_mwh"] < 0))
