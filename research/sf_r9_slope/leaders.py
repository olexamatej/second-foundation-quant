"""sf_r9_slope part 3: leaders' unexplained day side (L − L̂) and its PnL u = (L − L̂)·fb split by the day's dominant driver.

  .venv/bin/python -I research/sf_r9_slope/leaders.py > research/sf_r9_slope/out_leaders.txt
L, L̂ (walk-forward OOS ridge on gate features), fb = full_buy_eur from research/dayside_leaders (data/dayside_leaders).
Dominant driver of the day: (a) argmax |day-sum krejzac component|, (b) majority of hourly `dominant_driver`.
"""
import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DL = ROOT / "data/dayside_leaders"
COMP = ("wind", "solar", "load", "thermal", "residual")


def t(v):
    v = np.asarray(v, float)
    return v.mean() / v.std(ddof=1) * np.sqrt(len(v)) if len(v) > 2 else np.nan


L = pd.read_parquet(DL / "days_live.parquet")
P = pd.read_parquet(DL / "pred_live.parquet")
X = L[["L", "fb", "cap", "regime", "L_us"]].join(P[["Lhat"]])
X.index = pd.to_datetime(X.index, utc=True).normalize()
X = X[X[["L", "Lhat", "fb"]].notna().all(axis=1)]

rows = []
for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
    x = json.load(open(f))
    comp = {k: 0.0 for k in COMP}
    drv = []
    for h in x["hours"]:
        c = h.get("spread_components_eur_mwh") or {}
        for k in comp:
            comp[k] += c.get(k) or 0.0
        drv.append(h.get("dominant_driver"))
    s = pd.Series(drv).dropna().value_counts()
    rows.append(dict(day=pd.Timestamp(x["day"], tz="UTC"), drv_sum=max(comp, key=lambda k: abs(comp[k])),
                     drv_hours=s.index[0] if len(s) else None, **{f"c_{k}": v / 24 for k, v in comp.items()}))
K = pd.DataFrame(rows).set_index("day")
X = X.join(K, how="left")
X["r"] = X.L - X.Lhat
X["u"] = X.r * X.fb
X["pred"] = X.Lhat * X.fb
X["tot"] = X.L * X.fb
X["us"] = X.L_us * X.fb
X["onesided"] = X.regime != "mixed"

for cap in (60, 20):
    Z = X[X.cap == cap]
    print(f"\n######## {cap} MW days n={len(Z)}: Σ L·fb {Z.tot.sum()/1e3:+.0f}k, Σ L̂·fb {Z.pred.sum()/1e3:+.0f}k, "
          f"Σ u=(L−L̂)·fb {Z.u.sum()/1e3:+.0f}k, Σ L_us·fb {Z.us.sum()/1e3:+.0f}k")
    for key, lab in (("drv_sum", "argmax |day-sum component|"), ("drv_hours", "majority hourly dominant_driver")):
        print(f"\n== by {key} ({lab})")
        print("driver   | days | Σu k€ | share Σu | mean u €/d (t)  | mean L−L̂ | Σ L̂·fb k€ | Σ L_us·fb k€ | 1-sided d | Σu 1-sided k€ "
              "| corr(L−L̂, own comp)")
        for g, x in Z.groupby(key):
            o = x[x.onesided]
            cc = np.corrcoef(x.r, x[f"c_{g}"])[0, 1] if len(x) > 5 else np.nan
            print(f"{g:8s} | {len(x):4d} | {x.u.sum()/1e3:+5.0f} | {x.u.sum()/Z.u.sum():+.2f}    | {x.u.mean():+6.0f} ({t(x.u):+.2f}) "
                  f"| {x.r.mean():+.3f}   | {x.pred.sum()/1e3:+6.0f}    | {x.us.sum()/1e3:+6.0f}       | {len(o):3d}       | "
                  f"{o.u.sum()/1e3:+5.0f}         | {cc:+.2f}")
    print("\ncorr(L−L̂, component day-mean) all days: " + ", ".join(f"{k} {np.corrcoef(Z.r, Z[f'c_{k}'])[0, 1]:+.3f}" for k in COMP))
    print("corr(L_us − L̂, component): " + ", ".join(f"{k} {np.corrcoef(Z.L_us - Z.Lhat, Z[f'c_{k}'])[0, 1]:+.3f}" for k in COMP))
    print("day share by drv_sum:", Z.drv_sum.value_counts(normalize=True).round(2).to_dict())
