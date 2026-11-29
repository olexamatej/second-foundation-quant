"""dayside2_diag part 3: leaders' unexplained side-PnL u = (L − L̂)·fb by the day's dominant driver (60 MW days).

  .venv/bin/python -I research/dayside2_diag/leaders.py > research/dayside2_diag/out_leaders.txt
"""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "data/dayside_leaders"
L = pd.read_parquet(D / "days_live.parquet")
P = pd.read_parquet(D / "pred_live.parquet")
X = L[["L", "fb", "cap", "regime", "L_us"]].join(P[["Lhat"]])
X.index = pd.to_datetime(X.index, utc=True).normalize()
X = X[(X.cap == 60) & X[["L", "Lhat", "fb"]].notna().all(axis=1)]

rows = []
for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
    x = json.load(open(f))
    comp = {k: 0.0 for k in ("wind", "solar", "load", "thermal", "residual")}
    drv = []
    for h in x["hours"]:
        c = h.get("spread_components_eur_mwh") or {}
        for k in comp:
            comp[k] += c.get(k) or 0.0
        drv.append(h.get("dominant_driver"))
    s = pd.Series(drv).value_counts()
    rows.append(dict(day=pd.Timestamp(x["day"], tz="UTC"), drv_sum=max(comp, key=lambda k: abs(comp[k])),
                     drv_hours=s.index[0] if len(s) else None, **{f"c_{k}": v / 24 for k, v in comp.items()}))
K = pd.DataFrame(rows).set_index("day")
X = X.join(K, how="left")
X["u"] = (X.L - X.Lhat) * X.fb
X["pred"] = X.Lhat * X.fb
X["tot"] = X.L * X.fb
X["us"] = X.L_us * X.fb
X["onesided"] = X.regime != "mixed"


def t(v):
    v = np.asarray(v, float)
    return v.mean() / v.std(ddof=1) * np.sqrt(len(v)) if len(v) > 2 else np.nan


print(f"60 MW days n={len(X)}: Σ L·fb {X.tot.sum()/1e3:+.0f}k, Σ L̂·fb {X.pred.sum()/1e3:+.0f}k, Σ u {X.u.sum()/1e3:+.0f}k, Σ L_us·fb {X.us.sum()/1e3:+.0f}k")
for key in ("drv_sum", "drv_hours"):
    print(f"\n== by {key} (day-sum |component| argmax)" if key == "drv_sum" else f"\n== by {key} (majority hourly dominant_driver)")
    print("driver | days | Σ u k€ | share of Σu | mean u €/d (t) | Σ pred k€ | Σ tot k€ | Σ us k€ | gap tot−us k€ | one-sided days | Σu one-sided k€")
    for g, x in X.groupby(key):
        o = x[x.onesided]
        print(f"{g:8s} | {len(x):3d} | {x.u.sum()/1e3:+6.0f} | {x.u.sum()/X.u.sum():+.2f} | {x.u.mean():+6.0f} ({t(x.u):+.2f}) | "
              f"{x.pred.sum()/1e3:+6.0f} | {x.tot.sum()/1e3:+6.0f} | {x.us.sum()/1e3:+6.0f} | {(x.tot-x.us).sum()/1e3:+6.0f} | {len(o):3d} | {o.u.sum()/1e3:+6.0f}")
# share of days by driver vs share of u
print("\nday share by drv_sum:", (X.drv_sum.value_counts(normalize=True)).round(2).to_dict())
# is u related to the wind component's direction? sign(L−L̂) vs sign(c_wind)
for k in ("wind", "solar", "load", "residual"):
    c = X[f"c_{k}"]
    print(f"corr(L−L̂, c_{k}) {np.corrcoef(X.L - X.Lhat, c)[0,1]:+.3f}; corr(u, |c_{k}|) {np.corrcoef(X.u, c.abs())[0,1]:+.3f}")
X.to_parquet(ROOT / "data/dayside2_diag/leaders_u.parquet")
