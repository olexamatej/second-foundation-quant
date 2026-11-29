"""EQF day side on one-sided days (all 24 spreads same sign => implied_avg_mw = pnl/sum(s) is their spread-weighted mean
position). Is it predictable from gate-legal day features? Also: does their day side earn beyond our book's side?
  .venv/bin/python -I research/opp180_els/daysign.py > research/opp180_els/out_daysign.txt
"""
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; D = ROOT / "data/opp180_els"
EQF = "Els Quantre Fantàstics"
T = pd.read_parquet(D / "teams.parquet"); F = pd.read_parquet(D / "feat.parquet")
e = T[(T.team == EQF) & (T.cap == 180)].set_index("day").drop(columns=["us"])
f = F.groupby("day").agg(us=("q_us", "mean"), dev=("dev", "mean"), z=("z", "first"), mom7=("mom7", "first"), m7=("m7", "first"),
                         m28=("m28", "first"), dad=("da1_dev", "first"), wind=("wind_lvl", "first"), y2=("y2", "first"),
                         sol=("solar", "mean"), load=("load", "mean"))
one = e[e.regime.isin(["one_sided_buy", "one_sided_sell"])].join(f, how="inner")
one["side"] = np.sign(one.mw)
print(f"one-sided r3 days: {len(one)}; EQF mean implied MW {one.mw.mean():.0f}, long share {np.mean(one.side>0):.2f}")
print("EQF mean MW on buy-regime days", round(one[one.regime == 'one_sided_buy'].mw.mean()), " sell-regime", round(one[one.regime == 'one_sided_sell'].mw.mean()))
print("\ncorr(EQF implied MW, gate feature) on one-sided days (n, corr, t):")
for c in ["us", "dev", "z", "mom7", "m7", "m28", "dad", "wind", "y2", "sol", "load"]:
    x = one[[c, "mw"]].dropna(); r = x[c].corr(x.mw); print(f"  {c:5s} n={len(x)} corr {r:+.2f} t {r*np.sqrt((len(x)-2)/(1-r*r)):+.1f}")
X = one[["us", "dev", "z", "m7", "dad", "wind", "load"]].fillna(0).assign(c=1.0).values; y = one.mw.values
b, *_ = np.linalg.lstsq(X, y, rcond=None); r2 = 1 - ((y - X @ b) ** 2).sum() / ((y - y.mean()) ** 2).sum()
# leave-one-out R2
pred = np.array([X[i] @ np.linalg.lstsq(np.delete(X, i, 0), np.delete(y, i), rcond=None)[0] for i in range(len(y))])
print(f"\nmultivariate R2 {r2:.2f}, LOO R2 {1-((y-pred)**2).sum()/((y-y.mean())**2).sum():.2f}, LOO sign hit {np.mean(np.sign(pred)==np.sign(y)):.2f}"
      f" (base rate {max(np.mean(y>0),np.mean(y<0)):.2f})")
print("\nby period: EQF mean implied MW on one-sided days (long share)")
for lo, hi in [("2026-11", "2027-02-31"), ("2027-03", "2027-04-31"), ("2027-05", "2027-06-31")]:
    x = one[(one.index >= lo) & (one.index <= hi)]
    print(f"  {lo}..{hi[:7]} n={len(x)} mean MW {x.mw.mean():+.0f} long {np.mean(x.side>0):.2f}  our mean MW {x.us.mean():+.1f}")
