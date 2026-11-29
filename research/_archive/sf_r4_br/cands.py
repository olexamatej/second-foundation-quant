"""Tier-L candidates: Ŝ_eff = Ŝ − K·net_hat, net_hat = gate-legal model of all teams' net DA position.
Features (all known at gate D−1 12:00): Ŝ_final, s_v2, recent_y12 (mean spread D−1 00–11), net(D−1 same hour) and
daymean net(D−1) from the D−1 curve (released at the gate), hour FE. Fit on one half, test on the other (both ways).
PROXY PnL q = clip(Ŝ/(2·K0), ±60)·spread, K0 = 0.0195 (as sf_r3_sh), no own impact / no re-clear. Also a refit-ridge of
spread itself on the same features (check 4)."""
import numpy as np, pandas as pd
K, K0 = 0.029, 0.0195
d = pd.read_parquet("out/decomp.parquet")
s = pd.read_parquet("../../data/shat_full.parquet").dropna(subset=["spread"]).set_index("delivery_utc")
cr = pd.read_parquet("../sf_r4_cr/out/hours.parquet"); cr.index = pd.to_datetime(cr.day).dt.tz_localize("UTC") + pd.to_timedelta(cr.hour, "h")
net = cr.net
s["net"] = net
s["net_l1"] = net.reindex(s.index - pd.Timedelta(days=1)).to_numpy()
dm = net.groupby(net.index.floor("D")).mean()
s["net_dm1"] = (s.index.floor("D") - pd.Timedelta(days=1)).map(dm)
day = s.index.floor("D")
y12 = s.spread[s.index.hour < 12].groupby(s.index[s.index.hour < 12].floor("D")).mean()
s["ry12"] = (day - pd.Timedelta(days=1)).map(y12)
s = s[(s.index >= "2025-07-31")].dropna(subset=["net_l1", "net_dm1", "ry12", "spread"])
H = np.eye(24)[s.index.hour]
def X(g, which):
    cols = {"S": [g.s_final], "S+lag": [g.s_final, g.net_l1, g.net_dm1, g.ry12], "lag": [g.net_l1, g.net_dm1, g.ry12]}[which]
    return np.column_stack([np.ones(len(g))] + [np.asarray(c, float) for c in cols])
def ridge(A, y, lam=1.0):
    return np.linalg.solve(A.T @ A + lam * np.diag(np.r_[0, np.ones(A.shape[1] - 1)]), A.T @ y)
s = s.dropna(subset=["net"])
A_ = s[s.index < "2025-11-01"]; B_ = s[s.index >= "2025-11-01"]
print("halves", len(A_) // 24, len(B_) // 24, "days")
q = lambda sh: np.clip(sh / (2 * K0), -60, 60)
def pnl(g, sh): return pd.Series(q(sh) * g.spread.to_numpy(), index=g.index).groupby(g.index.floor("D")).sum()
def stats(delta):
    t = delta.mean() / delta.std() * np.sqrt(len(delta)); ex5 = delta.drop(delta.abs().nlargest(5).index).sum()
    return f"Δ {delta.mean():+.0f}/d t {t:.2f} ex5 {ex5:+.0f} tot {delta.sum()/1e3:+.0f}k"
for which in ["S", "S+lag", "lag"]:
    for tr, te, nm in [(A_, B_, "A→B"), (B_, A_, "B→A")]:
        b = ridge(X(tr, which), tr.net.to_numpy())
        nh = X(te, which) @ b
        r2 = 1 - ((te.net - nh) ** 2).mean() / te.net.var()
        base = pnl(te, te.s_final.to_numpy())
        for kk in [K / 2, K, K / 0.7]:
            eff = te.s_final.to_numpy() - kk * nh
            print(f"net~{which:6s} {nm} R2oos {r2:.2f} K={kk:.4f}: base {base.mean():+.0f}/d | {stats(pnl(te, eff) - base)} | flips {(np.sign(eff)!=np.sign(te.s_final)).mean():.2f}")
# oracle: true net known (upper bound)
for g, nm in [(A_, "A"), (B_, "B")]:
    base = pnl(g, g.s_final.to_numpy()); eff = 0.7 * g.s_final.to_numpy() - K * g.net.to_numpy()
    print(f"ORACLE net {nm}: {stats(pnl(g, eff) - base)}")
# check 4: refit ridge of spread on [Ŝ, s_v2, lag terms] per half, OOS both ways
print("\nCheck 4: spread ridge on gate features, coefficients per half and OOS")
for which in ["S", "S+lag"]:
    for tr, te, nm in [(A_, B_, "A→B"), (B_, A_, "B→A")]:
        b = ridge(X(tr, which), tr.spread.to_numpy()); pr = X(te, which) @ b
        base = pnl(te, te.s_final.to_numpy())
        print(f"spread~{which} {nm} coef {np.round(b,3)} | corr oos {np.corrcoef(pr, te.spread)[0,1]:.3f} | proxy {stats(pnl(te, pr) - base)}")
# also coefficient of spread on Ŝ in pre-period (20MW, Jan-Jun) for comparison
pre = pd.read_parquet("../../data/shat_full.parquet").dropna(subset=["spread"]).set_index("delivery_utc").loc[:"2025-06-30"]
b = ridge(np.column_stack([np.ones(len(pre)), pre.s_final]), pre.spread.to_numpy()); print("pre Jan-Jun spread~S coef", b.round(3))
