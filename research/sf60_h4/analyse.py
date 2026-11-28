"""H4 analysis on out/flow.csv: spread ~ crowd net (hourly, pooled / day-FE / daily), 20 vs 60 MW; persistence of crowd net."""
import numpy as np, pandas as pd
from pathlib import Path
d = pd.read_csv(Path(__file__).parent / "out/flow.csv")
d = d[d.has_own].dropna(subset=["spread","rp","da","crowd"])
def ols(y, x, cl):
    x = np.asarray(x, float); y = np.asarray(y, float)
    X = np.c_[np.ones_like(x), x]; b = np.linalg.lstsq(X, y, rcond=None)[0]; e = y - X @ b
    XtXi = np.linalg.inv(X.T @ X); M = np.zeros((2, 2))
    for g in np.unique(cl):
        m = cl == g; s = X[m].T @ e[m]; M += np.outer(s, s)
    se = np.sqrt(np.diag(XtXi @ M @ XtXi)); return b[1], b[1] / se[1]
d["rp_dm"] = d.rp - d.groupby("day").rp.transform("mean")
for cap, g in d.groupby("cap"):
    g = g.copy(); cl = g.day.values
    print(f"\n== cap {cap:g}: days {g.day.nunique()}  mean|crowd| {g.crowd.abs().mean():.0f} MW/h  mean crowd {g.crowd.mean():+.0f}  sd {g.crowd.std():.0f}")
    for y in ("spread", "da", "rp"):
        b, t = ols(g[y], g.crowd, cl); print(f"  pooled {y:6s} ~ crowd: {b:+.4f}/MW t {t:+.2f}")
    for y in ("spread", "da", "rp"):
        yy = g[y] - g.groupby("day")[y].transform("mean"); xx = g.crowd - g.groupby("day").crowd.transform("mean")
        b, t = ols(yy, xx, cl); print(f"  dayFE  {y:6s} ~ crowd: {b:+.4f}/MW t {t:+.2f}")
    dd = g.groupby("day")[["crowd", "spread", "da", "rp"]].mean()
    for y in ("spread", "rp"):
        b, t = ols(dd[y], dd.crowd, np.arange(len(dd))); print(f"  daily  {y:6s} ~ crowd: {b:+.4f}/MW t {t:+.2f}")
    # persistence: crowd(D, h) vs crowd(D-1, h)
    p = g.pivot(index="day", columns="hour", values="crowd")
    lag = p.shift(1)
    m = lag.notna().values
    print(f"  persistence hourly corr(crowd_D, crowd_D-1) {np.corrcoef(p.values[m], lag.values[m])[0,1]:.2f}  daily {dd.crowd.autocorr():.2f}")
    # gate-legal predictor -> spread
    pl = lag.stack().rename("crowd_lag").reset_index()
    gg = g.merge(pl, on=["day", "hour"]).dropna(subset=["crowd_lag"])
    b, t = ols(gg.spread, gg.crowd_lag, gg.day.values); print(f"  pooled spread ~ crowd_lag1: {b:+.4f}/MW t {t:+.2f}  (n days {gg.day.nunique()})")
