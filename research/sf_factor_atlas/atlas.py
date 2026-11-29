"""Factor atlas of the live forecast error r = spread − Ŝ (Ŝ = live ON + drift + thermal-nuc).

Univariate: per factor and regime, slope of r on the factor z-scored within the regime, with a day-clustered t,
plus the Ŝ sign-hit and the mean r in the factor's top vs bottom quintile.
Walk-forward: monthly expanding refit (only past months; history first) of ridge and sklearn HistGB on r with all
factors; OOS corr(r̂, r) and the PnL change from Ŝ+r̂ per regime.
Stability rank: factors whose sign agrees across hist23, hist24 and the 4 live regimes, scored by min-|t| and
z_comb = (t_hist + t_live)/√2. -> out_atlas.txt (concatenated into out.txt), atlas_table.csv"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

HERE = Path(__file__).parent
D = pd.read_parquet("/tmp/sfrefit2/atlas_frame.parquet")
ts = lambda a: pd.Timestamp(a, tz="UTC")
REG = {"h23": (ts("2023-05-01"), ts("2024-01-01")), "h24": (ts("2024-01-01"), ts("2025-01-01")),
       "L1 25-01..03": (ts("2025-01-01"), ts("2025-04-01")), "L2 04..07-30": (ts("2025-04-01"), ts("2025-07-31")),
       "L3 07-31..10-31": (ts("2025-07-31"), ts("2025-11-01")), "L4 11-01..": (ts("2025-11-01"), ts("2027-01-01"))}
D["reg"] = ""
for k, (a, b) in REG.items():
    D.loc[(D.index >= a) & (D.index < b), "reg"] = k
D["absS"] = D.S.abs(); D["signS"] = np.sign(D.S)
D["S_comp_disagree"] = np.sign(D.S_imb) != np.sign(D.S_lag1 + D.S_drift)
D["S_comp_disagree"] = D.S_comp_disagree.astype(int)
D["S_lag1_drift"] = D.S_lag1 + D.S_drift
D["hour_sin"] = np.sin(2 * np.pi * D.hour / 24); D["hour_cos"] = np.cos(2 * np.pi * D.hour / 24)
D["evening"] = D.hour.isin([16, 17, 18, 19, 20]).astype(int); D["night"] = D.hour.isin(range(0, 6)).astype(int)
D["midday"] = D.hour.isin(range(9, 15)).astype(int)
SKIP = {"spread", "r", "set", "reg", "S_th"}
FAC = [c for c in D.columns if c not in SKIP and D[c].dtype != object]


def clus_t(x, y, day):
    """OLS slope of y on standardized x with day-clustered SE; returns (slope per sd, t, n)."""
    m = np.isfinite(x) & np.isfinite(y)
    x, y, day = x[m], y[m], day[m]
    if len(x) < 200 or np.std(x) == 0:
        return np.nan, np.nan, len(x)
    x = (x - x.mean()) / x.std(); yc = y - y.mean()
    b = (x * yc).sum() / (x * x).sum()
    e = yc - b * x
    g = pd.Series(x * e).groupby(day).sum().to_numpy()
    se = np.sqrt((g ** 2).sum()) / (x * x).sum()
    return b, b / se, len(x)


rows = []
for f in FAC:
    for k in list(REG) + ["HIST", "LIVE"]:
        g = D[D.reg == k] if k in REG else D[D.set == k.lower()]
        x = g[f].to_numpy(float); y = g.r.to_numpy(float)
        b, t, n = clus_t(x, y, g.index.floor("D").to_numpy())
        q = g[f].rank(pct=True)
        hi, lo = g[q > 0.8], g[q <= 0.2]
        rows.append({"factor": f, "reg": k, "b": b, "t": t, "n": n,
                     "r_top": hi.r.mean(), "r_bot": lo.r.mean(),
                     "hit_top": (np.sign(hi.S) == np.sign(hi.spread)).mean(),
                     "hit_bot": (np.sign(lo.S) == np.sign(lo.spread)).mean()})
T = pd.DataFrame(rows)
T.to_csv(HERE / "atlas_table.csv", index=False)
W = T.pivot(index="factor", columns="reg", values="t")
B = T.pivot(index="factor", columns="reg", values="b")
regs = list(REG)
sg = np.sign(W[regs])
W["same_sign_6"] = (sg.eq(np.sign(W["HIST"] + W["LIVE"]), axis=0)).sum(1)
W["z_comb"] = (W.HIST + W.LIVE) / np.sqrt(2)
W["min_abs_t_samesign"] = np.where(np.sign(W.HIST) == np.sign(W.LIVE), np.minimum(W.HIST.abs(), W.LIVE.abs()), 0)
W["stab"] = W.min_abs_t_samesign * W.same_sign_6 / 6
W = W.sort_values("stab", ascending=False)
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 300)
out = []
P = lambda *a: (print(*a), out.append(" ".join(str(x) for x in a)))
P("rows:", D.groupby("reg").size().to_dict())
P("baseline per regime: corr(S,spread), sign-hit, r mean, r sd")
for k in regs:
    g = D[D.reg == k]
    P(f"  {k:16s} corr {np.corrcoef(g.S, g.spread)[0,1]:.3f} hit {(np.sign(g.S)==np.sign(g.spread)).mean():.3f} r mean {g.r.mean():6.2f} sd {g.r.std():5.1f}")
P("\nUnivariate day-clustered t of r on factor (per sd), ranked by stability (min |t| of HIST/LIVE if same sign × share of 6 regimes agreeing):")
P(W[regs + ["HIST", "LIVE", "z_comb", "same_sign_6", "stab"]].round(2).head(45).to_string())
P("\nSlope b (€/MWh of r per 1 sd of factor), top-25 by stability:")
P(B.loc[W.index[:25], regs + ["HIST", "LIVE"]].round(2).to_string())
P("\nTop-quintile vs bottom-quintile mean r and Ŝ sign-hit, top-15 factors (HIST | LIVE):")
for f in W.index[:15]:
    h = T[(T.factor == f) & (T.reg == "HIST")].iloc[0]; l = T[(T.factor == f) & (T.reg == "LIVE")].iloc[0]
    P(f"  {f:22s} HIST r top {h.r_top:6.2f} bot {h.r_bot:6.2f} hit {h.hit_top:.3f}/{h.hit_bot:.3f} | LIVE r top {l.r_top:6.2f} bot {l.r_bot:6.2f} hit {l.hit_top:.3f}/{l.hit_bot:.3f}")

# hour-of-day mean residual per regime (the "hour×season" factor as a table)
P("\nmean r by hour block per regime (€/MWh):")
D["hb"] = pd.cut(D.hour, [-1, 5, 9, 14, 19, 23], labels=["00-05", "06-09", "10-14", "15-19", "20-23"])
P(D.pivot_table(index="hb", columns="reg", values="r", aggfunc="mean", observed=True)[regs].round(1).to_string())
P("\nmean r weekday/weekend per regime:")
P(D.pivot_table(index="weekend", columns="reg", values="r", aggfunc="mean")[regs].round(1).to_string())

# ---- walk-forward multivariate ----
WF = [f for f in FAC if f not in ("flow_d1_mean", "flow_d1_samehour", "gas_px", "coal_px", "co2_px", "lag_d1_samehour_am")]
months = sorted(D.index.to_period("M").unique())
D["m"] = D.index.to_period("M")
pred = {"ridge": pd.Series(np.nan, index=D.index), "hgb": pd.Series(np.nan, index=D.index)}
Xall = D[WF].astype(float)
for i, m in enumerate(months):
    if i < 6:
        continue
    tr = D.m < m; te = D.m == m
    Xt = Xall[tr]; mu, sd = Xt.mean(), Xt.std().replace(0, 1)
    Z = ((Xt - mu) / sd).fillna(0).to_numpy(); y = D.r[tr].to_numpy()
    lam = 50.0 * len(Z) / 1000
    beta = np.linalg.solve(Z.T @ Z + lam * np.eye(Z.shape[1]), Z.T @ (y - y.mean()))
    Ze = ((Xall[te] - mu) / sd).fillna(0).to_numpy()
    pred["ridge"][te] = Ze @ beta + y.mean()
    if i % 3 == 0 or "hgbm" not in dir():
        hgbm = HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, max_iter=150, min_samples_leaf=400, l2_regularization=10)
        hgbm.fit(Xall[tr].to_numpy(), y)
    pred["hgb"][te] = hgbm.predict(Xall[te].to_numpy())


def pnl(S, sp):
    q = np.sign(S) * np.minimum(60, np.abs(S) / 0.039)
    return q * sp - 0.02 * q * q


P("\nWalk-forward OOS (monthly expanding refit, first 6 months burn-in): corr(r̂, r), and proxy PnL Δ of Ŝ+α·r̂ vs Ŝ (k€, daily t)")
for name, pr in pred.items():
    for a in (0.5, 1.0):
        line = f"  {name} α{a}: "
        for k in regs:
            g = D[(D.reg == k) & pr.notna()]
            if len(g) == 0:
                line += f"{k} n/a  "; continue
            c = np.corrcoef(pr[g.index], g.r)[0, 1]
            d = pd.Series(pnl(g.S + a * pr[g.index], g.spread) - pnl(g.S, g.spread), index=g.index).groupby(g.index.floor("D")).sum()
            line += f"{k}: c {c:+.3f} Δ {d.sum()/1e3:+.0f}k t {d.mean()/d.std()*np.sqrt(len(d)):+.2f} | "
        P(line)
# ridge coefficient stability: last fit coefficients
P("\nRidge last-fit top |β| (per sd):")
P(pd.Series(beta, index=WF).sort_values(key=abs, ascending=False).head(20).round(2).to_string())
(HERE / "out_atlas.txt").write_text("\n".join(out))
