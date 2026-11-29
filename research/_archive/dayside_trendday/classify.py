"""B (gate identifiability of trend days and their direction) and C (day residual vs gate info).
.venv/bin/python -I research/dayside_trendday/classify.py > research/dayside_trendday/out_classify.txt
Writes data/dayside_trendday/pred.parquet (walk-forward p_trend, p_dir per day).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[2]
D = pd.read_parquet(ROOT / "data/dayside_trendday/daily.parquet")
D["ashm"], D["aem010"], D["awrev"], D["asrev"], D["alrev"] = D.shm.abs(), D.em010.abs(), D.wrev.abs(), D.srev.abs(), D.lrev.abs()
B1 = ["ashm", "sagree", "aem010", "awrev", "asrev", "alrev", "retout", "wkend"]
B2 = ["shm", "em010", "m010", "wrev", "srev", "lrev", "dda"]
CF = ["shm", "sagree", "em010", "m010", "wrev", "srev", "lrev", "retout", "dda", "wkend"]
hist = D[(D.src == "hist") & (D.index >= "2023-07-01") & (D.nshat == 24)].dropna(subset=B1 + B2)
live = D[(D.src == "live") & (D.index >= "2025-01-10") & (D.index <= "2026-07-16") & (D.nshat == 24)].dropna(subset=B1 + B2)
live60 = live[live.index >= "2025-07-31"]
rng = np.random.default_rng(0)


def auc_ci(y, p, n=1000):
    y, p = np.asarray(y), np.asarray(p)
    a = roc_auc_score(y, p)
    bs = []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        if len(set(y[i])) == 2:
            bs.append(roc_auc_score(y[i], p[i]))
    return a, np.percentile(bs, 2.5), np.percentile(bs, 97.5)


def fit(X, y):
    mu, sd = X.mean(0), X.std(0) + 1e-9
    m = LogisticRegression(C=1.0).fit((X - mu) / sd, y)
    return lambda Z: m.predict_proba((Z - mu) / sd)[:, 1]


def walk(df, feats, ycol, pre=None, start=120):
    """expanding monthly refit; pre = extra training frame prepended (history for live)."""
    out = pd.Series(np.nan, index=df.index)
    months = df.index.to_period("M").unique()
    for m in months:
        te = df[df.index.to_period("M") == m]
        tr = df[df.index < te.index.min()]
        if pre is not None:
            tr = pd.concat([pre, tr])
        if len(tr) < start:
            continue
        f = fit(tr[feats].to_numpy(float), tr[ycol].to_numpy())
        out[te.index] = f(te[feats].to_numpy(float))
    return out


for df in (hist, live, live60):
    df["ydir"] = (df.dir > 0).astype(int)

print(f"n hist {len(hist)}  live {len(live)}  live60 {len(live60)}")
res = {}
print("\n## B1 trend vs not (AUC, 95% CI)")
ph = walk(hist, B1, "trend")
fz = fit(hist[B1].to_numpy(float), hist.trend.to_numpy())
pl_f = pd.Series(fz(live[B1].to_numpy(float)), index=live.index)
pl_e = walk(live, B1, "trend", pre=hist)
k = ph.notna()
for lab, y, p in (("hist WF", hist.trend[k], ph[k]), ("live frozen", live.trend, pl_f), ("live expanding", live.trend, pl_e),
                  ("live60 frozen", live60.trend, pl_f[live60.index])):
    print(f"{lab:16s} AUC {auc_ci(y, p)[0]:.3f} CI [{auc_ci(y, p)[1]:.3f},{auc_ci(y, p)[2]:.3f}]  n={len(y)}")
print("single-feature AUC (trend):")
for f in B1:
    print(f"  {f:8s} hist {roc_auc_score(hist.trend, hist[f]):.3f}  live {roc_auc_score(live.trend, live[f]):.3f}  live60 {roc_auc_score(live60.trend, live60[f]):.3f}")
print("coef sign check (fit hist vs fit live, standardised):")
for name, df in (("hist", hist), ("live", live)):
    X = df[B1].to_numpy(float); X = (X - X.mean(0)) / X.std(0)
    print(" ", name, dict(zip(B1, LogisticRegression(C=1.0).fit(X, df.trend).coef_[0].round(2))))

print("\n## B2 direction sign(Σs) (AUC); 'shm' = AUC of mean Ŝ alone")
qh = walk(hist, B2, "ydir")
fz2 = fit(hist[B2].to_numpy(float), hist.ydir.to_numpy())
ql_f = pd.Series(fz2(live[B2].to_numpy(float)), index=live.index)
ql_e = walk(live, B2, "ydir", pre=hist)
k = qh.notna()
for lab, df, p in (("hist WF", hist[k], qh[k]), ("live frozen", live, ql_f), ("live expanding", live, ql_e),
                   ("live60 frozen", live60, ql_f[live60.index])):
    for sub, sel in (("all", slice(None)), ("trend", df.trend == 1)):
        y, pp, s = df.ydir[sel], p[sel], df.shm[sel]
        a, lo, hi = auc_ci(y, pp)
        print(f"{lab:16s} {sub:5s} AUC {a:.3f} [{lo:.3f},{hi:.3f}]  shm-alone {roc_auc_score(y, s):.3f}  n={len(y)}  "
              f"hit sign(p-.5) {((pp > .5).astype(int) == y).mean():.3f}")
print("single-feature AUC (direction, all days | trend days):")
for f in B2:
    print(f"  {f:6s} hist {roc_auc_score(hist.ydir, hist[f]):.3f}|{roc_auc_score(hist.ydir[hist.trend==1], hist[f][hist.trend==1]):.3f}"
          f"  live {roc_auc_score(live.ydir, live[f]):.3f}|{roc_auc_score(live.ydir[live.trend==1], live[f][live.trend==1]):.3f}"
          f"  live60 {roc_auc_score(live60.ydir, live60[f]):.3f}")

pd.DataFrame({"p_trend": pd.concat([ph, pl_f]), "p_dir": pd.concat([qh, ql_f])}).to_parquet(ROOT / "data/dayside_trendday/pred.parquet")

print("\n## C day residual r_D = mean(s - Ŝ) vs gate feature x: corr, OLS t (HAC lag 3) — all days | trend days")
def tstat(y, x, L=3):
    """OLS slope of y on standardised x, Newey-West (Bartlett, L lags) t."""
    y = np.asarray(y, float); z = np.asarray((x - x.mean()) / x.std(), float)
    X = np.column_stack([np.ones_like(z), z]); b = np.linalg.lstsq(X, y, rcond=None)[0]; u = y - X @ b
    XtXi = np.linalg.inv(X.T @ X); g = X * u[:, None]; S = g.T @ g
    for l in range(1, L + 1):
        w = 1 - l / (L + 1); G = g[l:].T @ g[:-l]; S += w * (G + G.T)
    V = XtXi @ S @ XtXi
    return b[1], b[1] / np.sqrt(V[1, 1])


rows = []
for f in CF:
    row = {"x": f}
    for name, df in (("hist", hist), ("live", live), ("live60", live60)):
        b, t = tstat(df.r, df[f]); row[f"{name}_corr"] = df.r.corr(df[f]); row[f"{name}_t"] = t; row[f"{name}_b€/sd"] = b
        tt = df[df.trend == 1]; row[f"{name}_t_trend"] = tstat(tt.r, tt[f])[1]
    row["z"] = (row["hist_t"] + row["live_t"]) / np.sqrt(2)
    row["gate"] = bool(np.sign(row["hist_t"]) == np.sign(row["live_t"]) and abs(row["z"]) >= 2.5 and min(abs(row["hist_t"]), abs(row["live_t"])) >= 1)
    rows.append(row)
C = pd.DataFrame(rows).set_index("x")
pd.set_option("display.width", 250)
print(C.round(2).to_string())

print("\n## C2 also: residual of the D-1 morning vs residual of D, hour-block view (corr em010 with mean e over block of D)")
H = pd.read_parquet(ROOT / "data/dayside_trendday/hourly.parquet")
H["e"] = H.spread - H.shat
H["day"] = H.index.floor("D")
for name, df in (("hist", hist), ("live", live)):
    hh = H[H.day.isin(df.index)]
    out = {}
    for blk, hrs in (("00-05", range(0, 6)), ("06-11", range(6, 12)), ("12-17", range(12, 18)), ("18-23", range(18, 24))):
        b = hh[hh.index.hour.isin(hrs)].groupby("day").e.mean().reindex(df.index)
        out[blk] = round(float(b.corr(df.em010)), 3)
    print(name, out)
