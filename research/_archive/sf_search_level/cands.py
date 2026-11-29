"""Gate-legal Ŝ adjustments on the panel (build.py). Every adjustment for delivery day D uses only days ≤ D−2
(fully settled before the D−1 12:00 gate) for training and D's gate outlook for the predictor."""
import numpy as np, pandas as pd

P = pd.read_parquet("/tmp/sfsl/panel.parquet")
P["day"] = P.index.floor("D"); P["h"] = P.index.hour
P["res"] = P.spread - P.base


def daily(P):
    g = P.groupby("day")
    D = pd.DataFrame({"res": g.res.mean(), "n": g.res.count(), "wind": g.wind.mean(), "netload": g.netload.mean(),
                      "load": g.load.mean(), "da": g.da.mean()})
    ev = P[P.h >= 16].groupby("day")
    D["res_ev"] = ev.res.mean(); D["n_ev"] = ev.res.count()
    D["nl_ev"] = ev.netload.mean(); D["wind_ev"] = ev.wind.mean()
    nl = P.pivot_table(index="day", columns="h", values="netload")
    D["ramp"] = nl[18] - nl[14]
    D["da_lag"] = D.da.shift(1)          # DA of D−1, cleared on D−2 → known at the D−1 12:00 gate
    D["wkend"] = (D.index.dayofweek >= 5).astype(float)
    D["nl_rel"] = D.netload / D.load     # net-load share (seasonal renewables proxy)
    return D


D = daily(P)


def ridge_level(D, target, feats, window, lam=50.0, cap=15.0, minn=45, intercept=False):
    """adj[D] = clip(β·(x_D − x̄_train), ±cap); β = ridge on standardized centred predictors over days [D−window, D−2]."""
    y_all = D[target].to_numpy(); X_all = D[feats].to_numpy(float); days = D.index
    ok = np.isfinite(y_all) & np.isfinite(X_all).all(1) & (D["n" if target == "res" else "n_ev"].to_numpy() >= (24 if target == "res" else 8))
    out = np.full(len(D), np.nan)
    for i, d in enumerate(days):
        lo = d - pd.Timedelta(days=window); hi = d - pd.Timedelta(days=2)
        m = ok & (days >= lo) & (days <= hi)
        if m.sum() < minn or not np.isfinite(X_all[i]).all():
            continue
        X = X_all[m]; y = y_all[m]; mu = X.mean(0); sd = X.std(0) + 1e-9
        Z = (X - mu) / sd; yc = y - y.mean()
        b = np.linalg.solve(Z.T @ Z + lam * np.eye(len(feats)), Z.T @ yc)
        a = ((X_all[i] - mu) / sd) @ b + (y.mean() if intercept else 0.0)
        out[i] = np.clip(a, -cap, cap)
    return pd.Series(np.nan_to_num(out), index=days)


def to_hours(P, dayadj, hours=None):
    a = P.day.map(dayadj).fillna(0.0).to_numpy()
    if hours is not None:
        a = a * np.isin(P.h.to_numpy(), hours)
    return a
