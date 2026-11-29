"""Step 2: where gex / Gaians / fritezovane opice / Els gain on us (60 MW), by day type."""
import numpy as np, pandas as pd
from load import teams, US
P, B = teams(); m = B.cap_mw == 60; P, B = P[m].astype(float), B[m]
B["wd"] = pd.to_datetime(B.index).dayofweek; B["mon"] = B.index.str[:7]
B["season"] = pd.to_datetime(B.index).month.map(lambda x: "win" if x in (11,12,1,2) else ("sum" if x in (6,7,8) else "shoulder"))
L = ["gex", "Gaians", "fritezovane opice", "Els Quantre Fantàstics"]
G = pd.DataFrame({t[:8]: P[t] - P[US] for t in L}); G["us"] = P[US]
for k in ["regime", "dominant_driver", "wd", "season", "mon"]:
    g = G.groupby(B[k]); print(f"\n== gap vs us by {k} (k€/day, n)"); print(pd.concat([g.mean()/1e3, g.size().rename("n")], axis=1).round(2))
    print("sum k€:", (g.sum()/1e3).round(0).to_dict()["gex"])
# our losses decomposed
print("\nour wrong_side_cost / underfill (k€/day) by regime"); 
print(B.groupby("regime")[["wrong_side_cost_eur","underfill_cost_eur","our_fill_pct"]].mean().round(1))
print("\nus mean on one_sided_buy/sell:", P[US].groupby(B.regime).mean().round(0).to_dict())
print("gex:", P["gex"].groupby(B.regime).mean().round(0).to_dict())
print("full_sell by regime:", B.full_sell_eur.astype(float).groupby(B.regime).mean().round(0).to_dict())
# how much of gap is explained by 'their pnl ~ a*full_sell'? implied side fraction
for t in L + [US]:
    for r in ["one_sided_buy","one_sided_sell"]:
        mm = B.regime == r
        print(t[:8], r, "pnl/|full| =", round(P[t][mm].sum()/B.full_sell_eur.astype(float)[mm].abs().sum(), 3))
