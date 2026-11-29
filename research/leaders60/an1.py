"""Step 1: per-team stats over 60 MW days, vs 20 MW phase."""
import numpy as np, pandas as pd
from load import teams, US
P, B = teams()
fs = B.full_sell_eur.astype(float)
def stats(m):
    p, b = P[m], B[m]; f = fs[m]
    rows = []
    for t in p.columns:
        x = p[t].astype(float)
        exact = ((x - f).abs() < 1) | ((x + f).abs() < 1)
        one = b.regime != "mixed"
        n = len(x); h = n // 2
        rows.append(dict(team=t[:14], tot=x.sum()/1e3, mean=x.mean()/1e3, hit=(x > 0).mean(),
            c_fs=x.corr(f), c_hb=x.corr(b.hourly_bias_eur.astype(float)), c_us=x.corr(p[US].astype(float)),
            c_or=x.corr(b.oracle_eur.astype(float)), exact=exact.mean(), sell_x=((x-f).abs()<1).mean(),
            one=x[one].mean()/1e3, mix=x[~one].mean()/1e3, h1=x.iloc[:h].mean()/1e3, h2=x.iloc[h:].mean()/1e3,
            capt=x.sum()/b.oracle_eur.astype(float).sum()))
    return pd.DataFrame(rows).set_index("team")
m60 = B.cap_mw == 60; m20 = B.cap_mw == 20
print("60MW days", m60.sum(), B.index[m60][0], B.index[m60][-1], "| 20MW", m20.sum())
S60, S20 = stats(m60), stats(m20)
S60["d20x3"] = S20["mean"] * 3
S60["impr"] = S60["mean"] - S60["d20x3"]
S60["exact20"] = S20["exact"]
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
print(S60.sort_values("tot", ascending=False).round(2))
b = B[m60]
print("benchmarks/day k: full_sell", fs[m60].mean()/1e3, "|fs|", fs[m60].abs().mean()/1e3, "hb", b.hourly_bias_eur.astype(float).mean()/1e3, "oracle", b.oracle_eur.astype(float).mean()/1e3)
print(b.regime.value_counts())
