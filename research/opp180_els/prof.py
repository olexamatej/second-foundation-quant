"""Profile regression: team pnl_d = sum_k beta_k * X_dk, X_dk = sum_h f_k(d,h) * s_dh  (beta_k = MW held per unit of f_k).
Features are gate-legal (features.py). Fit per window; CV R2 over 5 contiguous folds.
  .venv/bin/python -I research/opp180_els/prof.py > research/opp180_els/out_profile.txt
"""
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; D = ROOT / "data/opp180_els"
EQF, US = "Els Quantre Fantàstics", "bahnaci.cz"
F = pd.read_parquet(D / "feat.parquet")
F["const"] = 1.0; F["night"] = (F.h < 6).astype(float); F["eve"] = F.h.between(16, 20).astype(float)
F["midday"] = F.h.between(10, 15).astype(float)
F["us"] = F.q_us / F.cap  # our book as fraction of cap (stands in for our gate S-hat; S-hat log stops 2027-04-04 locally)
F["dev10"] = F.dev / 10; F["sh10"] = F.sh14 / 10; F["m7_10"] = F.m7 / 10; F["dad10"] = F.da1_dev / 10; F["y2_10"] = F.y2 / 10
FEATS = ["const", "night", "midday", "eve", "wind_lvl", "solar_sh", "load_sh", "wind_sh", "zw", "us", "dev10", "sh10", "mom7", "dad10"]

def design(F, feats):
    G = F.dropna(subset=["y"]).copy()
    ok = G.groupby("day").y.count() == 24
    G = G[G.day.isin(ok[ok].index)]
    X = pd.DataFrame({k: (G[k].fillna(0) * G.y).groupby(G.day).sum() for k in feats})
    return X

def ols(X, y):
    b, *_ = np.linalg.lstsq(X, y, rcond=None); r = y - X @ b
    s2 = r @ r / max(len(y) - X.shape[1], 1)
    se = np.sqrt(np.diag(s2 * np.linalg.pinv(X.T @ X)))
    return b, b / se, 1 - r @ r / ((y - y.mean()) ** 2).sum()

def cvr2(X, y, k=5):
    n = len(y); idx = np.array_split(np.arange(n), k); pred = np.zeros(n)
    for te in idx:
        tr = np.setdiff1d(np.arange(n), te); b, *_ = np.linalg.lstsq(X[tr], y[tr], rcond=None); pred[te] = X[te] @ b
    return 1 - ((y - pred) ** 2).sum() / ((y - y.mean()) ** 2).sum()

if __name__ == "__main__":
    T = pd.read_parquet(D / "teams.parquet")
    W = T.pivot_table(index="day", columns="team", values="pnl"); cap = T.groupby("day").cap.first()
    X = design(F, FEATS)
    print("coefficients: MW per unit of feature (units: const/night/midday/eve = MW; wind_lvl, *_sh = MW per GW; zw = MW per z;"
          " us = MW per (our MW/cap); dev10/sh10/dad10 = MW per 10 EUR; mom7 = MW per sign)\n")
    for per, lo, hi, c in [("r2 60MW", "2025-07-31", "2026-11-22", 60), ("r3 all", "2026-11-23", "2027-12", 180),
                           ("r3 Nov-Feb", "2026-11-23", "2027-02-31", 180), ("r3 Mar-Apr", "2027-03", "2027-04-31", 180),
                           ("r3 May-Jun", "2027-05", "2027-06-31", 180)]:
        days = [d for d in X.index if lo <= d <= hi and d in W.index and cap.get(d) == c]
        for tm in (EQF, US, "Meow"):
            y = W.loc[days, tm].values; Xm = X.loc[days].values
            b, t, r2 = ols(Xm, y)
            print(f"{per:10s} {tm[:10]:10s} n={len(days):3d} R2 {r2:4.2f} CV {cvr2(Xm, y):5.2f} | " +
                  " ".join(f"{k} {bb:+.0f}({tt:+.1f})" for k, bb, tt in zip(FEATS, b, t)))
        print()
    # attribution of EQF r3 pnl by component (in-sample, full r3 fit)
    days = [d for d in X.index if d >= "2026-11-23" and d in W.index and cap.get(d) == 180]
    y = W.loc[days, EQF].values; b, t, r2 = ols(X.loc[days].values, y)
    C = X.loc[days] * b
    mo = pd.Series(days, index=days).str[:7]
    print("EQF in-sample attribution, kEUR by month (full-r3 fit)")
    A = C.groupby(mo.values).sum() / 1000; A["resid"] = (pd.Series(y, index=days) - C.sum(axis=1)).groupby(mo.values).sum() / 1000
    A["total"] = pd.Series(y, index=days).groupby(mo.values).sum() / 1000
    print(A.round(0).to_string())
