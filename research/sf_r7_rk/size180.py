"""sf_r7_rk (c): the concrete variance lever at 180 MW. Live ladder size q = min(cap, |S|/(2*0.0195)) is below cap
for |S| < 7 at cap 180. Sign-only full cap (what the leaders do) adds MW in weak hours. Proxy = q*spread on the 60 MW
live window (Ŝ s_final, realised spread; hours 06-23 as live), no DA re-clear / own impact. Then rank sim with that delta.
"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
R = Path(__file__).resolve().parent
sys.argv = [sys.argv[0]]
s = pd.read_parquet(R.parent / "sf_r5_nh/out/shat_full.parquet")
s["hour"] = pd.to_datetime(s.delivery_utc).dt.hour
s = s[(s.day >= "2025-07-31") & (s.hour >= 6) & s.spread.notna() & s.s_final.notna()]
S, sp = s.s_final.to_numpy(), s.spread.to_numpy()
out = open(R / "out/size180.txt", "w")
def P(*a):
    t = " ".join(map(str, a)); print(t); out.write(t + "\n")
for cap in (60, 180):
    lad = np.sign(S) * np.minimum(cap, np.abs(S) / (2 * 0.0195))
    full = np.sign(S) * cap
    g = pd.DataFrame({"day": s.day, "lad": lad * sp, "full": full * sp, "absS": np.abs(S)})
    dd = g.groupby("day")[["lad", "full"]].sum()
    dl = dd.full - dd.lad
    w = g[g.absS < 7]
    P(f"cap {cap}: days {len(dd)}  share hours below cap {np.mean(np.abs(lad) < cap - 1e-6):.2f}")
    P(f"  ladder  mean {dd.lad.mean():+8.0f} sd {dd.lad.std():8.0f}")
    P(f"  full    mean {dd.full.mean():+8.0f} sd {dd.full.std():8.0f}  Δ {dl.mean():+7.0f} €/d t {dl.mean()/(dl.std()/np.sqrt(len(dl))):+.2f}  sd ratio {dd.full.std()/dd.lad.std():.2f}  corr(lad,full) {dd.lad.corr(dd.full):+.2f}")
    P(f"  edge sign(S)*spread in |S|<7 hours: {(np.sign(w.absS*0+1)*np.sign(S[np.abs(S)<7])*sp[np.abs(S)<7]).mean():+.2f} €/MWh (n {len(w)})")
out.close()
