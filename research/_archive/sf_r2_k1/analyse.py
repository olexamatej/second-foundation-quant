"""k1 analysis of out/hours.csv and out/kgrid.csv -> out/analyse.txt. Run: .venv/bin/python -I research/sf_r2_k1/analyse.py"""
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent / "out"
h = pd.read_csv(OUT / "hours.csv")
g = pd.read_csv(OUT / "kgrid.csv")
P = []


def pr(*a):
    P.append(" ".join(str(x) for x in a))


SIZES = (6, 12, 24, 36, 48, 60)
for X in SIZES:
    h[f"K{X}"] = (h[f"Kb{X}"] + h[f"Ks{X}"]) / 2
h["blk"] = pd.cut(h.hour, [-1, 5, 9, 15, 19, 23], labels=["00-05", "06-09", "10-15", "16-19", "20-23"])
h["mon"] = h.day.str[:7]
h["per"] = np.select([h.day < "2025-07-31", h.day < "2025-12-08"], ["20MW 05-16..07-30", "60MW 07-31..12-07"],
                     "NEW 12-08..01-27")


def ktab(df, by):
    a = df.groupby(by, observed=True)
    t = pd.DataFrame({f"mean K{X}": a[f"K{X}"].mean() for X in (6, 24, 60)})
    for X in (6, 24, 60):
        t[f"med K{X}"] = a[f"K{X}"].median()
    t["p90 K60"] = a["K60"].quantile(0.9)
    t["n"] = a.size()
    return t.round(4)


pr("## 1. DA impact K on the base curve (market order, mean of buy/sell), EUR/MWh per MW")
pr("### by period"); pr(ktab(h, "per").to_string())
pr("### by size, all 60 MW hours (07-31..01-27)")
s60 = h[h.cap == 60]
pr(pd.DataFrame({X: [s60[f"K{X}"].mean(), s60[f"K{X}"].median(), (s60[f"K{X}"] == 0).mean(),
                     s60[f"Kb{X}"].mean(), s60[f"Ks{X}"].mean()] for X in SIZES},
                index=["mean", "median", "share 0", "mean buy", "mean sell"]).round(4).to_string())
pr("### 60 MW: by block"); pr(ktab(s60, "blk").to_string())
pr("### by month"); pr(ktab(h, "mon").to_string())
s60 = s60.copy()
s60["da_t"] = pd.qcut(s60.base, 3, labels=["DA low", "DA mid", "DA high"])
pr("### 60 MW: by base DA tercile"); pr(ktab(s60, "da_t").to_string())
# slope regime known before the gate: D-2 daily mean K60 (curves for D-1 are released after D-1 settles)
dk = s60.groupby("day").K60.mean()
s60["kprev"] = s60.day.map(dk.shift(2))
s60["kreg"] = pd.qcut(s60.kprev, 3, labels=["D-2 K low", "D-2 K mid", "D-2 K high"])
pr("### 60 MW: by slope regime (tercile of D-2 daily mean K60)"); pr(ktab(s60, "kreg").to_string())
pr(f"corr(daily mean K60, D-2 daily mean K60) = {dk.corr(dk.shift(2)):.3f}; D-1: {dk.corr(dk.shift(1)):.3f}")

