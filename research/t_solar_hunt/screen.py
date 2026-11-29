"""Fast screen of gate-legal solar signals (ideas 3-6). All trailing stats use delivery days <= D-2.

Unit PnL: q_h = -sig_h (GW -> 1 MW per GW... scaled to unit z), PnL = sum_h q_h * spread_h, per day.
Signal sign: sig = predicted solar error (GW, realised - da_view). Spread ~ -17 EUR/GW, so q = -sig sells when
we predict more solar than DA expects.
"""
import numpy as np
import pandas as pd

d = pd.read_parquet("panel.parquet")
d["se"] = (d.sa - d.sd) / 1000
d["we"] = (d.wa - d.wd) / 1000
d["le"] = (d.la - d.ld) / 1000
SP = [f"sp{i}" for i in range(4)]
days = sorted(d.day.unique())
di = {x: i for i, x in enumerate(days)}
d["di"] = d.day.map(di)
sol = d[d.h.between(6, 17)].copy()
P = sol.pivot(index="di", columns="h")


def wf_by_hour(fn, win=90, lag=2, minn=30):
    """For each day D and hour h: fn(Xtr, ytr, sdtr, x_row, sd_row) on days D-win-lag+1 .. D-lag (GW)."""
    out = pd.Series(np.nan, index=sol.index)
    for h, x in sol.groupby("h"):
        x = x.sort_values("di")
        X = x[SP].to_numpy(float) / 1000; y = x.sa.to_numpy(float) / 1000; sd = x.sd.to_numpy(float) / 1000
        di_ = x.di.to_numpy(); idx = x.index.to_numpy()
        ok = np.isfinite(X).all(1) & np.isfinite(y)
        for j, D in enumerate(di_):
            if not np.isfinite(X[j]).all() or sd[j] < 0.05:
                continue
            m = ok & (di_ <= D - lag) & (di_ > D - lag - win)
            if m.sum() < minn:
                continue
            out.loc[idx[j]] = fn(X[m], y[m], sd[m], X[j], sd[j])
    return out


def rw_noint(X, y, sd, xr, sdr):
    w = np.linalg.solve(X.T @ X + 0.05 * len(y) * (X ** 2).mean() * np.eye(4) + 1e-9 * np.eye(4), X.T @ y)
    return xr @ w - sdr


def rw_int(X, y, sd, xr, sdr):
    A = np.c_[np.ones(len(y)), X]
    R = np.eye(5) * (0.05 * len(y) * (X ** 2).mean() + 1e-9); R[0, 0] = 1e-9
    w = np.linalg.solve(A.T @ A + R, A.T @ y)
    return np.r_[1, xr] @ w - sdr


def best1(X, y, sd, xr, sdr):
    return xr[int(np.argmin(((X - y[:, None]) ** 2).mean(0)))] - sdr


def report(name, sig, hours=(8, 15)):
    x = sol.assign(sig=sig)
    x = x[x.h.between(*hours) & x.sig.notna() & x.s.notna()]
    # scale: z by trailing (whole-sample is fine for a screen of sign / IC, but use a fixed 1/GW unit)
    ic = x.sig.corr(x.se)
    ic_s = x.sig.corr(x.s)
    pnl = (-x.sig * x.s).groupby(x.day).sum()
    def st(p):
        return f"{p.mean():7.2f} t{p.mean() / p.std() * np.sqrt(len(p)):5.2f} n{len(p)}"
    era = np.where(pnl.index < "2026-11-23", "R2", "R3")
    msign = pnl.groupby(pnl.index.str[:7]).sum()
    print(f"{name:14s} IC(se) {ic:+.3f} IC(s) {ic_s:+.3f} | unit EUR/d/GW all {st(pnl)} | R2 {st(pnl[era=='R2'])} | "
          f"R3 {st(pnl[era=='R3'])} | new60 {st(pnl[-60:])} | months+ {int((msign>0).sum())}/{len(msign)}")
    return x


if __name__ == "__main__":
    import sys
    sigs = {}
    # idea 3
    for nm, fn in [("rw_noint", rw_noint), ("rw_int", rw_int), ("best1", best1)]:
        for win in (60, 120):
            s = wf_by_hour(fn, win=win)
            sigs[f"{nm}_{win}"] = s
            report(f"{nm}_{win}", s)
    pd.DataFrame(sigs).assign(day=sol.day, h=sol.h).to_parquet("sig_idea3.parquet")
