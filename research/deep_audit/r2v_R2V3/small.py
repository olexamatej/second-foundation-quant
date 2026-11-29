import pickle, sys
sys.path.insert(0, "research/deep_audit/r2v_R2V3")
from qmax import fills
import numpy as np, pandas as pd
recs, H = pickle.load(open("/tmp/r2v_R2V3/recs.pkl", "rb"))
F = pickle.load(open("/tmp/r2v_R2V3/fills.pkl", "rb"))
for cap in (30, 45):
    F[("base", cap, False)] = fills(recs, H.s.to_numpy(), cap)
pickle.dump(F, open("/tmp/r2v_R2V3/fills.pkl", "wb"))
s = H.s.to_numpy(); real = H.real.to_numpy(); na = H.net_act.to_numpy(); day = H.index.floor("D")
def daily(cap, K, g):
    n, pb = F[("base", cap, False)]
    return pd.Series(n * (real - K * (n - na) - g * s - pb), index=H.index).groupby(day).sum()
print("mean €/d (p5 daily) by Qmax, prop rule; rows K x gamma")
for K in (0.0075, 0.0195, 0.029):
    for g in (0.0, 0.1, 0.2, 0.31, 0.42, 0.62):
        print(f"K{K} g{g:.2f} " + " ".join(f"Q{c}:{daily(c,K,g).mean()/1e3:+5.1f}({daily(c,K,g).quantile(.05)/1e3:+4.0f})" for c in (30, 45, 60, 90, 120, 180)))
# break-even gamma vs Qmax60
for K in (0.0075, 0.0195, 0.029):
    for c in (90, 120, 180):
        gs = np.linspace(0, 0.62, 63)
        dd = [daily(c, K, g).mean() - daily(60, K, g).mean() for g in gs]
        be = next((g for g, v in zip(gs, dd) if v < 0), None)
        print(f"break-even gamma Q{c} vs Q60 at K{K}: {be}")
# what gamma would Qmax60 itself break even
for K in (0.0195,):
    gs = np.linspace(0, 0.62, 63); be = next(g for g in gs if daily(60, K, g).mean() < 0); print("Q60 total PnL breakeven gamma", be)
