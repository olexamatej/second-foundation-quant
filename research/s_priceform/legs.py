import numpy as np, pandas as pd
Y = pd.read_parquet("/tmp/s_priceform.parquet")
Y = Y[(Y.day.str[5:7] >= "04") & (Y.day.str[5:7] <= "09")].copy()
Y["seas"] = np.where(Y.day < "2027-01-01", "S26", "S27")
Y["solG"] = Y.sol / 1e3; Y["rlG"] = Y.rl / 1e3
# gate-legal elasticity: same hour, D-1 curve
Y = Y.reset_index().rename(columns={"index": "t"}) if "t" not in Y.columns else Y.reset_index()
Y["dayts"] = pd.to_datetime(Y.day)
prev = Y[["dayts", "h", "E"]].copy(); prev["dayts"] += pd.Timedelta(days=1); prev = prev.rename(columns={"E": "E1"})
Y = Y.merge(prev, on=["dayts", "h"], how="left"); Y["lE1"] = np.log(Y.E1.clip(100))
Y = Y.sort_values(["h", "dayts"])
g = Y.groupby("h")
Y["rl_p30"] = g.rl.transform(lambda s: s.shift(1).rolling(28, min_periods=14).quantile(.3))
Y["E_med"] = g.E1.transform(lambda s: s.shift(0).rolling(28, min_periods=14).median().shift(1))
s15 = Y[Y.h == 15].set_index("day").sol; Y["drop"] = (Y.day.map(s15) - Y.sol) / 1e3
Y["u"] = Y.cap / 6
def fit_pred(xs, hours, grp):
    out = pd.Series(np.nan, index=Y.index)
    for s, o in (("S26", "S27"), ("S27", "S26")):
        for key in Y[Y.h.isin(hours)][grp].unique():
            tr = Y[(Y.seas == o) & Y.h.isin(hours) & (Y[grp] == key)].dropna(subset=xs + ["sp"])
            te = Y[(Y.seas == s) & Y.h.isin(hours) & (Y[grp] == key)].dropna(subset=xs)
            A = np.c_[np.ones(len(tr)), tr[xs]]; b, *_ = np.linalg.lstsq(A, tr.sp, rcond=None)
            out[te.index] = np.c_[np.ones(len(te)), te[xs]] @ b
    return out
Y["blk"] = Y.h // 3; Y["sol2"] = Y.solG ** 2
m1 = Y.h.between(9, 15) & (Y.rl < Y.rl_p30) & (Y.E1 > Y.E_med)
L1 = np.where(m1, 1.0, 0.0)
p2 = fit_pred(["solG", "sol2", "rlG", "lE1"], range(6, 21), "blk"); L2 = np.clip(p2 / 10, -1, 1).fillna(0)
p3 = fit_pred(["drop", "rlG", "lE1"], range(17, 21), "h"); L3 = np.clip(p3 / 10, -1, 1).fillna(0)
GR = np.array([-1, -.5, 0, .5, 1])
def incr(m, k):
    m = np.asarray(m, float)
    cs = np.c_[Y["c-1"], Y["c-0.5"], Y.cp0, Y["c0.5"], Y["c1"]]; fs = np.c_[Y["f-1"], Y["f-0.5"], np.zeros(len(Y)), Y["f0.5"], Y["f1"]]
    c = np.array([np.interp(a, GR, r) for a, r in zip(m, cs)]); f = np.array([np.interp(a, GR, r) for a, r in zip(m, fs)])
    rt = Y.da + Y.sp; q0 = Y.q
    return pd.Series(((q0 + f) * (rt - k * f - c) - q0 * (rt - Y.da)).values, index=Y.index)
def st(x):
    x = x[x.abs() > -1]; n = len(x); t = x.mean() / x.std() * np.sqrt(n) if x.std() > 0 else 0
    return dict(n=n, mean=round(x.mean()), t=round(t, 2), ex5=round(x.sort_values().iloc[:-5].mean()), worst=round(x.min()),
                mo="".join("+" if v > 0 else "-" for v in x.groupby(x.index.str[:7]).sum()))
res = {}
for name, L in (("L1_MIDLONG", L1), ("L2_PFREG", L2), ("L3_RAMP", L3)):
    for k in (0.0195, 0.03):
        d = incr(L, k).groupby(Y.day).sum()
        zs = []
        for s in ("S26", "S27"):
            x = d[d.index < "2027-01-01"] if s == "S26" else d[d.index >= "2027-01-01"]
            r = st(x); zs.append(r["t"]); print(name, k, s, r)
        x = d[d.index >= "2027-01-01"]; print("   newest60(S27 tail)", round(x.iloc[-60:].mean()), " combined z", round(sum(zs) / np.sqrt(2), 2))
    print("   active share", round((np.abs(L) > 0.05).mean(), 3), "mean |m|", round(np.abs(L).mean(), 3))
Y["L1"], Y["L2"], Y["L3"] = L1, L2.values, L3.values
Y.to_parquet("/tmp/s_priceform_legs.parquet")
# exploratory (NOT pre-registered): steep D-1 curve -> long midday
m4 = Y.h.between(9, 14) & (Y.E1 < Y.E_med)
d = incr(np.where(m4, 1.0, 0.0), 0.0195).groupby(Y.day).sum()
print("EXPLOR steepE1 long:", st(d[d.index < "2027"]), st(d[d.index >= "2027"]))
print("corr(lE, lE1) midday", round(Y[Y.h.between(9,14)][["E","E1"]].apply(np.log).corr().iloc[0,1], 2))
