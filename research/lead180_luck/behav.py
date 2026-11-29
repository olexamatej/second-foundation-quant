"""Which leader behaviours persist across r3 months? Descriptive regressions of team daily PnL on
day-level market structure (all regressors are ex-post market quantities; the *loadings* describe behaviour)."""
import numpy as np, pandas as pd, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]
D = ROOT / "data/lead180_luck"
t = pd.read_csv(D / "team_day.csv"); h = pd.read_csv(D / "hours.csv")
P = t.pivot_table(index="day", columns="team", values="pnl")
cap = h.groupby("day").cap.first()
LEAD = ["Mixstars", "qs595", "Meow", "Shift Happens", "Lambda Mačka", "Pastikari"]
R2L = ["Els Quantre Fantàstics", "fritezovane opice", "Gaians"]; US = "bahnaci.cz"
SHOW = LEAD + R2L + [US]
pd.set_option("display.width", 250, "display.max_columns", 30, "display.precision", 2)

hh = h.copy(); hh["fb"] = hh.spread * hh.cap
blocks = {"n00_05": range(0, 6), "m06_09": range(6, 10), "d10_15": range(10, 16), "e16_19": range(16, 20), "l20_23": range(20, 24)}
X = pd.DataFrame({"FB": hh.groupby("day").fb.sum()})
for b, r in blocks.items():
    X["FB_" + b] = hh[hh.hour.isin(r)].groupby("day").fb.sum()
X["ORA"] = (hh.fb.abs()).groupby(hh.day).sum()
# shape: hour-demeaned spread profit of "follow the sign of within-day deviation" (oracle of shape)
hh["dev"] = hh.spread - hh.groupby("day").spread.transform("mean")
X["SHAPE"] = (hh.dev.abs() * hh.cap).groupby(hh.day).sum()
# component-follower: position = sign of day-sum of component k, applied to whole day
for k in ["wind", "solar", "load", "residual"]:
    sk = np.sign(hh.groupby("day")["c_" + k].sum())
    X["F_" + k] = sk * X.FB
# gate-legal trend: mean spread over D-2..D-6 (settled by gate of D)
ms = hh.groupby("day").spread.mean()
X["trail"] = ms.shift(2).rolling(5).mean()
X["MOM"] = np.sign(X.trail) * X.FB   # profit of 'go with trailing trend'
X["cap"] = cap
X = X.reindex(P.index)
r3 = P.index[X.cap == 180]; r2 = P.index[X.cap == 60]
mo = pd.Series(P.index.str[:7], index=P.index)

def ols(y, Z):
    Z = np.column_stack([np.ones(len(Z)), Z]); b, *_ = np.linalg.lstsq(Z, y, rcond=None)
    e = y - Z @ b; s2 = e @ e / (len(y) - Z.shape[1]); se = np.sqrt(np.diag(s2 * np.linalg.inv(Z.T @ Z)))
    return b, b / se

def table(idx, cols, label):
    out = {}
    for tm in P.columns:
        y = P.loc[idx, tm].values; Z = X.loc[idx, cols].values
        ok = ~np.isnan(Z).any(1)
        b, tt = ols(y[ok], Z[ok]); out[tm] = list(b) + list(tt)
    names = ["a"] + cols
    return pd.DataFrame(out, index=[n for n in names] + ["t_" + n for n in names]).T

# 1) direction (FB beta) + intercept by month
print("== PnL = a + b*FB, by month: b (avg net position fraction of cap), a (EUR/d not explained by day direction) ==")
res = {}
for m in ["2026-12", "2027-01", "2027-02"]:
    tb = table(mo.index[(mo == m) & (X.cap == 180)], ["FB"], m)
    res[m] = tb
