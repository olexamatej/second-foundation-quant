"""Step 2b: gate-known proxies for the day types where leaders gain (60 MW live)."""
import numpy as np, pandas as pd
from load import teams, hours, US
P, B = teams(); m = B.cap_mw == 60; P, B = P[m].astype(float), B[m]
H = hours(); M = H.pivot(index="day", columns="h", values="s"); M = M[M.notna().sum(axis=1) == 24]
DA = H.pivot(index="day", columns="h", values="da"); V = H.pivot(index="day", columns="h", values="vol")
Us = H.pivot(index="day", columns="h", values="us_mwh")
f = pd.DataFrame(index=B.index)
f["wd"] = pd.to_datetime(f.index).day_of_week
f["sum"] = M.sum(axis=1).reindex(f.index)
idx = pd.to_datetime(M.index)
def lag(series, k):
    s = series.copy(); s.index = (pd.to_datetime(s.index) + pd.Timedelta(days=k)).strftime("%Y-%m-%d"); return s.reindex(f.index)
f["am1"] = lag(M[list(range(12))].sum(axis=1), 1)          # D-1 00-11 UTC (known at bid)
f["full2"] = lag(M.sum(axis=1), 2)                          # D-2 full day
f["da_mean"] = DA.mean(axis=1).reindex(f.index)             # DA known at bid? (DA clears before) -- flag
f["da_d1"] = f.da_mean - lag(DA.mean(axis=1), 1)
f["vol"] = V.mean(axis=1).reindex(f.index)
f["vol_d7"] = f.vol - lag(V.mean(axis=1), 7)
f["us_net"] = Us.sum(axis=1).reindex(f.index)
f["buy"] = (B.regime == "one_sided_buy").astype(int); f["sell"] = (B.regime == "one_sided_sell").astype(int)
f["gap"] = (P["gex"] - P[US]); f["fb"] = -B.full_sell_eur.astype(float)
print("regime share by weekday"); print(pd.crosstab(f.wd, B.regime, normalize="index").round(2))
print("mean spread sum by weekday (60MW live):", f.groupby("wd")["sum"].mean().round(0).to_dict())
for c in ["am1", "full2", "da_mean", "da_d1", "vol", "vol_d7", "us_net"]:
    x = f[[c, "fb", "gap", "buy"]].dropna()
    print(f"{c:8s} n={len(x)} corr(fb)={x[c].corr(x.fb):+.2f} corr(gex-us gap)={x[c].corr(x.gap):+.2f} corr(buy)={x[c].corr(x.buy):+.2f}")
# our net side vs realised on one-sided days
o = f[B.regime != "mixed"].dropna(subset=["us_net"])
print("one-sided days: our net sign matches realised side:", (np.sign(o.us_net) == np.sign(o.fb)).mean().round(2), len(o))
print("one-sided: corr(us_net, fb)", o.us_net.corr(o.fb).round(2))
f.to_csv("out_features.csv")
