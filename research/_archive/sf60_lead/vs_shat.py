"""Decoded leader hourly sign vs realised spread, our Ŝ (runs/live/v2rb_shat.jsonl), lag-1 same-hour spread, D-1 morning mean."""
import json, glob, numpy as np, pandas as pd
sh = {}
for l in open("runs/live/v2rb_shat.jsonl"):
    x = json.loads(l); sh[x["delivery_utc"][:13]] = x["s_hat"]
S = {}
for f in sorted(glob.glob("data/orders_decode/teams/teams_2025-*.json")):
    j = json.load(open(f)); S[j["day"]] = np.array([h["spread_eur_mwh"] for h in j["hours"]])
Q = pd.read_csv("research/sf60_lead/out_decoded_q.csv")
import datetime as dt
out = []
for tm, g in Q.groupby("team"):
    a = {k: [] for k in ["hit", "agree_shat", "agree_lag1", "agree_am", "n_shat"]}
    for _, r in g.iterrows():
        q = r.filter(like="h").values.astype(float); s = S[r.day]
        p = (dt.date.fromisoformat(r.day) - dt.timedelta(days=1)).isoformat()
        m = q != 0
        a["hit"] += list((np.sign(q) == np.sign(s))[m])
        if p in S:
            a["agree_lag1"] += list((np.sign(q) == np.sign(S[p]))[m]); a["agree_am"] += list((np.sign(q) == np.sign(S[p][:11].mean()))[m])
        z = np.array([sh.get(f"{r.day}T{h:02d}", np.nan) for h in range(24)])
        k = m & ~np.isnan(z); a["agree_shat"] += list((np.sign(q) == np.sign(z))[k])
    out.append(dict(team=tm, days=len(g), hit=np.mean(a["hit"]), agree_our_shat=np.mean(a["agree_shat"]) if a["agree_shat"] else np.nan, n_shat=len(a["agree_shat"]), agree_lag1_samehour=np.mean(a["agree_lag1"]), agree_Dm1_morning=np.mean(a["agree_am"])))
print(pd.DataFrame(out).round(2).to_string(index=False))
