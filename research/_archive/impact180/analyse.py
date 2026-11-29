"""impact180: crowd counts, spread-vs-crowd and residual-vs-our-MW regressions (Q2, Q3). Prints all tables.

Run after build.py: .venv/bin/python -I research/impact180/analyse.py
OLS with SEs clustered by day (hourly) or Newey-West-ish block clustering by week (daily). No statsmodels needed.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent / "out"
H = pd.read_csv(OUT / "hours.csv")
D = pd.read_csv(OUT / "days.csv")
H["era"] = np.where(H.cap >= 60, "60", "20")
D["era"] = np.where(D.cap >= 60, "60", "20")


def ols(y, X, groups, names):
    """OLS with cluster-robust SE; returns {name: (coef, se)} for the named leading columns."""
    m = np.isfinite(y) & np.isfinite(X).all(1)
    y, X, g = y[m], X[m], np.asarray(groups)[m]
    XtX = np.linalg.pinv(X.T @ X)
    b = XtX @ X.T @ y
    e = y - X @ b
    meat = np.zeros((X.shape[1], X.shape[1]))
    for k in np.unique(g):
        s = X[g == k].T @ e[g == k]
        meat += np.outer(s, s)
    V = XtX @ meat @ XtX
    return {n: (b[i], np.sqrt(V[i, i])) for i, n in enumerate(names)}, int(m.sum())


def dummies(s):
    return pd.get_dummies(s.astype(str), drop_first=True).to_numpy(float)


def fmt(r):
    return "  ".join(f"{k} {c:+.4f}±{s:.4f}" for k, (c, s) in r.items())


def hourly(df, y, regs, fe=("day",), extra=None):
    cols = [df[r].to_numpy(float) for r in regs]
    X = [np.column_stack(cols)]
    if extra is not None:
        X.append(extra)
    for f in fe:
        X.append(dummies(df[f]))
    if not fe or "day" not in fe:
        X.append(np.ones((len(df), 1)))
    return ols(df[y].to_numpy(float), np.column_stack(X), df.day, regs)


# ---------------- Q2: crowd counts ----------------
print("## Q2 crowd: teams whose published day PnL equals full_buy / full_sell (±1 %), excluding us")
D["n_same"] = D[["n_fullbuy", "n_fullsell"]].max(1)
D["Fc"] = (D.n_fullbuy - D.n_fullsell) * D.cap  # net crowd flow MW/h (buy +)
for era, g in D.groupby("era"):
    heavy = g.n_same >= 3
    print(f"era {era} MW: days {len(g)}, mean full teams/day {(g.n_fullbuy+g.n_fullsell).mean():.2f}, "
          f"days with ≥3 on one side {heavy.mean():.0%} (≥5: {(g.n_same>=5).mean():.0%}), "
          f"mean N on heavy days {g.n_same[heavy].mean():.1f}, mean|Fc| {g.Fc.abs().mean():.0f} MW/h, "
          f"p90|Fc| {g.Fc.abs().quantile(.9):.0f}, max|Fc| {g.Fc.abs().max():.0f}, us full {(g.us_fullbuy|g.us_fullsell).mean():.0%}")
    print("   N_same distribution:", g.n_same.value_counts().sort_index().to_dict())
g60 = D[D.era == "60"]
for lab, w in (("all 60 MW", g60), ("last 60 days", g60.tail(60)), ("last 30 days", g60.tail(30))):
    print(f"   {lab}: mean|Fc| {w.Fc.abs().mean():.0f}, at 180 MW ×3 → {3*w.Fc.abs().mean():.0f} MW/h "
          f"(p90 {3*w.Fc.abs().quantile(.9):.0f}); heavy-day share {(w.n_same>=3).mean():.0%}")

# daily residual vs crowd flow
dh = H.groupby("day").agg(rF=("c_residual", "mean"), spread=("spread", "mean"), our=("our_net", "mean")).reset_index()
X = D.merge(dh, on="day").sort_values("day").reset_index(drop=True)
X["rF_l1"] = X.rF.shift(1)
X["sp_l1"] = X.spread.shift(1)
X["week"] = pd.to_datetime(X.day).dt.isocalendar().week.astype(str) + pd.to_datetime(X.day).dt.year.astype(str)
X["month"] = X.day.str[:7]
print("\n## Q2 daily fundamentals residual rF (= spread − fundamentals components) on crowd net flow Fc [EUR/MWh per MW]")
print("   physics if crowd impact is DA+realised: ≈ −0.028 (K_DA 0.0087 + K_real 0.0195), DA only −0.0087")
for era, g in X.groupby("era"):
    for lab, regs in (("bare", ["Fc"]), ("+lag rF, lag spread", ["Fc", "rF_l1", "sp_l1"]), ("+our net", ["Fc", "our"])):
        cols = np.column_stack([g[r].to_numpy(float) for r in regs] + [np.ones(len(g))])
        r, n = ols(g.rF.to_numpy(float), cols, g.week, regs)
        print(f"   era {era} {lab:22s} n={n}: {fmt(r)}")
    cols = np.column_stack([g.Fc.to_numpy(float), dummies(g.month), np.ones(len(g))])
    r, n = ols(g.rF.to_numpy(float), cols, g.week, ["Fc"])
    print(f"   era {era} {'+month FE':22s} n={n}: {fmt(r)}")
    for side, col in (("sell", "n_fullsell"), ("buy", "n_fullbuy")):
        hv = g[col] >= 3
        print(f"   era {era} heavy {side} days (≥3, n={hv.sum()}): rF {g.rF[hv].mean():+.2f} vs other {g.rF[~hv].mean():+.2f}; "
              f"spread {g.spread[hv].mean():+.2f} vs {g.spread[~hv].mean():+.2f}")
# per-team effect, era interaction (DiD): rF ~ n_sell + n_buy per era
print("   per full team (EUR/MWh per team, + = spread up):")
for era, g in X.groupby("era"):
    cols = np.column_stack([g.n_fullsell, g.n_fullbuy, np.ones(len(g))]).astype(float)
    r, n = ols(g.rF.to_numpy(float), cols, g.week, ["n_sell", "n_buy"])
    cap = g.cap.iloc[0]
    print(f"   era {era}: {fmt(r)}   → per MW: sell {r['n_sell'][0]/cap:+.4f}, buy {-r['n_buy'][0]/cap:+.4f} (as −slope on Fc)")

# ---------------- Q3: residual ~ our MW ----------------
print("\n## Q3 hourly residual vs our net MW (EUR/MWh per MW)")
H["sgn"] = np.sign(H.our_net)
H["absn"] = H.our_net.abs()
H = H.merge(D[["day", "Fc", "n_fullbuy", "n_fullsell"]], on="day", how="left")
H["Fc_h"] = H.Fc
for era, g in H.groupby("era"):
    g = g[g.our_net.notna()]
    cap = 60 if era == "60" else 20
    print(f"--- era {era} MW, hours {len(g)}, days {g.day.nunique()}, share |net|=cap {(g.absn>=cap-0.5).mean():.0%}, zero {(g.absn<0.5).mean():.0%}")
    for y in ("c_residual", "spread"):
        r, n = hourly(g, y, ["our_net"], fe=())
        print(f"   {y:10s} pooled              : {fmt(r)}   × cap = {r['our_net'][0]*cap:+.2f} EUR/MWh per full position")
    r, _ = hourly(g, "c_residual", ["our_net"], fe=("hour",))
    print(f"   c_residual + hour FE        : {fmt(r)}")
    r, _ = hourly(g, "c_residual", ["our_net"], fe=("day",))
    print(f"   c_residual + day FE         : {fmt(r)}")
    r, _ = hourly(g, "c_residual", ["our_net"], fe=("day", "hour"))
    print(f"   c_residual + day+hour FE    : {fmt(r)}")
    r, _ = hourly(g, "c_residual", ["our_net", "Fc_h"], fe=())
    print(f"   c_residual + crowd Fc       : {fmt(r)}")
    # sign vs magnitude: impact scales with MW, selection/overconfidence with the side
    gg = g.copy()
    gg["part"] = gg.our_net - gg.sgn * cap  # ≤0 shortfall vs full cap, signed (0 if full fill)
    r, _ = hourly(gg, "c_residual", ["sgn", "our_net"], fe=())
    print(f"   c_residual ~ sign + MW      : {fmt(r)}")
    r, _ = hourly(gg, "c_residual", ["sgn", "our_net"], fe=("day",))
    print(f"   c_residual ~ sign + MW +dayFE: {fmt(r)}")
H = H.sort_values(["day", "hour"])
# placebo: tomorrow's / yesterday's position at the same hour cannot move today's price
piv = H.pivot_table(index="day", columns="hour", values="our_net")
lead = piv.shift(-1).stack().rename("net_lead")
lag = piv.shift(1).stack().rename("net_lag")
P = H.set_index(["day", "hour"]).join(lead).join(lag).reset_index()
print("\n## Q3 placebo: same hour, other day's position (cannot cause today's residual)")
for era, g in P.groupby("era"):
    g = g[g.our_net.notna() & g.net_lead.notna() & g.net_lag.notna()]
    for regs in (["our_net"], ["net_lead"], ["net_lag"], ["our_net", "net_lead", "net_lag"]):
        r, n = hourly(g, "c_residual", regs, fe=())
        print(f"   era {era} {'+'.join(regs):28s} n={n}: {fmt(r)}")
# day level: is the slope a day-level co-movement?
print("\n## Q3 daily: mean rF on our mean net")
for era, g in X.groupby("era"):
    cols = np.column_stack([g.our.to_numpy(float), np.ones(len(g))])
    r, n = ols(g.rF.to_numpy(float), cols, g.week, ["our"])
    print(f"   era {era}: {fmt(r)} n={n}")
# hit rate on residual: did we sit on the wrong side of the residual?
for era, g in H[H.our_net.abs() > 0.5].groupby("era"):
    print(f"   era {era}: share of traded hours with sign(net)==sign(residual) {(np.sign(g.our_net)==np.sign(g.c_residual)).mean():.3f}, "
          f"sign(net)==sign(spread) {(np.sign(g.our_net)==np.sign(g.spread)).mean():.3f}, mean sgn·resid {(g.sgn*g.c_residual).mean():+.2f}, "
          f"mean sgn·spread {(g.sgn*g.spread).mean():+.2f}, mean sgn·fundamentals {(g.sgn*(g.spread-g.c_residual)).mean():+.2f}")

# ---------------- controls for fundamentals-model mis-scaling ----------------
# The residual is spread − Σ fixed coefficients × (realised − DA-view) fundamentals. If the coefficients are off, the residual
# carries −(error)·fundamentals, and anyone who trades the fundamentals' side (us, the crowd) shows a fake negative slope.
# Zero-team history fixes the size of that bias; the live regressions then add the components as controls.
hist = pd.read_parquet(Path(__file__).resolve().parents[2] / "data/live_history.parquet")
W = {"solar": (0.366, 0.069, 0.377, 0.188), "wind": (0.664, 0.212, 0.054, 0.070), "load": (0.25,) * 4}
K = {"solar": -0.0195, "wind": -0.0191, "load": 0.0211, "thermal": -0.0100}
real = {"solar": "solar_mw", "wind": "wind_mw", "load": "demand_mw", "thermal": "thermal_available_mw"}
for k in K:
    view = hist["thermal_announced_mw"] if k == "thermal" else sum(w * hist[f"{k}_forecaster_{i}"] for i, w in enumerate(W[k], 1))
    hist[f"c_{k}"] = K[k] * (hist[real[k]] - view)
hist["c_residual"] = hist.spread_eur_mwh - sum(hist[f"c_{k}"] for k in K)
hist = hist[hist.c_residual.notna()]
comps = ["c_wind", "c_load", "c_solar", "c_thermal"]
print("\n## Mis-scaling check: residual ~ components (EUR/MWh per EUR/MWh of component; 0 = coefficients right)")
r, n = ols(hist.c_residual.to_numpy(float), np.column_stack([hist[comps].to_numpy(float), np.ones(len(hist))]), hist.delivery_day, comps)
print(f"   zero-team history 2023-01..2025-01 n={n}, sd resid {hist.c_residual.std():.2f}: {fmt(r)}")
for era, g in H.groupby("era"):
    r, n = hourly(g, "c_residual", comps, fe=())
    print(f"   live era {era} n={n}, sd resid {g.c_residual.std():.2f}: {fmt(r)}")
H["fund"] = H.spread - H.c_residual
print("\n## Q2/Q3 with fundamentals components as controls")
X2 = X.merge(H.groupby("day")[comps].mean().reset_index(), on="day")
for era, g in X2.groupby("era"):
    cols = np.column_stack([g.Fc.to_numpy(float)] + [g[c].to_numpy(float) for c in comps] + [np.ones(len(g))])
    r, n = ols(g.rF.to_numpy(float), cols, g.week, ["Fc"])
    cols = np.column_stack([g.Fc.to_numpy(float), g.our.to_numpy(float)] + [g[c].to_numpy(float) for c in comps] + [np.ones(len(g))])
    r2, _ = ols(g.rF.to_numpy(float), cols, g.week, ["Fc", "our"])
    cols = np.column_stack([g.n_fullsell, g.n_fullbuy] + [g[c].to_numpy(float) for c in comps] + [np.ones(len(g))]).astype(float)
    r3, _ = ols(g.rF.to_numpy(float), cols, g.week, ["n_sell", "n_buy"])
    print(f"   daily era {era} n={n}: {fmt(r)} | +our: {fmt(r2)} | per team: {fmt(r3)}")
for era, g in H.groupby("era"):
    g = g[g.our_net.notna()]
    cap = 60 if era == "60" else 20
    ex = g[comps].to_numpy(float)
    for lab, regs, fe in (("our_net", ["our_net"], ()), ("our_net +dayFE", ["our_net"], ("day",)),
                          ("our_net + Fc", ["our_net", "Fc_h"], ()), ("sign + MW", ["sgn", "our_net"], ()),
                          ("sign + MW +dayFE", ["sgn", "our_net"], ("day",))):
        r, n = hourly(g, "c_residual", regs, fe=fe, extra=ex)
        print(f"   hourly era {era} {lab:18s} +comps: {fmt(r)}")
