"""Leaders' decoded hourly net MW at 60 MW (08-02..09-03) from data/orders_decode/batch.json + team-day PnL."""
import json, glob, numpy as np, pandas as pd
L = {"aLLMighty aLLMonds": "aLLMonds", "gex": "gex", "Els Quantre Fantàstics": "Els", "fritezovane opice": "opice", "2Good2BeTrue": "2Good", "bahnaci.cz": "us"}
b = [x for x in json.load(open("data/orders_decode/batch.json")) if x["cap"] == 60 and x["team"] in L]
T = {}
for f in sorted(glob.glob("data/orders_decode/teams/teams_2025-0[89]-*.json")):
    j = json.load(open(f))
    if j.get("cap_mw") != 60: continue
    s = np.array([h["spread_eur_mwh"] for h in j["hours"]]); T[j["day"]] = (s, {t["team_name"]: t["pnl_eur"] for t in j["teams"]})
rows = []
for day, (s, pn) in T.items():
    fb = 60 * s.sum()
    for tn, ab in L.items():
        if tn not in pn: continue
        rows.append(dict(day=day, team=ab, pnl=pn[tn], ratio_fb=pn[tn] / fb, impl_net_mw=pn[tn] / s.sum() if abs(s.sum()) > 50 else np.nan))
R = pd.DataFrame(rows)
print("days", R.day.nunique())
print(R.groupby("team").agg(pnl_k=("pnl", lambda x: x.sum() / 1e3), med_ratio_fb=("ratio_fb", "median")).round(2))
st = pd.DataFrame([dict(team=L[x["team"]], status=x["status"]) for x in b]).value_counts().unstack(fill_value=0); print(st)
Q = pd.DataFrame([dict(team=L[x["team"]], day=x["day"], **{f"h{h:02d}": q for h, q in enumerate(x["q"])}) for x in b if x.get("q")])
for tm, g in Q.groupby("team"):
    q = g.filter(like="h").values
    print(f"\n{tm}: decoded days {len(g)}; full-day one-direction {np.mean([(np.all(r >= 0) or np.all(r <= 0)) for r in q]):.2f}; |q|=60 share {np.mean(np.abs(q) == 60):.2f}")
    print(" avg net MW by hour:", " ".join(f"{v:+.0f}" for v in q.mean(0)))
    for d, r in zip(g.day, q):
        if d in ("2025-08-24", "2025-08-19", "2025-08-26", "2025-08-16"): print(" ", d, "".join("B" if v > 0 else "S" if v < 0 else "." for v in r))
Q.to_csv("research/sf60_lead/out_decoded_q.csv", index=False); R.to_csv("research/sf60_lead/out_team_day.csv", index=False)
