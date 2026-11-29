"""Who improved most from 20 MW to 60 MW: EUR/MW/day in each phase, rank change, and style shifts
(share of exact full-side days, corr with hourly bias and with full-buy)."""
import pandas as pd
from load import teams
P, B = teams(); P = P.astype(float); fs = B.full_sell_eur.astype(float); hb = B.hourly_bias_eur.astype(float)
R = []
for t in P.columns:
    r = {"team": t[:16]}
    for cap in (20, 60):
        m = B.cap_mw == cap; x = P[t][m]
        r[f"eur_mw_{cap}"] = x.mean() / cap
        r[f"full_{cap}"] = (((x - fs[m]).abs() < 1) | ((x + fs[m]).abs() < 1)).mean()
        r[f"c_hb_{cap}"] = x.corr(hb[m]); r[f"c_fb_{cap}"] = x.corr(-fs[m])
    R.append(r)
R = pd.DataFrame(R).set_index("team")
R["rank20"] = R.eur_mw_20.rank(ascending=False).astype(int); R["rank60"] = R.eur_mw_60.rank(ascending=False).astype(int)
R["retain"] = R.eur_mw_60 / R.eur_mw_20
pd.set_option("display.width", 220)
print(R.sort_values("eur_mw_60", ascending=False).round(2))
