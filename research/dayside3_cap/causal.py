"""dayside3_cap P1–P4: pre-registered out-of-era test of R_res ≈ −κ·cap·shm (see README).

  nice .venv/bin/python -I research/dayside3_cap/causal.py > research/dayside3_cap/out_causal.txt
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "data/dayside3_cap"
FRESH = pd.Timestamp("2026-08-26", tz="UTC")
RNG = np.random.default_rng(7)
NB = 2000


def era_of(df: pd.DataFrame) -> pd.Series:
    e = df.era.astype(str).copy()
    e[(e == "60") & (df.day >= FRESH)] = "60f"
    e[e == "60"] = "60a"
    return e


def slope(x, y):
    m = np.isfinite(x) & np.isfinite(y)
    x, y = x[m], y[m]
    if len(x) < 5:
        return np.nan
    xc = x - x.mean()
    return float(xc @ (y - y.mean()) / (xc @ xc))


def boot_days(days: np.ndarray, f, nb=NB):
    """Day-block bootstrap of statistic f(index array of days)."""
    u = np.unique(days)
    out = np.empty(nb)
    for i in range(nb):
        out[i] = f(RNG.choice(u, len(u), replace=True))
    return out


def daily(H: pd.DataFrame) -> pd.DataFrame:
    h = H[(H.hour >= 6) & H.S.notna() & H.R_res.notna()].copy()
    h["sgnS"] = np.sign(h.S)
    g = h.groupby("day")
    d = g.agg(shm=("S", "mean"), R=("R_res", "mean"), y=("spread", "mean"), n=("S", "size"), era=("era", "first"),
              cap=("cap", "first"))
    d = d[d.n >= 17]
    sd = np.sign(d.shm).reindex(h.day).to_numpy()
    h["agree"] = h.sgnS.to_numpy() == sd
    d["cons"] = h.groupby("day").agree.mean().reindex(d.index)
    d["era"] = era_of(d.assign(day=d.index))
    return d, h


def p1(d: pd.DataFrame, col_x="shm", col_y="R", label="daily"):
    print(f"\n### P1 {label}: slope of {col_y} on {col_x} by era, field model b_e = b_hist − κ·cap")
    by = {}
    for e in ["hist", "20", "60a", "60f", "180"]:
        x = d[d.era == e]
        if len(x) < 5:
            continue
        b = slope(x[col_x].to_numpy(), x[col_y].to_numpy())
        bs = boot_days(x.index.to_numpy(), lambda s, x=x: slope(x.loc[s, col_x].to_numpy(), x.loc[s, col_y].to_numpy()))
        by[e] = (b, bs)
        print(f"  {e:4s} n {len(x):4d}  b {b:+.3f}  95% [{np.percentile(bs, 2.5):+.3f}, {np.percentile(bs, 97.5):+.3f}]")
    bh, bh_s = by["hist"]
    b20, b20_s = by["20"]
    k = (bh - b20) / 20
    k_s = (bh_s - b20_s) / 20
    print(f"  κ̂ (20 MW only, hist anchor) = {k:.5f}/MW  95% [{np.percentile(k_s, 2.5):.5f}, {np.percentile(k_s, 97.5):.5f}]")
    res = {}
    for e, cap in [("60a", 60), ("60f", 60), ("180", 180)]:
        pred = bh - cap * k
        ps = bh_s - cap * k_s
        lo, hi = np.percentile(ps, [2.5, 97.5])
        if e in by:
            ob = by[e][0]
            inside = lo <= ob <= hi
            res[e] = inside
            z = (ob - pred) / np.sqrt(np.var(ps) + np.var(by[e][1]))
            print(f"  predict {e:4s}: b̂ {pred:+.3f} [{lo:+.3f}, {hi:+.3f}]  observed {ob:+.3f}  inside={inside}  z(obs−pred) {z:+.2f}")
        else:
            print(f"  predict {e:4s}: b̂ {pred:+.3f} [{lo:+.3f}, {hi:+.3f}]  (no data)")
    k0 = -b20 / 20
    print(f"  sensitivity anchor b0=0: κ̂0 {k0:.5f}, predict 60 {-60 * k0:+.3f}, 180 {-180 * k0:+.3f}")
    return k, res, by


def p3(d: pd.DataFrame, h: pd.DataFrame):
    print("\n### P3 where: signed residual m = mean(sign(shm)·R), δ = m_e − m_hist")
    d = d.copy()
    d["sR"] = np.sign(d.shm) * d.R
    live = d[d.era != "hist"]
    q = np.percentile(live.shm.abs(), [100 / 3, 200 / 3])
    d["ter"] = np.digitize(d.shm.abs(), q)
    mh = d[d.era == "hist"].sR.mean()
    print(f"  |shm| tercile cut points (pooled live) {q.round(2)}; hist m {mh:+.2f}")
    rows = []
    for e in ["hist", "20", "60a", "60f", "180"]:
        x = d[d.era == e]
        if len(x) < 5:
            continue
        r = {"era": e, "n": len(x)}
        for t in range(3):
            xt = x[x.ter == t]
            mhist_t = d[(d.era == "hist") & (d.ter == t)].sR.mean()
            r[f"T{t + 1} δ"] = xt.sR.mean() - mhist_t
            r[f"T{t + 1} n"] = len(xt)
            r[f"T{t + 1} slope"] = slope(xt.shm.to_numpy(), xt.R.to_numpy())
        rows.append(r)
    print(pd.DataFrame(rows).round(3).to_string(index=False))
    mc = live.cons.median()
    d["hic"] = d.cons >= mc
    print(f"  consensus split at pooled live median {mc:.3f}")
    rows = []
    for e in ["hist", "20", "60a", "60f", "180"]:
        x = d[d.era == e]
        if len(x) < 5:
            continue
        r = {"era": e}
        for lab, m in [("low", ~x.hic), ("high", x.hic)]:
            mhist = d[(d.era == "hist") & (d.hic == (lab == "high"))].sR.mean()
            xs = x[m]
            r[f"{lab} n"] = len(xs)
            r[f"{lab} δ"] = xs.sR.mean() - mhist
            r[f"{lab} slope"] = slope(xs.shm.to_numpy(), xs.R.to_numpy())
        # δ per € of |shm| (normalises the consensus/|shm| correlation)
        rows.append(r)
    print(pd.DataFrame(rows).round(3).to_string(index=False))
    # controlled: regress sR on |shm| and cons jointly per era
    print("  joint OLS per era: sR ~ 1 + |shm| + cons (coef, t)")
    for e in ["hist", "20", "60a", "60f", "180"]:
        x = d[d.era == e]
        if len(x) < 10:
            continue
        X = np.column_stack([np.ones(len(x)), x.shm.abs(), x.cons])
        b, *_ = np.linalg.lstsq(X, x.sR.to_numpy(), rcond=None)
        r = x.sR.to_numpy() - X @ b
        se = np.sqrt(np.diag(np.linalg.inv(X.T @ X)) * (r @ r) / (len(x) - 3))
        print(f"    {e:4s} |shm| {b[1]:+.3f} (t {b[1] / se[1]:+.2f})  cons {b[2]:+.2f} (t {b[2] / se[2]:+.2f})")
    print("  hourly: signed by sign(Ŝ_h), hours agreeing vs disagreeing with the day sign: mean sign(Ŝ_h)·R_res_h")
    h = h.copy()
    h["era"] = era_of(h)
    h["sRh"] = np.sign(h.S) * h.R_res
    tab = h.groupby(["era", "agree"]).sRh.agg(["mean", "size"]).unstack()
    print(tab.round(2).to_string())
    print("  (field impact via hourly signals: both negative and scaling with cap; via a day-level field bet: agreeing hours"
          " negative, disagreeing hours positive)")


def p2(h: pd.DataFrame):
    print("\n### P2 hourly: slope R_res_h on Ŝ_h, pooled and within-day")
    h = h.copy()
    h["era"] = era_of(h)
    h["Sw"] = h.S - h.groupby("day").S.transform("mean")
    h["Rw"] = h.R_res - h.groupby("day").R_res.transform("mean")
    for xc, yc, lab in [("S", "R_res", "pooled"), ("Sw", "Rw", "within-day")]:
        by = {}
        for e in ["hist", "20", "60a", "60f", "180"]:
            x = h[h.era == e]
            if len(x) < 50:
                continue
            g = x.groupby("day")
            idx = {k: v for k, v in g.indices.items()}
            X, Y = x[xc].to_numpy(), x[yc].to_numpy()
            b = slope(X, Y)

            def f(s, X=X, Y=Y, idx=idx):
                ii = np.concatenate([idx[k] for k in s])
                return slope(X[ii], Y[ii])
            bs = boot_days(np.array(list(idx)), f, nb=500)
            by[e] = (b, bs)
        k = (by["hist"][0] - by["20"][0]) / 20
        ks = (by["hist"][1] - by["20"][1]) / 20
        line = "  ".join(f"{e} {v[0]:+.3f}" for e, v in by.items())
        print(f"  {lab:10s}: {line} | κ̂ {k:.5f}")
        for e in ["60a", "60f", "180"]:
            ps = by["hist"][1] - (180 if e == "180" else 60) * ks
            pred = by["hist"][0] - (180 if e == "180" else 60) * k
            lo, hi = np.percentile(ps, [2.5, 97.5])
            ob = by[e][0] if e in by else np.nan
            print(f"     predict {e}: {pred:+.3f} [{lo:+.3f}, {hi:+.3f}] observed {ob:+.3f} inside={lo <= ob <= hi}")


def p4(d: pd.DataFrame, h: pd.DataFrame):
    print("\n### P4 field volume: decoded crowd net (other teams' filled MW) as regressor")
    cr = pd.read_parquet(D / "crowd.parquet")
    h = h.copy()
    h["era"] = era_of(h)
    h = h.join(cr[["crowd", "net", "gbuy", "gsell"]], how="inner")
    h = h[h.hour >= 6]
    print("  crowd coverage by era (hours):", h.groupby("era").size().to_dict())
    print("  crowd net per era: sd, mean, slope crowd|Ŝ_h (MW per €), corr(crowd, Ŝ_h), gross buy+sell mean")
    for e, x in h.groupby("era"):
        print(f"    {e:4s} sd {x.crowd.std():6.1f} mean {x.crowd.mean():+7.1f} slope {slope(x.S.to_numpy(), x.crowd.to_numpy()):+6.2f} "
              f"corr {np.corrcoef(x.S, x.crowd)[0, 1]:+.3f} gross {(x.gbuy - x.gsell).mean():6.1f}")
    # K from 20 MW era, hourly
    ests = {}
    for e, x in h.groupby("era"):
        idx = x.groupby("day").indices
        C, R = x.crowd.to_numpy(), x.R_res.to_numpy()
        k = -slope(C, R)
        ks = -boot_days(np.array(list(idx)), lambda s: slope(C[np.concatenate([idx[q] for q in s])],
                                                             R[np.concatenate([idx[q] for q in s])]), nb=1000)
        # within-day
        Cw = C - x.groupby("day").crowd.transform("mean").to_numpy()
        Rw = R - x.groupby("day").R_res.transform("mean").to_numpy()
        ests[e] = (k, ks)
        print(f"  K̂ hourly {e:4s}: {k * 1000:+.1f} €/MWh per GW  95% [{np.percentile(ks, 2.5) * 1000:+.1f}, "
              f"{np.percentile(ks, 97.5) * 1000:+.1f}]  within-day {-slope(Cw, Rw) * 1000:+.1f}  "
              f"controlling Ŝ_h: {-np.linalg.lstsq(np.column_stack([np.ones(len(C)), C, x.S]), R, rcond=None)[0][1] * 1000:+.1f}")
    # day level: predicted 60 MW R contribution from K20
    dd = h.groupby("day").agg(crowd=("crowd", "mean"), shm=("S", "mean"), R=("R_res", "mean"), n=("S", "size"),
                              era=("era", "first"))
    dd = dd[dd.n >= 17]
    bh = slope(d[d.era == "hist"].shm.to_numpy(), d[d.era == "hist"].R.to_numpy())
    k20, k20s = ests["20"]
    print(f"  day-level prediction b̂_e = b_hist − K̂20·cov(crowd_D, shm)/var(shm)  (b_hist {bh:+.3f})")
    for e in ["20", "60a", "60f", "180"]:
        x = dd[dd.era == e]
        if len(x) < 5:
            continue
        cs = slope(x.shm.to_numpy(), x.crowd.to_numpy())
        pred = bh - k20 * cs
        ps = bh - k20s * cs
        ob = slope(x.shm.to_numpy(), x.R.to_numpy())
        obs = boot_days(x.index.to_numpy(), lambda s, x=x: slope(x.loc[s, "shm"].to_numpy(), x.loc[s, "R"].to_numpy()), nb=1000)
        lo, hi = np.percentile(ps, [2.5, 97.5])
        kd = -slope(x.crowd.to_numpy(), x.R.to_numpy())
        print(f"    {e:4s} n {len(x):3d} crowd|shm {cs:+6.1f} MW/€  b̂ {pred:+.3f} [{lo:+.3f}, {hi:+.3f}]  observed {ob:+.3f} "
              f"[{np.percentile(obs, 2.5):+.3f}, {np.percentile(obs, 97.5):+.3f}]  inside={lo <= ob <= hi}  day-K̂ {kd * 1000:+.1f}/GW")
    # P4b (added after P1–P4, descriptive): mediation. If the field position carries the effect, R_D ~ shm + crowd_D
    # should give a shm coefficient back near the zero-team level (b_hist) in every era, and a crowd coefficient stable
    # across eras (dose-response inside one cap, the only within-cap variation we have).
    print("  P4b mediation, day level: R_D = a + b·shm + c·crowd_D  (b, t | −c per GW, t)")
    for e in ["20", "60a", "60f"]:
        x = dd[dd.era == e]
        X = np.column_stack([np.ones(len(x)), x.shm, x.crowd])
        b, *_ = np.linalg.lstsq(X, x.R.to_numpy(), rcond=None)
        r = x.R.to_numpy() - X @ b
        se = np.sqrt(np.diag(np.linalg.inv(X.T @ X)) * (r @ r) / (len(x) - 3))
        print(f"    {e:4s} b_shm {b[1]:+.3f} (t {b[1] / se[1]:+.2f})  K {-b[2] * 1000:+.1f}/GW (t {-b[2] / se[2]:+.2f})")
    # within 60 MW: does the R|shm slope deepen on days when the field is more responsive (|crowd| high for its shm)?
    x = dd[dd.era.isin(["60a", "60f"])].copy()
    x["resp"] = x.crowd / x.shm.where(x.shm.abs() > 3)
    x = x.dropna(subset=["resp"])
    med = x.resp.median()
    for lab, m in [("low field response", x.resp < med), ("high field response", x.resp >= med)]:
        xs = x[m]
        print(f"    60 MW {lab:20s} n {len(xs):3d} crowd/shm median {xs.resp.median():+5.1f} MW/€  slope R|shm "
              f"{slope(xs.shm.to_numpy(), xs.R.to_numpy()):+.3f}")
    return ests


def main():
    H = pd.read_parquet(D / "hourly.parquet")
    d, h = daily(H)
    print("days per era:", d.era.value_counts().to_dict())
    print("sd shm / sd R per era:", d.groupby("era").agg(sd_shm=("shm", "std"), sd_R=("R", "std"), mean_R=("R", "mean")).round(2).to_dict("index"))
    k, res, by = p1(d)
    # sensitivity: 20 MW without July 2025; diag Ŝ on the overlap
    d2 = d[~((d.era == "20") & (d.index >= pd.Timestamp("2025-07-01", tz="UTC")))]
    p1(d2, label="daily, 20 MW without July 2025")
    # also slope y|shm by era, for reference
    print("\n  reference slope y|shm by era: " + "  ".join(
        f"{e} {slope(x.shm.to_numpy(), x.y.to_numpy()):+.3f}" for e, x in d.groupby("era")))
    p2(h)
    p3(d, h)
    p4(d, h)
    d.to_parquet(D / "daily.parquet")


if __name__ == "__main__":
    main()
