"""Pre-registered gate-legal regime flags for day D (state from realised days <= D-2). Writes /tmp/sell_regime/flags.parquet.
  S1 nsell3>=1   sell flag if any one-sided sell day in D-4..D-2;      buy mirror nbuy3>=1
  S2 nsell7>=3   sell flag if >=3 sell days in D-8..D-2;               buy mirror nbuy7>=3
  S3 ms7<0       sell flag if trailing 7-day mean spread (D-8..D-2)<0;  buy mirror ms7>0
  S4 HMM         3-state Gaussian HMM on daily r (one-sidedness), refit every 30 days on all days <= D-2 (min 180),
                 P(state at D) = filtered(D-2) @ A^2; registered: sell flag if P(lowest-mean state) > 0.5 (never fires);
                 amended before PnL scoring: standardised (p_sell - p_buy) > +1 sd -> sell flag, < -1 sd -> buy flag.
  .venv/bin/python -I research/sell_regime/flags.py > research/sell_regime/out_flags.txt
"""
import sys; sys.path.insert(0, "/home/dev/projects/personal/second-foundation-quant/research/sell_regime")
import numpy as np, pandas as pd
import common as C


def fit_hmm(x, K=3, it=60, seed=0):
    x = x[np.isfinite(x)]
    mu = np.quantile(x, np.linspace(0.15, 0.85, K)); sd = np.full(K, x.std()); A = np.full((K, K), 0.1 / (K - 1))
    np.fill_diagonal(A, 0.9); pi = np.full(K, 1 / K)
    for _ in range(it):
        B = np.exp(-0.5 * ((x[:, None] - mu) / sd) ** 2) / sd + 1e-300
        T = len(x); al = np.zeros((T, K)); c = np.zeros(T)
        al[0] = pi * B[0]; c[0] = al[0].sum(); al[0] /= c[0]
        for t in range(1, T):
            al[t] = (al[t - 1] @ A) * B[t]; c[t] = al[t].sum(); al[t] /= c[t]
        be = np.ones((T, K))
        for t in range(T - 2, -1, -1):
            be[t] = (A @ (B[t + 1] * be[t + 1])) / c[t + 1]
        g = al * be; g /= g.sum(1, keepdims=True)
        xi = np.zeros((K, K))
        for t in range(T - 1):
            z = al[t][:, None] * A * (B[t + 1] * be[t + 1])[None, :]; xi += z / z.sum()
        A = xi / xi.sum(1, keepdims=True); pi = g[0]
        mu = (g * x[:, None]).sum(0) / g.sum(0); sd = np.sqrt((g * (x[:, None] - mu) ** 2).sum(0) / g.sum(0)) + 1e-3
    o = np.argsort(mu)
    return mu[o], sd[o], A[np.ix_(o, o)]


def hmm_pred(r):
    """r: daily series (NaN for missing). Returns P(sell state), P(buy state) for each day D using r up to D-2."""
    idx = r.index; ps, pb = pd.Series(np.nan, idx), pd.Series(np.nan, idx)
    model, last_fit = None, None
    alpha = None
    for i, d in enumerate(idx):
        if i < 2:
            continue
        hist = r.iloc[:i - 1]                       # days <= D-2
        if hist.notna().sum() < 180:
            continue
        if model is None or (d - last_fit).days >= 30:
            model = fit_hmm(hist.to_numpy()); last_fit = d
            mu, sd, A = model
            # filter from scratch over hist (cheap enough at monthly refits)
            a = np.full(3, 1 / 3)
            for v in hist.to_numpy():
                a = a @ A
                if np.isfinite(v):
                    a = a * np.exp(-0.5 * ((v - mu) / sd) ** 2) / sd; a /= a.sum()
            alpha, upto = a, i - 1
        else:
            mu, sd, A = model
            while upto < i - 1:                      # add day upto (= new D-2)
                v = r.iloc[upto]; alpha = alpha @ A
                if np.isfinite(v):
                    alpha = alpha * np.exp(-0.5 * ((v - mu) / sd) ** 2) / sd; alpha /= alpha.sum()
                upto += 1
        p = alpha @ A @ A
        ps.iloc[i], pb.iloc[i] = p[0], p[-1]
    return ps, pb


m = C.hourly(); D = C.daily(m); F = C.features(D)
ps, pb = hmm_pred(D.r)
G = pd.DataFrame(index=D.index)
G["S1_sell"], G["S1_buy"] = F.nsell3 >= 1, F.nbuy3 >= 1
G["S2_sell"], G["S2_buy"] = F.nsell7 >= 3, F.nbuy7 >= 3
G["S3_sell"], G["S3_buy"] = F.ms7 < 0, F.ms7 > 0
G["S4raw_sell"], G["S4raw_buy"] = ps > 0.5, pb > 0.5   # as registered: never fires (max p_sell 0.37), see README
# Amendment (fixed before any PnL was scored): standardised HMM tilt dev = (p_sell - p_buy) minus its expanding mean,
# divided by its expanding sd, both over days < D (p for day D-1 already uses only data <= D-3); flag at |dev| > 1.
dd = ps - pb; mu_, sd_ = dd.expanding(60).mean().shift(1), dd.expanding(60).std().shift(1)
dev = (dd - mu_) / sd_
G["S4_sell"], G["S4_buy"] = dev > 1, dev < -1
G["p_sell"], G["p_buy"] = ps, pb
G["sell"], G["buy"], G["r"] = D.sell, D.buy, D.r
G.to_parquet(C.TMP / "flags.parquet")
X = G[G.sell.notna()].copy(); X["era"] = [C.era(d) for d in X.index]
X["H"] = np.where(X.index < "2026-11-23", "HIST", "R3")
print("flag rate and sell/buy rate when flagged (precision) vs base, by HIST/R3 and era")
for s in ("S1", "S2", "S3", "S4"):
    for grp in ("H", "era"):
        for g, x in X.groupby(grp):
            fs, fb = x[f"{s}_sell"], x[f"{s}_buy"]
            print(f"{s} {g:20s} n{len(x):4d} sellflag {fs.mean():.2f} P(sell|flag) {x.sell[fs].mean():.2f} vs {x.sell.mean():.2f}"
                  f" | buyflag {fb.mean():.2f} P(buy|flag) {x.buy[fb].mean():.2f} vs {x.buy.mean():.2f}")
    print()
print("HMM corr(p_sell, sell):", X.groupby("H").apply(lambda x: round(x.p_sell.corr(x.sell), 3)).to_dict(),
      " corr(p_buy, buy):", X.groupby("H").apply(lambda x: round(x.p_buy.corr(x.buy), 3)).to_dict())
