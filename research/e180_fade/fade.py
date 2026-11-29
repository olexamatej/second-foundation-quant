"""Crowd fade by hour: gate-legal crowd forecast + fade overlays as increments over the logged live book.

  .venv/bin/python -I research/e180_fade/fade.py [K]      (K own impact, default 0.0195)

Crowd proxy. Hourly field positions are not published at 180 MW (curves stop 2026-12-02). The DA residual
(spread minus the dashboard's fundamental components) is what the field moves: on the 20/60 MW eras where the decoded
crowd exists, corr(res, crowd) = -0.50 / -0.69 and slope -3.1..-3.2 EUR/MWh per 100 MW. So the gate-legal hourly
crowd estimate is C_h = -res_h / 0.036 (MW), observed with lag >= 2 days. Day level: sum of others' implied_avg_mw
(krejzac), lag >= 2.

Every forecast is walk-forward: fitted on target days <= D-2 only (realised spreads of D-1 are not known at the gate),
features of day D are gate-known (S_hat_D, lagged residuals, day of week).

PRE-REGISTERED candidates (frozen before any PnL was computed). Size scale c = 2 MW per EUR/MWh of predicted
residual, the same scale as the live shape tilt (q = c * predicted DA residual = -c * 0.036 * predicted crowd MW):
  F_stat   static per-hour fade: pred_h = trailing 28-day mean residual of hour h (lag 2), level kept
  F_dev    deviation fade: pred_h = trailing 28-day mean of (res_h - day mean res), lag 2  (the "shape" of the fade)
  F_lvl    day-level fade: pred = trailing 7-day mean of day-mean residual (lag 2), flat over 06-23
  F_fld    field day net: q = -0.1 * mean(field_mw over D-8..D-2), flat 06-23 (-18 MW per +180 MW of field long)
  F_S      crowd predicted from S_hat: pred_h = walk-forward OLS res_h ~ S_h (trailing 60 days, lag 2)
  F_all    full forecast: walk-forward OLS res_h ~ hour dummies + S_h + res_{D-2,h} + dow dummies (trailing 60 d, lag 2)
Hours 00-05 off for every candidate (the night book is a separate rule). Combined book clipped to era cap.
Reference (not a candidate): SHAPE = live tilt 2 * trailing-14 y shape (lag 2), to compare with F_dev.
Sensitivity only (not for selection): c = 1 and 4, trailing 14 / 56.

Increment: dPnL_h = q*y_h - K*q*(n_h + q), n_h = logged own net (krejzac), y_h is the realised spread including our
logged impact. hist (2023-24 archive, no teams) uses n = 0 and cap 180.
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
D = os.path.join(ROOT, "data", "e180_fade")
K = float(sys.argv[1]) if len(sys.argv) > 1 else 0.0195
KF = 0.036
C = 2.0


def load() -> pd.DataFrame:
    L = pd.read_parquet(os.path.join(D, "live.parquet"))
    X = pd.read_parquet(os.path.join(D, "hist.parquet"))
    X = X[X.day >= "2023-02-01"].copy()
    X["cap"], X["n"], X["field_mw"], X["crowd"] = 180.0, 0.0, np.nan, np.nan
    X["era"] = "hist"
    L["era"] = L.cap.map({20.0: "r1", 60.0: "r2", 180.0: "r3"})
    return pd.concat([X, L], ignore_index=True)


def pivots(x: pd.DataFrame) -> dict:
    idx = sorted(x.day.unique())
    P = {c: x.pivot_table(index="day", columns="h", values=c, dropna=False).reindex(index=idx, columns=range(24))
         for c in ("res", "y", "s")}
    P["resdev"] = P["res"].sub(P["res"].mean(axis=1), axis=0)
    P["ydev"] = P["y"].sub(P["y"].mean(axis=1), axis=0)
    return P


def trail(M: pd.DataFrame, n: int) -> pd.DataFrame:
    return M.shift(2).rolling(n, min_periods=max(5, n // 2)).mean()


def wf_ols(x: pd.DataFrame, P: dict, full: bool, win: int = 60) -> pd.DataFrame:
    """Walk-forward per-day refit; rows of target day t use only days <= t-2 for fitting."""
    days = list(P["res"].index)
    res_l2 = P["res"].shift(2)
    rows = []
    for i, d in enumerate(days):
        rows.append(pd.DataFrame(dict(day=d, h=range(24), res=P["res"].loc[d].values, s=P["s"].loc[d].values,
                                      r2=res_l2.loc[d].values, dow=pd.Timestamp(d).day_of_week)))
    A = pd.concat(rows, ignore_index=True)
    A["s"] = A.s / 100.0

    def design(B: pd.DataFrame) -> np.ndarray:
        cols = [np.ones(len(B)), B.s.fillna(0).values]
        if full:
            cols += [B.r2.fillna(0).values / 100.0]
            cols += [(B.h.values == k).astype(float) for k in range(1, 24)]
            cols += [(B.dow.values == k).astype(float) for k in range(1, 7)]
        return np.column_stack(cols)

    out = pd.DataFrame(np.nan, index=P["res"].index, columns=range(24))
    di = {d: i for i, d in enumerate(days)}
    A["i"] = A.day.map(di)
    for i, d in enumerate(days):
        tr = A[(A.i <= i - 2) & (A.i > i - 2 - win) & A.s.notna() & A.res.notna() & (A.h >= 6)]
        te = A[A.i == i]
        if len(tr) < 18 * 20 or te.s.isna().all():
            continue
        b, *_ = np.linalg.lstsq(design(tr), tr.res.values, rcond=None)
        out.loc[d] = design(te) @ b
    return out


def signals(x: pd.DataFrame, nd: int = 28) -> dict:
    P = pivots(x)
    F = {}
    F["F_stat"] = trail(P["res"], nd)
    F["F_dev"] = trail(P["resdev"], nd)
    lvl = P["res"].mean(axis=1).shift(2).rolling(7, min_periods=4).mean()
    F["F_lvl"] = pd.DataFrame(np.repeat(lvl.values[:, None], 24, 1), index=P["res"].index, columns=range(24))
    F["F_S"] = wf_ols(x, P, full=False)
    F["F_all"] = wf_ols(x, P, full=True)
    F["SHAPE"] = trail(P["ydev"], 14)
    return F


def overlay(x: pd.DataFrame, F: dict, name: str, c: float = C) -> np.ndarray:
    if name == "F_fld":
        fd = x.groupby("day").field_mw.first()
        f = fd.shift(2).rolling(7, min_periods=3).mean()
        q = -0.1 * x.day.map(f).values
    else:
        M = F[name]
        q = c * np.array([M.at[d, h] if d in M.index else np.nan for d, h in zip(x.day, x.h)])
    q = np.nan_to_num(q)
    q[x.h.values < 6] = 0.0
    return q


def incr(x: pd.DataFrame, q: np.ndarray) -> pd.Series:
    n = x.n.values
    tot = np.clip(n + q, -x.cap.values, x.cap.values)
    q = tot - n
    d = q * x.y.values - K * q * (n + q)
    return pd.Series(d).groupby(x.day.values).sum()


def tstat(v: pd.Series) -> float:
    return v.mean() / (v.std(ddof=1) / np.sqrt(len(v))) if len(v) > 2 and v.std() > 0 else np.nan


def report(name: str, s: pd.Series) -> dict:
    s = s[s.index >= "2023-03-01"]
    era = lambda a, b: s[(s.index >= a) & (s.index < b)]
    h, r1, r2, r3 = era("2023", "2025"), era("2025", "2025-07-31"), era("2025-07-31", "2026-11-23"), era("2026-11-23", "2028")
    r3 = r3[r3 != 0] if (r3 != 0).any() else r3
    ex5 = r3.sort_values().iloc[:-5].sum() if len(r3) > 5 else np.nan
    mon = r3.groupby(r3.index.str[:7]).mean()
    half = len(r3) // 2
    th, t3 = tstat(h), tstat(r3)
    z = (th + t3) / np.sqrt(2)
    tierA = th >= 2 and r3.mean() >= 0 and ex5 > 0
    tierB = np.sign(th) == np.sign(t3) and z >= 2
    verdict = "PASS_A" if tierA else "PASS_B" if tierB else ("PROMISING" if (t3 > 1 and th > 0) or z > 1.3 else "KILL")
    row = dict(name=name, hist=h.mean(), t_hist=th, r1=r1.mean(), t_r1=tstat(r1), r2=r2.mean(), t_r2=tstat(r2),
               r3=r3.mean(), t_r3=t3, n3=len(r3), ex5_k=ex5 / 1e3, worst_k=r3.min() / 1e3,
               h1=tstat(r3.iloc[:half]), h2=tstat(r3.iloc[half:]),
               months=" ".join(f"{m[2:]}:{v / 1e3:+.1f}" for m, v in mon.items()),
               mpos=f"{(mon > 0).sum()}/{len(mon)}", z=z, verdict=verdict)
    return row


def fmt(r: dict) -> str:
    return (f"{r['name']:16s} hist {r['hist']:+6.0f} (t{r['t_hist']:+5.2f}) | r1 {r['r1']:+6.0f} (t{r['t_r1']:+5.2f}) | "
            f"r2 {r['r2']:+6.0f} (t{r['t_r2']:+5.2f}) | r3 {r['r3']:+6.0f} (t{r['t_r3']:+5.2f}, n{r['n3']}, halves "
            f"{r['h1']:+.2f}/{r['h2']:+.2f}, ex5 {r['ex5_k']:+.0f}k, worst {r['worst_k']:+.0f}k) z {r['z']:+.2f} "
            f"{r['verdict']}\n{'':16s} r3 months k€/d {r['months']} ({r['mpos']} +)")


def main() -> None:
    x = load().sort_values(["day", "h"]).reset_index(drop=True)
    x = x[x.y.notna() & x.res.notna()].reset_index(drop=True)
    print(f"K own {K}; rows {len(x)}; eras {x.groupby('era').day.nunique().to_dict()}")
    F = signals(x)

    # 1. forecast quality: predicted residual (crowd = -pred/KF) vs realised residual, decoded crowd, y
    print("\n## Forecast quality, hours 06-23 (corr with realised residual | with decoded crowd | with spread y)")
    w = x[x.h >= 6]
    for nm in ("F_stat", "F_dev", "F_lvl", "F_S", "F_all", "SHAPE"):
        p = np.array([F[nm].at[d, h] for d, h in zip(w.day, w.h)])
        line = f"  {nm:7s}"
        for e in ("hist", "r1", "r2", "r3"):
            m = (w.era.values == e) & ~np.isnan(p)
            if m.sum() < 200:
                line += f" | {e} n/a"
                continue
            cr = w.crowd.values[m]; mc = ~np.isnan(cr)
            ccr = np.corrcoef(p[m][mc], cr[mc])[0, 1] if mc.sum() > 200 else np.nan
            line += (f" | {e} res {np.corrcoef(p[m], w.res.values[m])[0, 1]:+.3f} crowd {ccr:+.3f} "
                     f"y {np.corrcoef(p[m], w.y.values[m])[0, 1]:+.3f}")
        print(line)
    print("\n## Fade signals vs the live SHAPE tilt (corr over 06-23, era r3 | r2)")
    for nm in ("F_stat", "F_dev", "F_lvl", "F_S", "F_all"):
        out = f"  {nm:7s}"
        for e in ("r3", "r2", "hist"):
            m = w.era.values == e
            a = np.array([F[nm].at[d, h] for d, h in zip(w.day[m], w.h[m])]); b = np.array([F['SHAPE'].at[d, h] for d, h in zip(w.day[m], w.h[m])])
            ok = ~np.isnan(a) & ~np.isnan(b)
            out += f" {e} {np.corrcoef(a[ok], b[ok])[0, 1]:+.3f}"
        print(out)

    # 2. increments
    rows = []
    print(f"\n## Increment over logged live book, EUR/day (pre-registered c={C})")
    for nm in ("F_stat", "F_dev", "F_lvl", "F_fld", "F_S", "F_all", "SHAPE"):
        r = report(nm if nm != "SHAPE" else "SHAPE(ref)", incr(x, overlay(x, F, nm)))
        rows.append(r)
        print(fmt(r))
    print("\n## Sensitivity (not for selection)")
    for nm in ("F_stat", "F_dev", "F_S", "F_all"):
        for c in (1.0, 4.0):
            print(fmt(report(f"{nm} c{c:g}", incr(x, overlay(x, F, nm, c)))))
    for nd in (14, 56):
        F2 = signals(x, nd) if nd else F
        for nm in ("F_stat", "F_dev"):
            print(fmt(report(f"{nm} N{nd}", incr(x, overlay(x, F2, nm)))))
    # fade net of shape: does F_dev add anything beyond SHAPE?
    m6 = x.h.values >= 6
    a = overlay(x, F, "F_dev"); b = overlay(x, F, "SHAPE")
    for e in ("hist", "r2", "r3"):
        m = m6 & (x.era.values == e)
        beta = np.dot(a[m], b[m]) / np.dot(b[m], b[m])
        print(f"  F_dev on SHAPE regression slope {e}: {beta:+.3f}")
    pd.DataFrame(rows).to_csv(os.path.join(D, f"results_K{K}.csv"), index=False)


if __name__ == "__main__":
    main()
