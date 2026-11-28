"""Independent audit of the lag-1 (D-1 morning) spread signal.

Run: nice -n 19 .venv/bin/python research/lag1_audit/audit.py
Uses only data/history, runs/live/pnl.jsonl and runs/live/diag/round_data_r0.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot import run  # noqa: E402

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 30)


# ---------------------------------------------------------------- data
def load_live() -> pd.DataFrame:
    rows: dict[str, dict] = {}
    for line in open(ROOT / "runs/live/pnl.jsonl"):
        r = json.loads(line)
        rows[r["round"]] = r  # keep last per round
    recs = []
    for r in rows.values():
        for h in r["hours"]:
            if h.get("realised") is None or h.get("da") is None:
                continue
            ts = pd.Timestamp(f"{r['day']} {h['hour']}:00", tz="UTC")
            recs.append({"delivery_utc": ts, "spread": h["realised"] - h["da"], "src": "pnl"})
    rd = json.load(open(ROOT / "runs/live/diag/round_data_r0.json"))
    for m in rd["market"]:
        if m.get("realised_available") and m.get("settlement_price_eur_mwh") is not None:
            recs.append({"delivery_utc": pd.Timestamp(m["delivery_start"]).tz_convert("UTC"),
                         "spread": m["settlement_price_eur_mwh"] - m["day_ahead_price_eur_mwh"],
                         "src": "round_data"})
    df = pd.DataFrame(recs)
    # consistency check where both sources overlap
    both = df.pivot_table(index="delivery_utc", columns="src", values="spread")
    if {"pnl", "round_data"} <= set(both.columns):
        ov = both.dropna()
        print(f"live overlap pnl vs round_data: n={len(ov)} max|diff|={(ov.pnl - ov.round_data).abs().max():.3g}")
    df = df.sort_values("src").drop_duplicates("delivery_utc", keep="first")  # pnl first
    return df[["delivery_utc", "spread"]].sort_values("delivery_utc", ignore_index=True)


def wide(h: pd.DataFrame) -> pd.DataFrame:
    """date x hour matrix of spreads."""
    h = h.dropna(subset=["spread"]).copy()
    h["date"] = h.delivery_utc.dt.tz_convert("UTC").dt.normalize().dt.tz_localize(None)
    h["hour"] = h.delivery_utc.dt.hour
    w = h.pivot_table(index="date", columns="hour", values="spread")
    return w.reindex(pd.date_range(w.index.min(), w.index.max(), freq="D"))


def features(w: pd.DataFrame) -> pd.DataFrame:
    full = w.mean(axis=1).where(w.notna().sum(axis=1) == 24)
    am = w[list(range(12))].mean(axis=1).where(w[list(range(12))].notna().sum(axis=1) == 12)
    f = pd.DataFrame(index=w.index)
    f["y"] = full                       # mean spread of day D
    f["am1"] = am.shift(1)              # D-1 hours 00-11 (known at gate)
    f["full1"] = full.shift(1)          # full D-1 (NOT known at gate; upper bound)
    f["pm1"] = w[list(range(12, 24))].mean(axis=1).shift(1)  # D-1 12-23 (not known)
    f["m2"] = full.shift(2)             # D-2 mean (what v2 sees)
    f["m7"] = full.shift(2).rolling(7, min_periods=7).mean()  # D-8..D-2 mean
    return f


# ---------------------------------------------------------------- stats
def ols(y: np.ndarray, X: np.ndarray, lags: int = 5):
    """OLS with intercept; returns coef, Newey-West t-stats, R2."""
    X = np.column_stack([np.ones(len(y)), X])
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ b
    n, k = X.shape
    XtXi = np.linalg.inv(X.T @ X)
    u = X * e[:, None]
    S = u.T @ u
    for L in range(1, lags + 1):
        wgt = 1 - L / (lags + 1)
        G = u[L:].T @ u[:-L]
        S += wgt * (G + G.T)
    V = XtXi @ S @ XtXi
    t = b / np.sqrt(np.diag(V))
    r2 = 1 - (e @ e) / ((y - y.mean()) @ (y - y.mean()))
    return b, t, r2


def sgn_hit(p, y):
    m = (p != 0) & (y != 0)
    return float((np.sign(p[m]) == np.sign(y[m])).mean())


def metrics(f: pd.DataFrame, w: pd.DataFrame, pred: str) -> dict:
    d = f[["y", pred]].dropna()
    if len(d) < 5:
        return {"n": len(d)}
    b, t, r2 = ols(d.y.values, d[[pred]].values)
    # hourly sign hit: sign(pred) vs sign(spread(D,h)) for all 24 h
    ww = w.loc[d.index]
    P = np.repeat(np.sign(d[pred].values)[:, None], 24, axis=1)
    Y = np.sign(ww.values)
    m = ~np.isnan(Y) & (Y != 0)
    return {"n": len(d), "corr": d.y.corr(d[pred]), "slope": b[1], "t_nw": t[1], "R2": r2,
            "day_hit": sgn_hit(d[pred].values, d.y.values),
            "hour_hit": float((P[m] == Y[m]).mean())}


def table(f, w, preds, groups):
    out = []
    for gname, idx in groups:
        for p in preds:
            out.append({"period": gname, "pred": p, **metrics(f.loc[idx], w, p)})
    return pd.DataFrame(out)


def partial_corr(d: pd.DataFrame, x: str, y: str, ctrl: list[str]) -> float:
    C = np.column_stack([np.ones(len(d)), d[ctrl].values])
    rx = d[x].values - C @ np.linalg.lstsq(C, d[x].values, rcond=None)[0]
    ry = d[y].values - C @ np.linalg.lstsq(C, d[y].values, rcond=None)[0]
    return float(np.corrcoef(rx, ry)[0, 1])


def run_lengths(s: pd.Series) -> pd.DataFrame:
    s = np.sign(s.dropna())
    s = s[s != 0]
    grp = (s != s.shift()).cumsum()
    r = s.groupby(grp).agg(["first", "size"])
    r.columns = ["sign", "len"]
    r["start"] = s.index.to_series().groupby(grp.values).first().values
    return r


def fmt(df):
    return df.to_string(index=False, float_format=lambda v: f"{v:.3f}")


# ---------------------------------------------------------------- main
def main():
    hist = run.load_history(ROOT / "data/history")
    live = load_live()
    wh = wide(hist)
    wall = wide(pd.concat([hist.dropna(subset=["spread"]), live]).drop_duplicates("delivery_utc", keep="last"))
    fh = features(wh)
    fall = features(wall)

    preds = ["am1", "full1", "pm1", "m2", "m7"]
    print("\n### Q1 history, whole sample and by year")
    fy = fh.dropna(subset=["y"])
    yrs = [("all", fy.index)] + [(str(y), fy.index[fy.index.year == y]) for y in (2023, 2024)]
    print(fmt(table(fh, wh, preds, yrs)))
    print("\nbaseline: share of positive days", (fy.y > 0).mean().round(3),
          " share of positive hours", (wh.values[~np.isnan(wh.values)] > 0).mean().round(3))

    print("\n### Q1 by quarter (am1 vs m2 vs full1)")
    qs = [(f"{i.year}Q{i.quarter}", fy.index[(fy.index.year == i.year) & (fy.index.quarter == i.quarter)])
          for i in pd.period_range("2023Q1", "2024Q4", freq="Q").to_timestamp()]
    tq = table(fh, wh, ["am1", "m2", "full1"], qs)
    print(fmt(tq.pivot(index="period", columns="pred", values=["corr", "slope", "day_hit", "hour_hit"]).reset_index()))

    print("\n### Q1 hourly sign hit by hour of D (am1 sign)")
    d = fh[["am1"]].dropna()
    P = np.sign(d.am1.values)[:, None]
    Y = np.sign(wh.loc[d.index].values)
    hh = [(float(((P == Y) & (Y != 0))[:, h][~np.isnan(Y[:, h])].mean())) for h in range(24)]
    print(" ".join(f"{h:02d}:{v:.2f}" for h, v in enumerate(hh)))

    print("\n### Q2 multivariate: y ~ am1 + m2 + m7 (Newey-West t, 5 lags)")
    for name, sub in [("all", fh), ("2023", fh[fh.index.year == 2023]), ("2024", fh[fh.index.year == 2024])]:
        dd = sub[["y", "am1", "m2", "m7"]].dropna()
        b, t, r2 = ols(dd.y.values, dd[["am1", "m2", "m7"]].values)
        _, _, r2b = ols(dd.y.values, dd[["m2", "m7"]].values)
        pc = partial_corr(dd, "am1", "y", ["m2", "m7"])
        print(f"{name}: n={len(dd)} coef am1={b[1]:.3f}(t{t[1]:.1f}) m2={b[2]:.3f}(t{t[2]:.1f}) "
              f"m7={b[3]:.3f}(t{t[3]:.1f}) R2={r2:.3f} vs R2[m2,m7]={r2b:.3f}  partial_corr(am1,y|m2,m7)={pc:.3f}")
    dd = fh[["y", "am1", "full1", "m2", "m7"]].dropna()
    b, t, r2 = ols(dd.y.values, dd[["full1", "m2", "m7"]].values)
    print(f"upper bound y ~ full1+m2+m7: coef full1={b[1]:.3f}(t{t[1]:.1f}) m2={b[2]:.3f}(t{t[2]:.1f}) R2={r2:.3f}")
    # hourly sign hit of the fitted model, out-of-sample (fit 2023, test 2024)
    tr, te = dd[dd.index.year == 2023], dd[dd.index.year == 2024]
    for cols in (["m2", "m7"], ["am1", "m2", "m7"], ["am1"]):
        b, _, _ = ols(tr.y.values, tr[cols].values)
        p = b[0] + te[cols].values @ b[1:]
        Yt = np.sign(wh.loc[te.index].values)
        Pt = np.repeat(np.sign(p)[:, None], 24, axis=1)
        mk = ~np.isnan(Yt) & (Yt != 0)
        print(f"OOS fit2023->test2024 {'+'.join(cols)}: corr={np.corrcoef(p, te.y)[0,1]:.3f} "
              f"day_hit={sgn_hit(p, te.y.values):.3f} hour_hit={(Pt[mk] == Yt[mk]).mean():.3f}")

    print("\n### Q3 same-hour persistence, hours 00-11: s(D,h) ~ s(D-1,h) + am1 [+ m2] + hour dummies")
    lag = wh.shift(1)
    recs = []
    for h in range(12):
        recs.append(pd.DataFrame({"y": wh[h], "same": lag[h], "am1": fh.am1, "m2": fh.m2, "hour": h}))
    pan = pd.concat(recs).dropna()
    # demean by hour (hour fixed effects) on all variables
    pd_ = pan.groupby("hour")[["y", "same", "am1", "m2"]].transform(lambda s: s - s.mean())
    for name, mask in [("all", np.ones(len(pan), bool)), ("2023", pan.index.year == 2023), ("2024", pan.index.year == 2024)]:
        q = pd_[mask]
        b, t, r2 = ols(q.y.values, q[["same", "am1", "m2"]].values, lags=24)
        b0, t0, r20 = ols(q.y.values, q[["am1", "m2"]].values, lags=24)
        pc = partial_corr(q, "same", "y", ["am1", "m2"])
        print(f"{name}: n={len(q)} same={b[1]:.3f}(t{t[1]:.1f}) am1={b[2]:.3f}(t{t[2]:.1f}) m2={b[3]:.3f}(t{t[3]:.1f}) "
              f"R2={r2:.3f} vs R2[am1,m2]={r20:.3f} partial_corr(same,y|am1,m2)={pc:.3f}")
    # sign hit: sign(same-hour lag) vs sign(am1) for D's hours 00-11
    m = pan.y != 0
    print(f"hours 00-11 sign hit: sign(s(D-1,h))={(np.sign(pan.same[m]) == np.sign(pan.y[m])).mean():.3f} "
          f"sign(am1)={(np.sign(pan.am1[m]) == np.sign(pan.y[m])).mean():.3f}")
    # residual autocorrelation within day: is s(D-1,h)-am1 informative for s(D,h)-mean?
    pan["dev_lag"] = pan.same - pan.am1
    pan["dev_y"] = pan.y - pan.am1
    print(f"corr(s(D-1,h)-am1, s(D,h)) = {pan.dev_lag.corr(pan.y):.3f}  (hour-FE demeaned: "
          f"{(pd_.same - pd_.am1).corr(pd_.y):.3f})")

    print("\n### Q4 regimes: sign of 3-day rolling mean (D-2..D) of daily means")
    for name, f_ in [("history", fh), ("history+live", fall)]:
        r3 = f_.y.rolling(3, min_periods=3).mean()
        if name == "history":
            rl = run_lengths(r3)
            nd = r3.notna().sum()
            print(f"history: days={nd} flips={len(rl) - 1} ({(len(rl) - 1) / nd * 365:.0f}/yr)")
            for sname, sg in [("positive", 1), ("negative", -1)]:
                L = rl[rl.sign == sg].len
                print(f"  {sname} regimes: n={len(L)} mean={L.mean():.1f}d median={L.median():.0f}d "
                      f"p75={L.quantile(.75):.0f}d p90={L.quantile(.9):.0f}d max={L.max()}d share_days={L.sum() / nd:.2f}")
            for y in (2023, 2024):
                rly = run_lengths(r3[r3.index.year == y])
                print(f"  {y}: flips={len(rly) - 1} pos mean={rly[rly.sign == 1].len.mean():.1f} "
                      f"neg mean={rly[rly.sign == -1].len.mean():.1f}")
            # daily sign persistence
            s = np.sign(f_.y.dropna())
            print(f"  daily-mean sign persistence P(sign D == sign D-1)={(s == s.shift()).iloc[1:].mean():.3f}, "
                  f"lag-2 {(s == s.shift(2)).iloc[2:].mean():.3f}")
            # hazard: P(regime continues one more day | already lasted k days)
            hz = []
            for k in (1, 2, 3, 5, 7, 10):
                hz.append(f"k={k}:{(rl.len > k).sum() / max((rl.len >= k).sum(), 1):.2f}")
            print("  P(continue | lasted k days):", " ".join(hz))
        else:
            seg = r3[r3.index >= "2024-12-20"]
            raw = f_.y[f_.y.index >= "2024-12-20"]
            print("live-period daily mean and 3d mean (NaN = incomplete day):")
            print(pd.DataFrame({"day_mean": raw.round(1), "roll3": seg.round(1)}).T.to_string())
            rl = run_lengths(seg[seg.index >= "2025-01-01"])
            print(rl.to_string(index=False))

    print("\n### Q5 live out-of-sample (days with complete D and complete D-1 morning)")
    flive = fall[fall.index >= "2025-01-01"]
    wl = wall
    print(fmt(table(flive, wl, preds, [("live", flive.index)])))
    dd = flive[["y", "am1", "m2", "m7"]].dropna()
    if len(dd) > 8:
        b, t, r2 = ols(dd.y.values, dd[["am1", "m2", "m7"]].values, lags=3)
        print(f"live y~am1+m2+m7: n={len(dd)} am1={b[1]:.3f}(t{t[1]:.1f}) m2={b[2]:.3f}(t{t[2]:.1f}) "
              f"m7={b[3]:.3f}(t{t[3]:.1f}) R2={r2:.3f}; partial_corr(am1,y|m2,m7)={partial_corr(dd, 'am1', 'y', ['m2', 'm7']):.3f}")
        # apply history-fitted coefficients
        hh_ = fh[["y", "am1", "m2", "m7"]].dropna()
        for cols in (["m2", "m7"], ["am1", "m2", "m7"], ["am1"]):
            b, _, _ = ols(hh_.y.values, hh_[cols].values)
            p = b[0] + dd[cols].values @ b[1:]
            Yt = np.sign(wl.loc[dd.index].values)
            Pt = np.repeat(np.sign(p)[:, None], 24, axis=1)
            mk = ~np.isnan(Yt) & (Yt != 0)
            print(f"history-fitted {'+'.join(cols)} on live: corr={np.corrcoef(p, dd.y)[0,1]:.3f} "
                  f"day_hit={sgn_hit(p, dd.y.values):.3f} hour_hit={(Pt[mk] == Yt[mk]).mean():.3f} n={len(dd)}")
        print("live per-day:", "\n", flive[["y", "am1", "full1", "m2"]].dropna(subset=["y"]).round(1).T.to_string())
    lagl = wl.shift(1)
    recs = [pd.DataFrame({"y": wl[h], "same": lagl[h], "am1": fall.am1}) for h in range(12)]
    pl = pd.concat(recs)
    pl = pl[pl.index >= "2025-01-01"].dropna()
    m = pl.y != 0
    print(f"live hours 00-11 n={len(pl)}: sign hit same-hour={(np.sign(pl.same[m]) == np.sign(pl.y[m])).mean():.3f} "
          f"am1={(np.sign(pl.am1[m]) == np.sign(pl.y[m])).mean():.3f}; partial_corr(same,y|am1)={partial_corr(pl, 'same', 'y', ['am1']):.3f}")


if __name__ == "__main__":
    main()
