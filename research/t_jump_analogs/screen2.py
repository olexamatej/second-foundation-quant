"""Screen 2: (a) centred load / thermal jumps (minus the trailing realised jump, lag >= 2 d), (b) walk-forward per-provider
wind-jump weights (fit on days <= D-2), gross unit PnL by block and partial vs live z."""
import numpy as np, pandas as pd

P = pd.read_parquet("/tmp/tja/panel.parquet"); P["net"] = P.net.fillna(0.0)
S = pd.read_parquet("/tmp/tja/signals.parquet")
days = sorted(P.day.unique()); idx = pd.Index(days)
H0 = P[P.h == 0].set_index("day"); H23 = P[P.h == 23].set_index("day")
prev = pd.Series([None] + days[:-1], index=days)


def real_jump(col):
    return pd.Series(H0[col].reindex(idx).values - H23[col].reindex(prev.values).values, index=idx)


def centred(raw, real_col, n=28):
    rj = real_jump(real_col).shift(2)  # realised jump of D-2 and earlier
    mu = rj.rolling(n, min_periods=10).mean()
    sd = raw.rolling(n, min_periods=10).std().shift(1)
    return (raw - mu) / sd


X = pd.DataFrame(index=idx)
X["wz_live"] = S.wz_live
lp = pd.DataFrame({i: S[f"lj{i}"] * 1200 for i in range(4)})
X["lj_mean_c"] = centred(lp.mean(axis=1), "load_real")
for i in range(4):
    X[f"lj{i}_c"] = centred(lp[i], "load_real")
X["thj_c"] = centred(S.thj_ann * 1000, "th_av")

# walk-forward provider weights: day target G_D = sum_h w(h) y_h (h<18 w=1/.5, night incl.), regress on 4 provider jumps
P["w"] = np.where(P.h < 12, 1.0, np.where(P.h < 18, 0.5, 0.0))
G = (P.w * P.y).groupby(P.day).sum().reindex(idx)
J = pd.DataFrame({i: S[f"wj{i}"] for i in range(4)}).reindex(idx)
wf = pd.Series(np.nan, index=idx); W = []
for k, d in enumerate(days):
    tr = slice(0, max(0, k - 1))  # days <= D-2
    Jt, Gt = J.iloc[tr].dropna(), None
    if len(Jt) < 90:
        continue
    Gt = G.reindex(Jt.index)
    A = Jt.values; lam = 0.5 * len(A)  # ridge toward equal weights
    b0 = np.full(4, 0.25 * np.linalg.lstsq(A.mean(1, keepdims=True), Gt.values, rcond=None)[0][0])
    b = b0 + np.linalg.solve(A.T @ A + lam * np.eye(4), A.T @ (Gt.values - A @ b0))
    w = b / b.sum() if b.sum() > 0 else np.full(4, .25)
    W.append((d, *w))
    wf[d] = (J.loc[d].values @ w - 300 / 2300 * 1)  # same scale as live z (jumps already /2300)
X["wz_wf"] = wf
Wd = pd.DataFrame(W, columns=["day", "w0", "w1", "w2", "w3"]).set_index("day")
print("WF provider weights (month ends):"); print(Wd.groupby(Wd.index.str[:7]).last().round(2).iloc[::3].to_string())
X.to_parquet("/tmp/tja/signals2.parquet")

P = P.join(X.drop(columns="wz_live"), on="day").join(S[["wz_live"]], on="day")
P["era"] = np.where(P.day >= "2026-11-23", "R3", "R2")
P["blk"] = pd.cut(P.h, [-1, 5, 11, 17, 23], labels=["00-05", "06-11", "12-17", "18-23"])
P["lerr"] = P.load_real - P.load_da; P["therr"] = P.th_av - P.th_ann


def t(v):
    v = v.dropna(); return v.mean() / (v.std() / np.sqrt(len(v)))


print("\n gross unit PnL EUR/day per unit x (t), and corr with own error, by block")
for s, e in [("lj_mean_c", "lerr"), ("lj0_c", "lerr"), ("lj1_c", "lerr"), ("lj2_c", "lerr"), ("lj3_c", "lerr"),
             ("thj_c", "therr"), ("wz_wf", "y"), ("wz_live", "y")]:
    row = f"{s:10s}"
    for era in ("R2", "R3"):
        x = P[(P.era == era) & P[s].notna()]
        for b in ["00-05", "06-11", "12-17", "18-23"]:
            xb = x[x.blk == b]; g = (xb[s] * xb.y).groupby(xb.day).sum()
            row += f" {era}{b[:2]} {g.mean():+5.0f}({t(g):+4.1f}) ce{xb[[s, e]].corr().iloc[0, 1]:+.2f}"
    print(row)

print("\n wz_wf vs wz_live on the same days (w(h) book, 80/40 day/night sizing), gross EUR/day per book:")
P["wb"] = np.where(P.h < 6, 0.5, P.w)
for era in ("R2", "R3"):
    x = P[(P.era == era) & P.wz_wf.notna()]
    a = (80 * x.wz_wf * x.wb * x.y).groupby(x.day).sum(); b = (80 * x.wz_live * x.wb * x.y).groupby(x.day).sum()
    print(f"  {era} n{len(a)} wf {a.mean():+.0f} live {b.mean():+.0f}  diff {(a - b).mean():+.0f} (t{t(a - b):+.2f})")
