"""Build hourly frame for summers 2026/2027: forecasts, spread, own net, D curve features and re-clear fills for dq grid."""
import json, sys, glob
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, "research/rhat_mm_verify")
import importlib.util
sp = importlib.util.spec_from_file_location("rc", "research/rhat_mm_verify/reclear.py"); rc = importlib.util.module_from_spec(sp); sp.loader.exec_module(rc)

def rd(f):
    d = pd.read_csv(f); d["t"] = pd.to_datetime(d.delivery_utc, utc=True); return d.set_index("t")
F = pd.concat([rd("/tmp/sfk/full_r2.csv"), rd("/tmp/sfk/full_r3.csv")])
L = pd.concat([rd("/tmp/sfk/load_r2.csv"), rd("/tmp/sfk/load_r3.csv")])
X = pd.DataFrame({"da": F["market.day_ahead_price_eur_mwh"], "sp": F["market.spread_eur_mwh"],
    "wind": F["forecasts.wind.da_view_mw"], "sol": F["forecasts.solar.da_view_mw"], "solr": F["forecasts.solar.realised_mw"],
    "q": F["team.net_energy_mwh"], "cap": F["capacity_phase_mw"]})
X["load"] = L["forecasts.load.da_view_mw"].reindex(X.index)
X = X[~X.index.duplicated()]
X["day"] = X.index.strftime("%Y-%m-%d"); X["h"] = X.index.hour
X["rl"] = X.load - X.wind - X.sol
cf = rc.curves()
DQ = [-1, -0.5, 0.5, 1]   # in units of u
rows = []
for day, f in sorted(cf.items()):
    if not ("2026-04-01" <= day <= "2026-09-30" or "2027-03-25" <= day <= "2027-09-30"):
        continue
    for pr in json.loads(Path(f).read_text())["products"]:
        t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
        if t not in X.index: continue
        p = np.asarray(pr["price_eur_mwh"], float); S = np.asarray(pr["cumulative_supply_mw"], float); D = np.asarray(pr["cumulative_demand_mw"], float)
        _, cp = rc.reclear(p, S, D, [])
        sv = lambda x: np.interp(x, p, S) - np.interp(x, p, D)
        E = sv(cp + 5) - sv(cp - 5)
        cap = X.at[t, "cap"]; u = cap / 6; q0 = X.at[t, "q"]
        r = dict(t=t, cp0=cp, E=E)
        for m in DQ:
            dq = float(np.clip(q0 + m * u, -cap, cap) - q0)
            o = [] if abs(dq) < .1 else [("buy", 1200.0, dq)] if dq > 0 else [("sell", -500.0, -dq)]
            fq, c = rc.reclear(p, S, D, o)
            r[f"f{m}"], r[f"c{m}"] = fq, c
        rows.append(r)
R = pd.DataFrame(rows).set_index("t")
Y = X.join(R, how="inner")
Y.to_parquet("/tmp/s_priceform.parquet"); print(Y.shape, Y.day.min(), Y.day.max()); print(Y[["da","cp0","E"]].describe().T)