pr("\n## 2. Our own impact, the q-weighted slope (the PnL-relevant K: cost = K*q^2)")
o = h[(h.n_ord > 0) & (h.own.abs() > 0.5)].copy()
o["imp"] = (o.full - o.base) * np.sign(o.own)
for name, d in [("20 MW", o[o.cap == 20]), ("60 MW all", o[o.cap == 60]),
                ("60 MW 07-31..12-07", o[(o.cap == 60) & (o.day < "2025-12-08")]), ("NEW 12-08..01-27", o[o.day >= "2025-12-08"])]:
    kq = (d.imp * d.own.abs()).sum() / (d.own ** 2).sum()
    # day-block bootstrap CI
    days = d.day.unique(); rng = np.random.default_rng(0); bs = []
    gr = {k: v for k, v in d.groupby("day")}
    for _ in range(400):
        dd = pd.concat([gr[x] for x in rng.choice(days, len(days))])
        bs.append((dd.imp * dd.own.abs()).sum() / (dd.own ** 2).sum())
    pr(f"{name}: n={len(d)} days={len(days)} mean|net|={d.own.abs().mean():.1f} MW  mean imp={d.imp.mean():.3f}  "
       f"median imp={d.imp.median():.3f}  K_qw={kq:.4f} [90% {np.percentile(bs, 5):.4f}, {np.percentile(bs, 95):.4f}]  "
       f"mean(imp/|net|)={(d.imp / d.own.abs()).mean():.4f} median={(d.imp / d.own.abs()).median():.4f}  cost/day={(d.imp * d.own.abs()).sum() / len(days):.0f}")
o60 = o[o.cap == 60]
pr("q-weighted K_qw by block (60 MW):", (o60.groupby("blk", observed=True).apply(lambda d: (d.imp * d.own.abs()).sum() / (d.own ** 2).sum())).round(4).to_dict())
pr("q-weighted K_qw by side (60 MW):", (o60.groupby(np.sign(o60.own)).apply(lambda d: (d.imp * d.own.abs()).sum() / (d.own ** 2).sum())).round(4).to_dict())
o60b = o60.assign(sz=pd.cut(o60.own.abs(), [0, 12, 24, 36, 48, 61]))
pr("q-weighted K_qw by |net| bucket (60 MW):", (o60b.groupby("sz", observed=True).apply(lambda d: (d.imp * d.own.abs()).sum() / (d.own ** 2).sum())).round(4).to_dict())


def fe_ols(y, X, g):
    """Day fixed effects (demeaned), cluster-by-day SEs."""
    df = pd.DataFrame(X).assign(y=y, g=g)
    dm = df.groupby("g").transform(lambda c: c - c.mean())
    Xm = dm.drop(columns="y").values; ym = dm.y.values
    XtX = np.linalg.inv(Xm.T @ Xm); b = XtX @ Xm.T @ ym; e = ym - Xm @ b
    meat = sum(np.outer(Xm[g == k].T @ e[g == k], Xm[g == k].T @ e[g == k]) for k in np.unique(g))
    G = len(np.unique(g)); V = XtX @ meat @ XtX * G / (G - 1)
    return b, np.sqrt(np.diag(V)), G


pr("\n## 3. Realised impact: spread (realised - DA) and realised on our net, crowd net, with day FE (cluster by day)")
pr("Physics: if realised moves by -K_real per MW of net, spread slope on net = -(K_real + K_DA ~0.008).")
r = h[(h.n_ord > 0) & h.realised.notna() & h.matched].copy()
r["spread"] = r.realised - r.full
r["crowd"] = r.team_dec - r.own
r["mkt"] = r.team_dec
r["shat"] = r.shat.where((np.sign(r.shat) == np.sign(r.own)) | (r.own == 0))
for name, d in [("20 MW", r[r.cap == 20]), ("60 MW 07-31..12-07", r[(r.cap == 60) & (r.day < "2025-12-08")]),
                ("60 MW NEW 12-08..01-27", r[r.day >= "2025-12-08"]), ("60 MW all", r[r.cap == 60])]:
    d = d.dropna(subset=["spread"])
    for spec, cols in [("own", ["own"]), ("own+crowd", ["own", "crowd"]), ("market", ["mkt"]),
                       ("own+crowd+hourFE", ["own", "crowd"] + [f"h{k}" for k in range(1, 24)])]:
        X = d[["own", "crowd", "mkt"]].copy()
        for k in range(1, 24):
            X[f"h{k}"] = (d.hour == k).astype(float)
        b, se, G = fe_ols(d.spread.values, X[cols].values, d.day.values)
        pr(f"{name:24s} {spec:18s} " + "  ".join(f"{c}={b[i]:+.4f}±{se[i]:.4f}" for i, c in enumerate(cols[:3]) if not c.startswith("h")) + f"  G={G} n={len(d)}")
    dd = d.dropna(subset=["shat"])
    b, se, G = fe_ols(dd.spread.values, dd[["own", "crowd", "shat"]].values, dd.day.values)
    pr(f"{name:24s} {'own+crowd+Ŝ':18s} own={b[0]:+.4f}±{se[0]:.4f} crowd={b[1]:+.4f}±{se[1]:.4f} Ŝ={b[2]:+.3f}±{se[2]:.3f} G={G} n={len(dd)}")
