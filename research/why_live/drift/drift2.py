"""Supplement: full sec1 table, mean-spread decomposition, 43-day window percentiles, per-day forecast-error persistence."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from drift import load, sets, sec1, daily, lagcorr

h, l = load(); S = sets(h, l)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 20)
print(sec1(S).round(3).to_string())
beta = {"c": -1.398, "dS": -0.0195, "dW": -0.0191, "dL": 0.0212, "dT": -0.0108}
print("\nmean spread decomposition (EUR/MWh) = c + sum beta*mean(delta)")
for k, df in S.items():
    parts = {x: beta[x] * df[x].mean() for x in ["dS", "dW", "dL", "dT"]}
    print(k, {x: round(v, 2) for x, v in parts.items()}, "sum+c", round(beta["c"] + sum(parts.values()), 2), "actual", round(df.spread.mean(), 2))
# 43-day rolling windows in history: where does live sit?
dh = h.groupby("day")[["spread", "dS", "dW", "dL", "dT"]].mean()
n = l.day.nunique()
roll = dh.rolling(n).mean().dropna()
dl = l.groupby("day")[["spread", "dS", "dW", "dL", "dT"]].mean()
print(f"\n{n}-day rolling-window means in history: percentile of live value")
for c in dh.columns:
    v = dl[c].mean(); print(c, "live", round(v, 1), "hist window p5/p50/p95", np.round(roll[c].quantile([.05, .5, .95]).values, 1),
                          "pct", round((roll[c] < v).mean() * 100, 1), "max", round(roll[c].max(), 1))
# day-level persistence of forecast errors (wind) hist vs live
for k in ["hist all", "hist JF", "live JF25"]:
    d = S[k].groupby("day")[["dW", "dL", "dS"]].mean().asfreq("D")
    print(k, "day-mean delta AR1:", {c: round(lagcorr(d[c], d[c].shift(1))[0], 2) for c in d}, "sd", d.std().round(0).to_dict())
# within-day: D-1 am error vs D error (gate info) for wind
for k in ["hist all", "hist JF", "live JF25"]:
    df = S[k]; dd = daily(df)
    print(k, "corr(D mean, D-1 mean)", round(lagcorr(dd.m, dd.m.shift(1))[0], 3), "corr(D mean, D-1 am)", round(lagcorr(dd.m, dd.am.shift(1))[0], 3),
          "corr(D mean, D-2 mean)", round(lagcorr(dd.m, dd.m.shift(2))[0], 3))
# bootstrap-ish: 43-day windows AR1 distribution in history
d = dh.spread
ar = [np.corrcoef(d.values[i:i+n-1], d.values[i+1:i+n])[0, 1] for i in range(0, len(d) - n)]
dlv = dl.spread.values
print("live AR1 daily", round(np.corrcoef(dlv[:-1], dlv[1:])[0, 1], 3), "hist 43d-window AR1 p5/p50/p95", np.round(np.quantile(ar, [.05, .5, .95]), 3),
      "pct", round((np.array(ar) < np.corrcoef(dlv[:-1], dlv[1:])[0, 1]).mean() * 100, 1))
# first vs second half of live
for a, b in [("2025-01-01", "2025-01-21"), ("2025-01-22", "2025-02-12")]:
    s = dl.loc[a:b]; print(a, b, "mean spread", round(s.spread.mean(), 1), "dW", round(s.dW.mean(), 0), "dL", round(s.dL.mean(), 0))
# live residual vs DA-implied: check team impact on DA level? mean DA price live vs hist JF
for k, df in S.items():
    print(k, "mean DA", round(df.day_ahead_price_eur_mwh.mean(), 1), "mean realised", round(df.realised_price_eur_mwh.mean(), 1),
          "wind installed", round(df.wind_installed_mw.mean() if "wind_installed_mw" in df else np.nan, 0))
