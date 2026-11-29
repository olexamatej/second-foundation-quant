"""Live paired test (frictionless, our logged hourly net) of 'lagdis' overlay:
day-level q × f when sign(our daily net) != sign(am1), am1 = Σ spread D−1 00–11 UTC.
  nice -n 19 uv run python -I research/sf60_leaders/live_rule.py
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from hourly import spreads, published

S, U, DA = spreads(); P, cap = published()
am1 = S.loc[:, :11].sum(axis=1).shift(1)
ok = S.notna().all(axis=1) & U.notna().all(axis=1)
pd.set_option("display.width", 200)

def run(days, f, thr=0.0):
    base = (U.loc[days] * S.loc[days]).sum(axis=1)
    net = U.loc[days].sum(axis=1)
    dis = (np.sign(net) != np.sign(am1.loc[days])) & (am1.loc[days].abs() > thr)
    alt = base.where(~dis, base * f)
    return base, alt, dis

def stats(d):
    d = d.dropna(); n = len(d)
    t = d.mean() / (d.std(ddof=1) / np.sqrt(n)) if n > 2 else np.nan
    x = d.drop(d.abs().nlargest(5).index)
    tx = x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))
    return f"n={n} Δ={d.sum()/1e3:+.0f}k t={t:+.2f} | ex-top5 Δ={x.sum()/1e3:+.0f}k t={tx:+.2f}"

for label, sel in [("60MW", lambda d: cap.get(d) == 60), ("20MW all live", lambda d: cap.get(d) == 20),
                   ("20MW Apr-Jul", lambda d: cap.get(d) == 20 and "2025-04-01" <= d)]:
    days = [d for d in S.index[ok] if sel(d) and np.isfinite(am1.get(d, np.nan))]
    for f in (0.5, 0.0, -0.5):
        for thr in (0, 100):
            b, a, dis = run(days, f, thr)
            print(f"{label:14s} f={f:+.1f} thr={thr:3d} disdays={int(dis.sum()):3d}  base={b.sum()/1e3:.0f}k  {stats(a-b)}")
days = [d for d in S.index[ok] if cap.get(d) == 60]
b, a, dis = run(days, 0.0)
print("\n60MW disagreement days (f=0):")
print(pd.DataFrame({"am1": am1[days], "our_net": U.loc[days].sum(axis=1), "base": b, "delta": a - b})[dis].round(0).to_string())
