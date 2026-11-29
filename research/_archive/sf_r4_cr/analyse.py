"""sf_r4_cr task 1: does the crowd's net position eat the predictable spread at 60 MW?
Run: .venv/bin/python -I research/sf_r4_cr/analyse.py  (needs out/hours.parquet from build.py)
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "out"


def panel():
    h = pd.read_parquet(OUT / "hours.parquet")
    s = pd.read_parquet(ROOT / "data/shat_full.parquet")
    s["day"] = s.day.astype(str)
    s["hour"] = pd.to_datetime(s.delivery_utc).dt.hour
    d = h.merge(s[["day", "hour", "s_final", "spread"]], on=["day", "hour"], how="inner")
    d["S"] = d.s_final
    d["sg"] = np.sign(d.S)
    d["phase"] = np.where(d.day < "2025-07-31", "20MW", "60MW")
    d["half"] = np.where(d.day < "2025-07-31", "20MW", np.where(d.day <= "2025-10-31", "60a", "60b"))
    # hidden-buy proxy: demand at the 1200 cap minus the load forecast, de-meaned per day-of-month-free month
    d["xcap"] = d.d_cap - d.load_fc
    d["others"] = d.crowd  # visible decoded crowd (MW), positive = net long
    d["oth_sgS"] = d.others * d.sg  # crowd on our side (+) / against (−)
    return d


class R:
    pass


def ols(f, d, cl="day", hc=False):
    """Tiny OLS: 'y ~ a + b [+ C(g)]' ; C(g) = within-g demeaning (FE). Cluster-robust SE by `cl` (or HC1 if hc)."""
    y, rhs = [x.strip() for x in f.split("~")]
    terms = [t.strip() for t in rhs.split("+")]
    fe = [t[2:-1] for t in terms if t.startswith("C(")]
    xs = [t for t in terms if not t.startswith("C(")]
    d = d.dropna(subset=[y] + xs)
    Y = d[y].to_numpy(float)
    X = d[xs].to_numpy(float)
    if fe:
        gk = d[fe[0]]
        Y = Y - pd.Series(Y, index=d.index).groupby(gk).transform("mean").to_numpy()
        X = X - pd.DataFrame(X, index=d.index).groupby(gk).transform("mean").to_numpy()
        names = xs
    else:
        X = np.column_stack([np.ones(len(X)), X])
        names = ["Intercept"] + xs
    XtXi = np.linalg.pinv(X.T @ X)
    b = XtXi @ X.T @ Y
    e = Y - X @ b
    if hc:
        meat = (X * e[:, None]).T @ (X * e[:, None]) * len(Y) / max(len(Y) - X.shape[1], 1)
    else:
        g = pd.factorize(d[cl])[0]
        sc = np.zeros((g.max() + 1, X.shape[1]))
        np.add.at(sc, g, X * e[:, None])
        meat = sc.T @ sc
    V = XtXi @ meat @ XtXi
    r = R()
    r.params = dict(zip(names, b))
    r.tvalues = dict(zip(names, b / np.sqrt(np.diag(V))))
    r.rsquared = 1 - (e @ e) / ((Y - Y.mean()) @ (Y - Y.mean()))
    return r


def fmt(m, v):
    return f"{m.params[v]:+.4f} ({m.tvalues[v]:+.1f})"


def main():
    d = panel()
    d = d.dropna(subset=["S", "spread"])
    L = []
    p = lambda *a: L.append(" ".join(str(x) for x in a))
    p(f"rows {len(d)}, days {d.day.nunique()}, {d.day.min()}..{d.day.max()}")
    p("\n## crowd descriptives (MW/h)")
    for ph, g in d.groupby("half"):
        dm = g.groupby("day").others.mean()
        p(f"{ph}: days {g.day.nunique()} mean {g.others.mean():+.0f} sd_h {g.others.std():.0f} sd_daymean {dm.std():.0f} "
          f"|crowd| {g.others.abs().mean():.0f}  agree sign(S) {(np.sign(g.others) == g.sg).mean():.2f} "
          f"corr(crowd,S) {g[['others','S']].corr().iloc[0,1]:+.2f}  day corr {g.groupby('day')[['others','S']].mean().corr().iloc[0,1]:+.2f} "
          f"gross buy {g.gbuy.mean():.0f} sell {g.gsell.mean():.0f} ambig {g.ambig.mean():.0f}  xcap mean {g.xcap.mean():.0f} sd {g.xcap.std():.0f}")
    p("\n## persistence of crowd: corr(day mean D, D-1), corr(hour D, same hour D-1)")
    for ph, g in d.groupby("half"):
        dm = g.groupby("day").others.mean()
        w = g.pivot_table(index="day", columns="hour", values="others")
        hp = pd.concat([w.stack(), w.shift(1).stack()], axis=1).corr().iloc[0, 1]
        p(f"{ph}: day {dm.autocorr():+.2f} hour {hp:+.2f}")

    p("\n## hour level: spread ~ S + crowd [+ day FE]  (cluster by day; coef per MW, t)")
    for ph, g in d.groupby("phase"):
        m1 = ols("spread ~ S + others", g)
        m2 = ols("spread ~ S + others + C(day)", g)
        m3 = ols("spread ~ S + others + xcap", g.dropna(subset=["xcap"]))
        p(f"{ph}: pooled b {fmt(m1,'S')} K {fmt(m1,'others')} | dayFE b {fmt(m2,'S')} K {fmt(m2,'others')} | +xcap K {fmt(m3,'others')} xcap {fmt(m3,'xcap')}")

    p("\n## day level: mean spread ~ mean S + mean crowd (HC1)")
    for ph, g in d.groupby("phase"):
        dd = g.groupby("day")[["spread", "S", "others", "xcap"]].mean().dropna()
        m = ols("spread ~ S + others", dd.reset_index(), hc=True)
        m2 = ols("spread ~ S + others + xcap", dd.reset_index(), hc=True)
        m0 = ols("spread ~ S", dd.reset_index(), hc=True)
        p(f"{ph} n={len(dd)}: S-only b {fmt(m0,'S')} R2 {m0.rsquared:.3f} | +crowd b {fmt(m,'S')} K {fmt(m,'others')} R2 {m.rsquared:.3f} "
          f"| +xcap K {fmt(m2,'others')} xcap {fmt(m2,'xcap')} R2 {m2.rsquared:.3f}")
        p(f"   corr(day S, day crowd) {dd[['S','others']].corr().iloc[0,1]:+.2f}  corr(day spread, day crowd) {dd[['spread','others']].corr().iloc[0,1]:+.2f}")

    p("\n## edge by |S| bucket: mean sign(S)*spread vs crowd on our side, and the impact-implied cost at K=-0.02")
    d["edge"] = d.sg * d.spread
    d["b"] = pd.cut(d.S.abs(), [0, 6, 10, 15, 25, 1e9], labels=["0-6", "6-10", "10-15", "15-25", "25+"], right=False)
    for ph, g in d.groupby("half"):
        t = g.groupby("b", observed=True).agg(n=("edge", "size"), edge=("edge", "mean"), hit=("edge", lambda x: (x > 0).mean()),
                                              crowd_our_side=("oth_sgS", "mean"))
        t["impl_cost_K02"] = -0.02 * t.crowd_our_side
        p(f"{ph}\n{t.round(2).to_string()}")

    p("\n## if crowd explains the loss: edge ~ crowd on our side, within 60MW, by bucket (cluster day)")
    g = d[d.phase == "60MW"]
    m = ols("edge ~ oth_sgS", g)
    p(f"60MW edge ~ oth_sgS: {fmt(m,'oth_sgS')} intercept {m.params['Intercept']:+.2f}")
    m = ols("edge ~ oth_sgS + C(b)", g)
    p(f"60MW + bucket FE: {fmt(m,'oth_sgS')}")
    g = d[d.phase == "20MW"]
    m = ols("edge ~ oth_sgS", g)
    p(f"20MW edge ~ oth_sgS: {fmt(m,'oth_sgS')}")
    txt = "\n".join(L)
    (OUT / "analyse.txt").write_text(txt)
    print(txt)


if __name__ == "__main__":
    main()