bb = pd.DataFrame({m: res[m].FB for m in res}); aa = pd.DataFrame({m: res[m].a for m in res})
bb["r2"] = table(r2, ["FB"], "r2").FB; aa["r2"] = table(r2, ["FB"], "r2").a
print("beta FB"); print(bb.loc[SHOW]); print("median", bb.median().round(2).to_dict())
print("intercept a (EUR/d)"); print(aa.loc[SHOW].round(0)); print("median", aa.median().round(0).to_dict())
# decomposition of r3 PnL into b*FB part and rest, per month
print("\n== r3 PnL decomposition per month: direction part b_m*sum(FB) vs rest (k EUR) ==")
dec = []
for m in ["2026-12", "2027-01", "2027-02"]:
    idx = mo.index[(mo == m) & (X.cap == 180)]
    for tm in SHOW:
        dp = bb.loc[tm, m] * X.loc[idx, "FB"].sum() / 1e3
        dec.append((tm, m, P.loc[idx, tm].sum() / 1e3, dp))
dec = pd.DataFrame(dec, columns=["team", "mo", "pnl_k", "dir_k"]); dec["rest_k"] = dec.pnl_k - dec.dir_k
print(dec.pivot(index="team", columns="mo", values=["pnl_k", "dir_k", "rest_k"]).round(0).loc[SHOW])
print("sum FB per month (k):", {m: round(X.loc[mo.index[(mo == m) & (X.cap == 180)], 'FB'].sum() / 1e3) for m in ["2026-12", "2027-01", "2027-02"]})

# 2) hour blocks
bc = ["FB_" + b for b in blocks]
print("\n== block betas (position fraction by hour block), r3 by month and r2 ==")
for m in ["2026-12", "2027-01", "2027-02", "r2"]:
    idx = r2 if m == "r2" else mo.index[(mo == m) & (X.cap == 180)]
    tb = table(idx, bc, m)
    print(m); print(tb.loc[SHOW, bc].round(2).to_string()); print("median", tb[bc].median().round(2).to_dict())

# 3) timing / skill loadings: ORA (oracle |spread|), SHAPE, MOM, component followers - one at a time with FB control
print("\n== loadings with FB control: PnL = a + b*FB + c*Z (c and t_c), r3 months + r2 ==")
for z in ["ORA", "SHAPE", "MOM", "F_wind", "F_solar", "F_load", "F_residual"]:
    rows = {}
    for m in ["2026-12", "2027-01", "2027-02", "r3", "r2"]:
        idx = r2 if m == "r2" else (r3 if m == "r3" else mo.index[(mo == m) & (X.cap == 180)])
        tb = table(idx, ["FB", z], m); rows[m] = tb[z].round(3).astype(str) + " (" + tb["t_" + z].round(1).astype(str) + ")"
        rows[m + "_med"] = tb[z].median()
    R = pd.DataFrame(rows)
    print(z); print(R.loc[SHOW, [c for c in R.columns if not c.endswith("_med")]].to_string())
    print("  field median c:", {k[:-4]: round(v, 3) for k, v in R.iloc[0].items() if k.endswith("_med")} if False else {c[:-4]: round(R[c].iloc[0], 3) for c in R.columns if c.endswith('_med')})

# 4) persistence test across teams: spearman of loadings Dec vs Jan vs Feb
print("\n== cross-team persistence of loadings (spearman across 21 teams) ==")
for z in ["FB", "a", "ORA", "SHAPE", "MOM", "F_wind", "F_residual"] + bc:
    vals = {}
    for m in ["2026-12", "2027-01", "2027-02"]:
        idx = mo.index[(mo == m) & (X.cap == 180)]
        cols = ["FB"] if z in ("FB", "a") else (bc if z in bc else ["FB", z])
        vals[m] = table(idx, cols, m)[z]
    V = pd.DataFrame(vals); c = V.corr("spearman")
    print(f"{z:12s} Dec-Jan {c.iloc[0,1]:+.2f}  Jan-Feb {c.iloc[1,2]:+.2f}  Dec-Feb {c.iloc[0,2]:+.2f}   leaders mean-rank Dec/Jan/Feb "
          + "/".join(f"{V.rank(ascending=False).loc[LEAD[:4], m].mean():.1f}" for m in V.columns))
