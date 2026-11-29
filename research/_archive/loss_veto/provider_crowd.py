"""Per-provider outlier features (provider i minus mean of the others, daily mean MW) worst-N vs rest,
and how the field did on our worst days (published PnL of all teams).

Usage: uv run --no-sync python research/loss_veto/provider_crowd.py <teams.json> <feat.csv> [N=10]
"""
import json, sqlite3, sys, statistics as st
import numpy as np
from scipy import stats
teams = json.load(open(sys.argv[1])); N = int(sys.argv[3]) if len(sys.argv) > 3 else 10
import csv
feat = {r["day"]: r for r in csv.DictReader(open(sys.argv[2]))}
c = sqlite3.connect("file:data/market_index/live.sqlite3?mode=ro", uri=True)
us = teams["our_team"]["team_id"]
days = sorted(feat, key=lambda d: float(feat[d]["pnl"]))
worst = set(days[:N])
F = {}
for d in days:
    o = json.loads(c.execute("select payload_json from briefs where delivery_day=? order by id desc limit 1", (d,)).fetchone()[0])["outlook"]
    for k in ("wind", "load", "solar"):
        m = [st.mean(h[f"{k}_forecaster_{i}"] for h in o) for i in range(1, 5)]
        for i in range(4):
            F.setdefault(f"{k}_p{i+1}_dev", {})[d] = m[i] - st.mean(m[:i] + m[i+1:])
print(f"Bonferroni |z|>{stats.norm.isf(0.025/len(F)):.2f} for {len(F)} feats")
for f, v in F.items():
    a = [v[d] for d in days if d in worst]; b = [v[d] for d in days if d not in worst]
    u = stats.mannwhitneyu(a, b); z = stats.norm.isf(u.pvalue/2) * np.sign(np.median(a) - np.median(b))
    print(f"{f:16s} worst_med {np.median(a):8.0f} rest_med {np.median(b):8.0f} z {z:+.2f}")
daily = {r["day"]: r for r in teams["daily"]}
print("\nfield on our worst days (teams with pnl != 0):")
for d in days[:N]:
    p = {k: v for k, v in daily[d]["published_pnl_eur"].items() if v}
    vals = sorted(p.values())
    print(d, f"us {p.get(us, 0):9.0f}  field median {st.median(vals):9.0f}  losers {sum(x < 0 for x in vals)}/{len(vals)}  best {vals[-1]:8.0f}")
allf = [st.median([v for v in daily[d]["published_pnl_eur"].values() if v]) for d in days]
ours = [float(feat[d]["pnl"]) for d in days]
print("\ncorr(us, field median) over all 60 MW days:", round(np.corrcoef(ours, allf)[0, 1], 3))
