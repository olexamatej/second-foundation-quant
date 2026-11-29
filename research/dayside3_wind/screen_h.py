"""dayside3_wind hourly screen: spread_h ~ Ŝ_h + x_h by era (hours 06..23), HAC-by-day (cluster) t.
Features: hourly gate residual load RL11 (load - wind - solar, GW), renewable share (W+S)/L, wind level W11,
wind dispersion, wind revision, and the day-level ren_share_mid / rl_min broadcast to hours. Also the same on
ex-ante windy days and splits by year/half to check stability.

  .venv/bin/python -I research/dayside3_wind/screen_h.py > research/dayside3_wind/out_screen_h.txt
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
X = pd.read_parquet(ROOT / "data/dayside3_wind/hours.parquet")
d = pd.read_parquet(ROOT / "data/dayside3_wind/days.parquet")
X = X[X.index.hour >= 6].copy()
day = X.index.floor("D")
for c in ("ren_share_mid", "rl_min", "ws_mid", "wsd_h", "wskill", "ew_d1late", "W11", "L11", "S11"):
    X[f"D_{c}"] = day.map(d[c]).to_numpy()
X["ren_h"] = (X.W11 + X.S11) / X.L11
X["era"] = np.where(X.index < "2025-01-01", "hist", np.where(X.index < "2025-07-31", "live20", "live60"))
X = X.dropna(subset=["spread", "shat"])


def cl_t(y, Xm, g):
    Xm = np.column_stack([np.ones(len(y))] + Xm)
    b, *_ = np.linalg.lstsq(Xm, y, rcond=None)
    r = y - Xm @ b
    XtXi = np.linalg.pinv(Xm.T @ Xm)
    S = np.zeros((Xm.shape[1],) * 2)
    for _, idx in pd.Series(np.arange(len(y))).groupby(g):
        u = (Xm[idx.to_numpy()] * r[idx.to_numpy(), None]).sum(0)
        S += np.outer(u, u)
    V = XtXi @ S @ XtXi
    return b, b / np.sqrt(np.diag(V))


FE = ["RL11", "ren_h", "W11", "wdisp", "wrev", "D_ren_share_mid", "D_rl_min", "D_ws_mid", "D_wsd_h", "D_wskill", "D_ew_d1late"]
for nm, sel in (("all", lambda s: s), ("windy ex-ante (D W11/L11 > hist median)", None)):
    print(f"\n=== {nm}: spread ~ shat + z(x), coefficient per 1 sd (EUR/MWh), cluster-by-day t")
    print("x | " + " | ".join(["hist", "live20", "live60", "live60 H1", "live60 H2"]))
    for f in FE:
        row = []
        for e in ("hist", "live20", "live60", "h1", "h2"):
            if e in ("h1", "h2"):
                s = X[X.era == "live60"]
                mid = s.index.floor("D").unique()[len(s.index.floor("D").unique()) // 2]
                s = s[s.index < mid] if e == "h1" else s[s.index >= mid]
            else:
                s = X[X.era == e]
            if sel is None:
                thr = (X.D_W11 / X.D_L11)[X.era == "hist"].median()
                s = s[(s.D_W11 / s.D_L11) > thr]
            s = s.dropna(subset=[f])
            z = ((s[f] - s[f].mean()) / s[f].std()).to_numpy()
            b, t = cl_t(s.spread.to_numpy(), [s.shat.to_numpy(), z], s.index.floor("D"))
            row.append(f"{b[-1]:+5.2f} ({t[-1]:+4.1f})")
        print(f"{f:16s} | " + " | ".join(row))
# per-year stability of D_ren_share_mid and D_rl_min
print("\n=== by year: spread ~ shat + z(D_ren_share_mid) / z(D_rl_min) (z with full-sample sd)")
for f in ("D_ren_share_mid", "D_rl_min", "RL11"):
    sd = X[f].std(); mu = X[f].mean()
    out = []
    for y, s in X.groupby(X.index.year):
        s = s.dropna(subset=[f])
        b, t = cl_t(s.spread.to_numpy(), [s.shat.to_numpy(), ((s[f] - mu) / sd).to_numpy()], s.index.floor("D"))
        out.append(f"{y}: {b[-1]:+.2f} ({t[-1]:+.1f})")
    print(f, " | ".join(out))
