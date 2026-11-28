"""Task 2: refit spread = a + Σ b_tech·Δtech (+ own position) on live hours, cluster-by-day CIs; compare with history."""
import json
import numpy as np
import pandas as pd
from common import CACHE, SPREAD_PER_MW, cluster_ols, hist_hours, live_hours

L = live_hours()
# own net position per hour (our own impact sits in live realised)
own = {}
for f in sorted(CACHE.glob("data_*.json")):
    for r in json.loads(f.read_text())["own_results"]:
        own[r["delivery_start"]] = r.get("net_energy_mwh") or 0.0
L["own_mw"] = L["delivery_start"].map(own).fillna(0.0)
H = hist_hours()
H["own_mw"] = 0.0
TECH = ["d_solar", "d_wind", "d_load", "d_thermal"]


def fit(df, label, cols=TECH):
    X = np.c_[np.ones(len(df)), df[cols].to_numpy(float)]
    y = df["spread"].to_numpy(float)
    b, se = cluster_ols(X, y, df["day"].to_numpy())
    e = y - X @ b
    r2 = 1 - e.var() / y.var()
    ref = np.r_[np.nan, [SPREAD_PER_MW[c[2:]] if c[2:] in SPREAD_PER_MW else np.nan for c in cols]]
    print(f"\n[{label}] n={len(df)} h, {df.day.nunique()} d, R2 {r2:.3f}, rmse {np.sqrt((e**2).mean()):.1f}")
    for name, bi, si, ri in zip(["intercept"] + cols, b, se, ref):
        lo, hi = bi - 1.96 * si, bi + 1.96 * si
        tag = "" if not np.isfinite(ri) else (f"  hist {ri:+.4f} {'OUT' if not lo <= ri <= hi else 'in'} CI")
        print(f"  {name:10s} {bi:+.4f}  [{lo:+.4f}, {hi:+.4f}]{tag}")
    # fixed-constant model fit quality
    fixed = sum(SPREAD_PER_MW[c[2:]] * df[c] for c in TECH)
    ef = df["spread"] - fixed
    print(f"  fixed constants: mean resid {ef.mean():+.2f}, rmse {np.sqrt((ef**2).mean()):.1f}, R2 {1 - ef.var() / df.spread.var():.3f}")
    return b, se


fit(H, "HISTORY 2023-24")
fit(H[H.t.dt.month.isin([1, 2])], "HISTORY Jan-Feb")
fit(L, "LIVE all")
fit(L, "LIVE all + own position", TECH + ["own_mw"])
mid = sorted(L.day.unique())[len(L.day.unique()) // 2]
fit(L[L.day < mid], f"LIVE early (<{mid})")
fit(L[L.day >= mid], f"LIVE late (>={mid})")
# single-coefficient imbalance slope by hour block (live vs history)
for nm, df in [("HIST", H), ("LIVE", L)]:
    out = []
    for blk, hrs in [("00-06", range(0, 7)), ("07-08", range(7, 9)), ("09-15", range(9, 16)), ("16-19", range(16, 20)), ("20-23", range(20, 24))]:
        s = df[df.hour.isin(hrs)]
        X = np.c_[np.ones(len(s)), s[TECH].to_numpy(float)]
        b, se = cluster_ols(X, s.spread.to_numpy(float), s.day.to_numpy())
        out.append(f"{blk}: a {b[0]:+.1f} sol {b[1]:+.4f} wind {b[2]:+.4f} load {b[3]:+.4f}")
    print(f"\n[{nm} by hour block]\n  " + "\n  ".join(out))
print(f"\nLIVE mean Δ MW: " + ", ".join(f"{c} {L[c].mean():+.0f}" for c in TECH) + f"; own_mw mean {L.own_mw.mean():+.1f}, sd {L.own_mw.std():.1f}")