# identification from the cap change: same Ŝ sign signal, 3x the MW. spread ~ Ŝ + sgn(Ŝ) + sgn(Ŝ)*cap, day FE
d = r.dropna(subset=["shat", "spread"]).copy()
d["sg"] = np.sign(d.shat); d["sgcap"] = d.sg * d.cap
b, se, G = fe_ols(d.spread.values, d[["shat", "sg", "sgcap"]].values, d.day.values)
pr(f"cap-change test (20->60 MW, slope per MW of intended cap): sgn*cap={b[2]:+.4f}±{se[2]:.4f}  sgn={b[1]:+.3f}±{se[1]:.3f}  Ŝ={b[0]:+.3f}  G={G}")

pr("\n## 4. K vs our PnL and fill rate (daily, 60 MW, matched days)")
dd = h[(h.cap == 60) & h.matched].groupby("day").agg(K60=("K60", "mean"), K24=("K24", "mean"), pnl=("pnl", "sum"),
                                                      filled=("filled", "sum"), q=("q", "sum"))
dd["fill"] = dd.filled / dd.q
pr(dd[["K60", "K24", "pnl", "fill"]].corr().round(3).to_string())
hh = h[(h.cap == 60) & (h.n_ord > 0)].copy(); hh["fill"] = hh.filled / hh.q
pr("hourly corr(K60, pnl) =", round(hh.K60.corr(hh.pnl), 3), " corr(K60, fill) =", round(hh.K60.corr(hh.fill), 3),
   " spearman K60~fill =", round(hh.K60.corr(hh.fill, method="spearman"), 3))

pr("\n## 5. PnL vs ladder K (H13 ladder re-cleared on the base curve; realised' = realised - kr*(net - net_act))")
pr(f"book reconstruction match at K=0.0195: {g.match.mean():.3f} of {len(g)} hours, {g.day.nunique()} days (only matched hours used)")
gm = g[g.match]
KS = sorted({c.split("|")[0] for c in g.columns if "|" in c})
for wname, w in [("60 MW 07-31..12-07", gm[gm.day < "2025-12-08"]), ("NEW 12-08..01-27", gm[gm.day >= "2025-12-08"]), ("all", gm)]:
    D = w.groupby("day")[[c for c in w.columns if "|" in c]].sum()
    for kr in ("0.0", "0.0195"):
        base = D[f"0.0195|{kr}"]
        row = []
        for K in KS:
            x = D[f"{K}|{kr}"]; dlt = x - base
            t = dlt.mean() / (dlt.std(ddof=1) / np.sqrt(len(dlt))) if dlt.std() > 0 else 0
            ex5 = dlt.drop(x.nlargest(5).index).mean()
            row.append(f"K={K}: {x.mean():7.0f}/d Δ{dlt.mean():+6.0f} (t {t:+.2f}, ex5 {ex5:+.0f}) |net| {w[f'{K}|net'].abs().mean():.1f}")
        pr(f"{wname} kr={kr} days={len(D)}"); [pr("   " + s) for s in row]
(OUT / "analyse.txt").write_text("\n".join(P))
print("\n".join(P))
