"""Q1: are one-sided sell days clustered? Per era: base rate, conditional rates on gate-legal (D-2) states, label and
spread autocorrelation, month seasonality, after spikes / windy weeks. Read-only.
  .venv/bin/python -I research/sell_regime/diag.py > research/sell_regime/out_diag.txt
"""
import numpy as np, pandas as pd
import sys; sys.path.insert(0, "/home/dev/projects/personal/second-foundation-quant/research/sell_regime")
import common as C

m = C.hourly(rebuild=True)
D = C.daily(m); F = C.features(D)
X = D.join(F)
X = X[X.lab.notna()].copy(); X["era"] = [C.era(d) for d in X.index]
X["mon"] = X.index.month
print(f"days with 24 h labels: {len(X)}, {X.index.min().date()}..{X.index.max().date()}")
ERAS = ["arch23", "arch24", "r1", "r2", "r3 ..04-04", "r3 04-05..06-30", "r3 OOS 07-01..07-30", "r3 fresh 07-31.."]
G = {"HIST": X[X.index < "2026-11-23"], "R3": X[X.index >= "2026-11-23"]}
for e in ERAS:
    G[e] = X[X.era == e]


def lift(x, cond):
    a = x[cond(x)]
    return f"{a.sell.mean():.2f} (n{len(a):3d})" if len(a) else "  -  "


print("\n== sell rate | gate-legal state  (base, after sell at D-2, nsell3>=1, nsell3>=2, nsell7>=3, ms7<0, ms7<-10, "
      "buy at D-2)")
for nm, x in G.items():
    if len(x) == 0:
        continue
    print(f"{nm:20s} n{len(x):4d} base {x.sell.mean():.2f} | sellD-2 {lift(x, lambda v: v.sell_l2 == 1)} | "
          f"ns3>=1 {lift(x, lambda v: v.nsell3 >= 1)} | ns3>=2 {lift(x, lambda v: v.nsell3 >= 2)} | "
          f"ns7>=3 {lift(x, lambda v: v.nsell7 >= 3)} | ms7<0 {lift(x, lambda v: v.ms7 < 0)} | "
          f"ms7<-10 {lift(x, lambda v: v.ms7 < -10)} | buyD-2 {lift(x, lambda v: v.r_l2 >= 0.8)}")

print("\n== autocorrelation of day r (one-sidedness) and day mean spread, lags 1,2,3,7 (lag 1 is NOT gate-legal)")
for nm, x in G.items():
    if len(x) < 30:
        continue
    xd = D.loc[x.index.min():x.index.max()]
    print(f"{nm:20s} r: " + " ".join(f"L{k} {xd.r.autocorr(k):+.2f}" for k in (1, 2, 3, 7)) +
          " | ms: " + " ".join(f"L{k} {xd.ms.autocorr(k):+.2f}" for k in (1, 2, 3, 7)) +
          " | sell: " + " ".join(f"L{k} {xd.sell.autocorr(k):+.2f}" for k in (1, 2, 3, 7)))

print("\n== run lengths of consecutive sell days (observed vs iid expectation 1/(1-p))")
for nm, x in G.items():
    if len(x) < 30:
        continue
    s = D.sell.loc[x.index.min():x.index.max()].fillna(0).astype(int).values
    runs, c = [], 0
    for v in s:
        if v:
            c += 1
        elif c:
            runs.append(c); c = 0
    if c:
        runs.append(c)
    p = s.mean()
    print(f"{nm:20s} p {p:.2f} mean run {np.mean(runs) if runs else 0:.2f} vs iid {1/(1-p):.2f}, runs>=3: {sum(r>=3 for r in runs)}")

print("\n== sell rate by month and year (seasonality check; same month across years)")
X["yr"] = X.index.year
print(X.pivot_table(index="yr", columns="mon", values="sell", aggfunc="mean").round(2).to_string())
print("\n== buy rate by month and year")
print(X.pivot_table(index="yr", columns="mon", values="buy", aggfunc="mean").round(2).to_string())

print("\n== sell rate after spike at D-2 (max |spread| at D-2 in top decile of trailing 90 d) and after windy weeks "
      "(7d mean wind fc level ending D-2 in top / bottom tercile of trailing 365 d)")
X["spk"] = X.ymax_l2 > X.ymax_l2.rolling(90, min_periods=60).quantile(0.9).shift(1)
q_hi = X.wlev7.rolling(365, min_periods=120).quantile(2 / 3).shift(1)
q_lo = X.wlev7.rolling(365, min_periods=120).quantile(1 / 3).shift(1)
for nm in ["HIST", "R3"] + ERAS:
    x = X.loc[G[nm].index] if nm in G else None
    if x is None or len(x) == 0:
        continue
    print(f"{nm:20s} base {x.sell.mean():.2f} | spike {lift(x, lambda v: v.spk)} | windy7 {lift(x, lambda v: v.wlev7 > q_hi.reindex(v.index))}"
          f" | calm7 {lift(x, lambda v: v.wlev7 < q_lo.reindex(v.index))}")

print("\n== logistic-free check: corr(sell_D, state) by era (gate-legal states)")
for nm, x in G.items():
    if len(x) < 30:
        continue
    print(f"{nm:20s} " + " ".join(f"{c} {x.sell.corr(x[c]):+.2f}" for c in ("sell_l2", "nsell3", "nsell7", "nsell14", "ms7", "r7")))
X.to_parquet(C.TMP / "X.parquet")
