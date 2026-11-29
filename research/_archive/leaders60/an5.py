"""Gate-known daily features from live briefs (outlook at D−1 12:00 UTC) vs the realised daily side (fb = full-buy PnL)
and vs the gex−us gap. Split 20 MW / 60 MW live as two samples; anything kept must agree in sign on both."""
import sqlite3, json, numpy as np, pandas as pd
from load import teams, US
P, B = teams(); P = P.astype(float)
c = sqlite3.connect("file:../../data/market_index/live.sqlite3?mode=ro", uri=True)
rows = {}
for day, pj in c.execute("select delivery_day, payload_json from briefs order by id"):
    pl = json.loads(pj)
    if pl.get("voided_by"): continue
    o = pd.DataFrame(pl["outlook"])
    if len(o) < 24: continue
    pv = lambda k: o[[f"{k}_forecaster_{i}" for i in range(1, 5)]]
    rows[day] = dict(load=pv("load").mean(axis=1).mean(), load_disp=pv("load").std(axis=1).mean(),
                     wind=pv("wind").mean(axis=1).mean(), wind_disp=pv("wind").std(axis=1).mean(),
                     solar=pv("solar").mean(axis=1).mean(), thermal=o.thermal_announced_mw.mean())
F = pd.DataFrame(rows).T.sort_index()
F["resid"] = F.load - F.wind - F.solar - F.thermal
for k in ["load", "wind", "solar", "thermal", "resid"]:
    F[f"d_{k}"] = F[k] - F[k].shift(1)                     # vs previous delivery day's outlook
    F[f"a_{k}"] = F[k] - F[k].rolling(14, min_periods=7).mean().shift(1)   # vs trailing 14 days
F["wd_sat"] = (pd.to_datetime(F.index).day_of_week == 5).astype(float)
F = F.join(pd.DataFrame({"fb": -B.full_sell_eur.astype(float), "cap": B.cap_mw, "gap": P["gex"] - P[US], "us": P[US]}), how="inner")
out = []
for col in [x for x in F.columns if x not in ("fb", "cap", "gap", "us")]:
    r = {"feat": col}
    for cap in (20, 60):
        x = F[F.cap == cap]; r[f"fb{cap}"] = x[col].corr(x.fb); r[f"gap{cap}"] = x[col].corr(x.gap); r[f"us{cap}"] = x[col].corr(x.us)
    out.append(r)
print(pd.DataFrame(out).set_index("feat").round(2).sort_values("fb60"))
print("n", F.groupby("cap").size().to_dict())
F.to_csv("out_brief_features.csv")
