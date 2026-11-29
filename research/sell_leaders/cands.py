"""Pre-registered candidates (fixed before any PnL in this study was computed; see README "Pre-registration").
Each returns an hourly increment d_h (MW, + = buy) from gate-legal inputs only:
  fd_h (gate provider runs vs DA blend, EUR/MWh), day means over 06-23 of fd / wfd / sfd / wind / solar,
  y up to D-2 (y_l2, m7). Walk-forward model uses labels of days <= D-2.
"""
import numpy as np, pandas as pd

FD_THR = -5.0   # EUR/MWh, day fd (06-23 mean) flag for sell risk (~ lowest 30 % of days in every era)


def day_table(h):
    g = h[h.h.between(6, 23)].groupby("day")
    d = g.agg(fd=("fd", "mean"), wfd=("wind_fd", "mean"), sfd=("solar_fd", "mean"),
              wind=("wind_mean", "mean"), solar=("solar_mean", "mean"))
    a = h.groupby("day").agg(ybar=("y", "mean"), n=("y", "size"),
                             negm=("y", lambda s: s.clip(upper=0).abs().sum() / s.abs().sum()))
    d = d.join(a, how="outer")
    d.index = pd.to_datetime(d.index); d = d.asfreq("D")
    d["sell"] = (d.negm >= 0.9).astype(float).where(d.n == 24)
    d["y_l2"] = d.ybar.shift(2)
    d["m7"] = d.ybar.shift(2).rolling(7, min_periods=4).mean()
    d["wind"] /= 1000; d["solar"] /= 1000
    return d


def wf_sell_prob(d, min_train=365, refit=30):
    """Walk-forward logistic P(sell) on gate features; trained on days <= D-2 (labels of D-1 are not settled at the gate)."""
    X = d[["fd", "wfd", "sfd", "wind", "solar", "y_l2", "m7"]].to_numpy(float)
    y = d.sell.to_numpy(float)
    p = np.full(len(d), np.nan); pbar = np.full(len(d), np.nan)
    w = None
    for i in range(len(d)):
        if i % refit == 0 or w is None:
            tr = np.arange(len(d)) <= i - 2
            ok = tr & np.isfinite(X).all(1) & np.isfinite(y)
            if ok.sum() < min_train:
                continue
            mu, sd = X[ok].mean(0), X[ok].std(0) + 1e-9
            Z = np.c_[np.ones(ok.sum()), (X[ok] - mu) / sd]
            w = np.zeros(Z.shape[1])
            for _ in range(50):  # Newton, ridge 1.0
                q = 1 / (1 + np.exp(-Z @ w))
                g = Z.T @ (q - y[ok]) + 1.0 * np.r_[0, w[1:]]
                Hm = (Z * (q * (1 - q))[:, None]).T @ Z + np.diag(np.r_[0, np.ones(len(w) - 1)])
                w -= np.linalg.solve(Hm, g)
            base = y[ok].mean()
            assert not tr[i] and not tr[i - 1]  # D and D-1 never train
        if w is not None and np.isfinite(X[i]).all():
            p[i] = 1 / (1 + np.exp(-np.r_[1, (X[i] - mu) / sd] @ w)); pbar[i] = base
    return pd.Series(p, d.index), pd.Series(pbar, d.index)


def build(h):
    """h: hourly panel (day, h, fd). Returns DataFrame of increments aligned to h.index."""
    d = day_table(h)
    p, pbar = wf_sell_prob(d)
    key = pd.to_datetime(h.day)
    fdd = d.fd.reindex(key).to_numpy(); flag = fdd <= FD_THR
    fd = h.fd.to_numpy(float); day = h.h.between(6, 23).to_numpy()
    pr = (p - pbar).reindex(key).to_numpy()
    C = pd.DataFrame(index=h.index)
    C["U10"] = np.nan_to_num(10 * fd / 10)                                   # reference: unconditional fd follow
    C["S1"] = np.where(flag & day, -20.0, 0.0)                               # flat short 20 MW on fd-flagged days
    C["S2"] = np.where(flag, np.nan_to_num(10 * fd / 10), 0.0)               # fd follow only on fd-flagged days
    C["S3"] = np.nan_to_num(10 * np.minimum(fd, 0) / 10)                     # short-side-only fd follow
    C["S4"] = np.where(day, np.clip(np.nan_to_num(-40 * pr), -20, 20), 0.0)  # wf sell-risk tilt (symmetric)
    # POST-HOC size sensitivity (added in round 2, 2026-11-29, after seeing S4 results; not pre-registered)
    C["S4x2"] = np.where(day, np.clip(np.nan_to_num(-80 * pr), -40, 40), 0.0)
    C["S4x4"] = np.where(day, np.clip(np.nan_to_num(-160 * pr), -80, 80), 0.0)
    fl7 = d.fd.shift(7).reindex(key).to_numpy() <= FD_THR
    C["PL_S1"] = np.where(fl7 & day, -20.0, 0.0)                              # placebo: S1 flag of D-7
    return C.clip(-180, 180), p, pbar
