import numpy as np, pandas as pd
Y = pd.read_parquet("/tmp/s_priceform.parquet")
Y["seas"] = np.where(Y.day < "2027-01-01", "S26", "S27")
Y = Y[(Y.day.str[5:7] >= "04") & (Y.day.str[5:7] <= "09")]
Y["serr"] = (Y.solr - Y.sol) / 1e3
def ols(d, xs, y="sp"):
    A = np.c_[np.ones(len(d)), d[xs].values]; b, *_ = np.linalg.lstsq(A, d[y].values, rcond=None)
    e = d[y].values - A @ b; s2 = e @ e / (len(d) - A.shape[1]); se = np.sqrt(np.diag(s2 * np.linalg.inv(A.T @ A)))
    return b, b / se, 1 - e.var() / d[y].var()
Y["solG"] = Y.sol / 1e3; Y["rlG"] = Y.rl / 1e3; Y["lE"] = np.log(Y.E.clip(100))
print("(1) spread ~ solar level + RL + logE (D-curve, diagnostic), t-stats; blocks")
for s in ("S26", "S27"):
    for blk, hs in (("06-08", range(6, 9)), ("09-14", range(9, 15)), ("15-17", range(15, 18)), ("18-20", range(18, 21))):
        d = Y[(Y.seas == s) & Y.h.isin(hs)]
        b, t, r2 = ols(d, ["solG", "rlG", "lE"])
        print(f"{s} {blk} n{len(d)} mean_sp{d.sp.mean():+6.1f} | b_sol{b[1]:+6.2f}(t{t[1]:+5.1f}) b_rl{b[2]:+6.2f}(t{t[2]:+5.1f}) b_lE{b[3]:+6.2f}(t{t[3]:+5.1f}) R2 {r2:.3f}")
print("\n asymmetry midday 09-14: spread ~ err+ , err- (GW), and by DA<0 / solar tercile")
for s in ("S26", "S27"):
    d = Y[(Y.seas == s) & Y.h.isin(range(9, 15))].copy()
    d["ep"] = d.serr.clip(lower=0); d["en"] = d.serr.clip(upper=0)
    b, t, r2 = ols(d, ["ep", "en"]); print(f"{s} surplus slope {b[1]:+.1f} (t{t[1]:+.1f}) shortfall slope {b[2]:+.1f} (t{t[2]:+.1f}) R2 {r2:.2f}")
    d["lowE"] = d.lE < d.lE.median()
    for k, g in d.groupby("lowE"):
        g = g.copy(); b, t, _ = ols(g, ["serr"]); print(f"   lowE={k} slope/GW {b[1]:+.1f}  mean_sp {g.sp.mean():+.1f}  da<5 share {(g.da<5).mean():.2f}")
    d["st"] = pd.qcut(d.solG, 3, labels=["lo", "mid", "hi"])
    print("   by solar tercile: mean sp / skew / da<0 share:", {k: (round(g.sp.mean(),1), round(g.sp.skew(),2), round((g.da<0).mean(),2)) for k, g in d.groupby("st", observed=True)})
print("\n(3) evening 17-20 mean spread by solar-drop tercile (sol15 - sol_h)")
s15 = Y[Y.h == 15].set_index("day").sol
Y["drop"] = (Y.day.map(s15) - Y.sol) / 1e3
for s in ("S26", "S27"):
    d = Y[(Y.seas == s) & Y.h.isin(range(17, 21))].copy(); d["dt"] = pd.qcut(d["drop"], 3, labels=["lo","mid","hi"])
    print(s, "overall", round(d.sp.mean(),1), {k: round(g.sp.mean(), 1) for k, g in d.groupby("dt", observed=True)},
          "by h", d.groupby("h").sp.mean().round(1).to_dict())
