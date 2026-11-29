"""sf_r9_slope diag: why the day-level slope of Ŝ on the realised day spread fell (hist ~0.94 -> live ~0.33), by component.

  .venv/bin/python -I research/sf_r9_slope/diag.py > research/sf_r9_slope/out_diag.txt
Reads data/sf_r9_slope/{hist,live}_hourly.parquet (build.py), data/dayside_leaders/{days_live,pred_live}.parquet.
Read-only, descriptive; no knob is fitted for use. CIs: OLS slope with Newey-West SE (lag 7 days), 95 % = ±1.96 SE.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
D = ROOT / "data/sf_r9_slope"
KS = ("wind", "solar", "load", "thermal")
PIECES = ["P_wind", "P_solar", "P_load", "P_thermal", "P_const", "rest", "ov", "drift", "th"]
HOURS = range(24) if "--h0623" not in sys.argv else range(6, 24)
SUF = "" if HOURS.start == 0 else "_h0623"


def nw(x, y, lag=7):
    """OLS y = a + b x; returns (b, se_nw, n)."""
    m = np.isfinite(x) & np.isfinite(y)
    x, y = np.asarray(x, float)[m], np.asarray(y, float)[m]
    n = len(x)
    if n < 20:
        return np.nan, np.nan, n
    X = np.column_stack([np.ones(n), x])
    XtXi = np.linalg.inv(X.T @ X)
    b = XtXi @ X.T @ y
    u = y - X @ b
    g = X * u[:, None]
    S = g.T @ g
    for L in range(1, lag + 1):
        w = 1 - L / (lag + 1)
        G = g[L:].T @ g[:-L]
        S += w * (G + G.T)
    V = XtXi @ S @ XtXi
    return b[1], np.sqrt(V[1, 1]), n


def fmt(b, se):
    return f"{b:+.2f} [{b - 1.96 * se:+.2f}, {b + 1.96 * se:+.2f}]"


def frozen_c() -> np.ndarray:
    from bot import _v2_core as core
    t_end = int(core.training_arrays()["t"].max()) + 1
    return core.fitted(t_end, True, 50.0)["c"]


def daily(H: pd.DataFrame, c: np.ndarray, src: str) -> pd.DataFrame:
    H = H[H.index.hour.isin(list(HOURS))].copy()
    print(f"{src}: hours with drift/th missing (set to 0, as the bot without the overlay): "
          f"{int(H.drift.isna().sum())}/{int(H.th.isna().sum())} of {len(H)}")
    H[["drift", "th"]] = H[["drift", "th"]].fillna(0.0)
    H["S"] = H[["v2", "ov", "drift", "th"]].sum(axis=1)
    for i, k in enumerate(KS):
        H[f"R_{k}"] = c[i + 1] * H[f"e_{k}"]
    H["R_res"] = H.spread - c[0] - H[[f"R_{k}" for k in KS]].sum(axis=1)
    cols = ["spread", "S", *PIECES, *[f"Pt_{k}" for k in KS], *[f"R_{k}" for k in KS], "R_res",
            *[f"e_{k}" for k in KS], *[f"eh_{k}" for k in KS]]
    cols += [c_ for c_ in H.columns if c_.startswith("kc_")] + [c_ for c_ in ("logged_v2r", "cap") if c_ in H.columns]
    H["day"] = H.index.floor("D")
    g = H.groupby("day")
    d = g[cols].mean()
    d["n"] = g.spread.count()
    d["nS"] = g.S.count()
    d = d[(d.n == len(HOURS)) & (d.nS == len(HOURS)) & d[[f"R_{k}" for k in KS]].notna().all(axis=1)]
    d = d.rename(columns={"spread": "y", "S": "shm"})
    if src == "hist":
        d["era"] = "hist"
    else:
        d["era"] = np.where(d.cap == 60, "live60", "live20")
    return d


def main():
    c = frozen_c()
    Hh = pd.read_parquet(D / "hist_hourly.parquet")
    Hl = pd.read_parquet(D / "live_hourly.parquet")
    dh = daily(Hh, c, "hist")
    dl = daily(Hl, c, "live")
    A = pd.concat([dh, dl]).sort_index()
    eras = ["hist", "live20", "live60"]
    print(f"window hours {HOURS.start:02d}-{HOURS.stop - 1:02d}; frozen structural c (end-of-archive): c0 {c[0]:+.2f}, "
          + ", ".join(f"{k} {c[i + 1]:+.2f} €/MWh per GW" for i, k in enumerate(KS)))
    for e in eras:
        x = A[A.era == e]
        print(f"{e}: {len(x)} days {x.index.min().date()}..{x.index.max().date()}")
    x = dl.dropna(subset=["logged_v2r"])
    print(f"live rebuilt Ŝ vs logged Ŝ (day mean): corr {np.corrcoef(x.shm, x.logged_v2r)[0, 1]:.3f}, n {len(x)}, "
          f"slope y|logged {nw(x.logged_v2r.values, x.y.values)[0]:+.2f} vs y|rebuilt {nw(x.shm.values, x.y.values)[0]:+.2f}")

    # ---- 0. headline slope
    print("\n== 0. slope y on day-mean Ŝ (NW 95 % CI), corr")
    for e in eras:
        x = A[A.era == e]
        b, se, n = nw(x.shm.values, x.y.values)
        print(f"{e:7s} n {n:3d}  slope {fmt(b, se)}  corr {np.corrcoef(x.shm, x.y)[0, 1]:+.3f}  sd(shm) {x.shm.std():.2f}  sd(y) {x.y.std():.2f}")

    # ---- 1. per-component calibration: realised R_k on its own gate term
    print("\n== 1a. realised component R_k = c_k·e_k on its own gate term inside Ŝ (P_k = g·c_k·ê_k)  [ideal = 1/g·… see 1b]")
    print("comp    | " + " | ".join(f"{e:^30s}" for e in eras))
    for k in KS:
        row = []
        for e in eras:
            x = A[A.era == e]
            b, se, n = nw(x[f"P_{k}"].values, x[f"R_{k}"].values)
            row.append(f"{fmt(b, se):>22s} c{np.corrcoef(x[f'P_{k}'], x[f'R_{k}'])[0, 1]:+.2f}")
        print(f"{k:7s} | " + " | ".join(row))
    print("\n== 1b. raw forecast calibration: realised imbalance e_k (GW) on predicted ê_k (GW), day means [ideal 1]")
    print("comp    | " + " | ".join(f"{e:^30s}" for e in eras) + " | sd(ê) h/l20/l60")
    for k in KS:
        row = []
        for e in eras:
            x = A[A.era == e]
            b, se, n = nw(x[f"eh_{k}"].values, x[f"e_{k}"].values)
            row.append(f"{fmt(b, se):>22s} c{np.corrcoef(x[f'eh_{k}'], x[f'e_{k}'])[0, 1]:+.2f}")
        sds = "/".join(f"{A[A.era == e][f'eh_{k}'].std():.2f}" for e in eras)
        print(f"{k:7s} | " + " | ".join(row) + f" | {sds}")
    print("\n== 1c. price mapping: OLS of y on realised e_k (day means), per era  [c_k €/MWh per GW; frozen hourly c in header]")
    for e in eras:
        x = A[A.era == e]
        X = np.column_stack([np.ones(len(x))] + [x[f"e_{k}"] for k in KS])
        b, *_ = np.linalg.lstsq(X, x.y.values, rcond=None)
        r2 = 1 - ((x.y.values - X @ b) ** 2).sum() / ((x.y - x.y.mean()) ** 2).sum()
        print(f"{e:7s} c0 {b[0]:+6.2f}  " + "  ".join(f"{k} {b[i + 1]:+6.2f}" for i, k in enumerate(KS)) + f"  R² {r2:.2f}")
    print("\n== 1d. krejzac components (live only) on the matching gate term P_k; residual on (P_const+rest+ov+drift+th)")
    for k in (*KS, "residual"):
        row = []
        for e in ("live20", "live60"):
            x = A[A.era == e]
            p = x[f"P_{k}"] if k != "residual" else x[["P_const", "rest", "ov", "drift", "th"]].sum(axis=1)
            b, se, n = nw(p.values, x[f"kc_{k}"].values)
            row.append(f"{e} {fmt(b, se)} c{np.corrcoef(p, x[f'kc_{k}'])[0, 1]:+.2f}")
        print(f"{k:8s} | " + " | ".join(row))
    x = A[A.era != "hist"]
    print("krejzac vs model-structural realised component, live day means: " + ", ".join(
        f"{k} corr {np.corrcoef(x[f'kc_{k}'], x[f'R_{k}'])[0, 1]:+.2f} slope {nw(x[f'R_{k}'].values, x[f'kc_{k}'].values)[0]:+.2f}" for k in KS))

    # ---- 2. decomposition of the slope
    comps = [*[f"R_{k}" for k in KS], "R_res"]
    print("\n== 2a. slope(y|shm) = Σ_j cov(R_j, shm)/var(shm)  (by REALISED component; exact)")
    print("era     | total | " + " | ".join(f"{c_:>8s}" for c_ in comps))
    contrib = {}
    for e in eras:
        x = A[A.era == e]
        v = x.shm.var()
        cc = {c_: np.cov(x[c_], x.shm)[0, 1] / v for c_ in comps}
        contrib[e] = cc
        print(f"{e:7s} | {sum(cc.values()):+.2f} | " + " | ".join(f"{cc[c_]:+8.2f}" for c_ in comps))
    for e in ("live20", "live60"):
        print(f"Δ {e}-hist | {sum(contrib[e].values()) - sum(contrib['hist'].values()):+.2f} | "
              + " | ".join(f"{contrib[e][c_] - contrib['hist'][c_]:+8.2f}" for c_ in comps))
    # bootstrap CIs (moving blocks of 14 d) on contributions and on their drop
    rng = np.random.default_rng(0)

    def boot(x, B=1000, blk=14):
        n = len(x)
        out = []
        idx0 = np.arange(n)
        for _ in range(B):
            st = rng.integers(0, n - blk, size=n // blk + 1)
            ix = np.concatenate([idx0[s:s + blk] for s in st])[:n]
            xx = x.iloc[ix]
            v = xx.shm.var()
            out.append([np.cov(xx[c_], xx.shm)[0, 1] / v for c_ in comps])
        return np.array(out)
    bs = {e: boot(A[A.era == e]) for e in eras}
    print("block-bootstrap 95 % CI of contribution (14-d blocks, 1000 reps):")
    for e in eras:
        lo, hi = np.percentile(bs[e], [2.5, 97.5], axis=0)
        print(f"{e:7s} | " + " | ".join(f"{c_} [{l:+.2f},{h:+.2f}]" for c_, l, h in zip(comps, lo, hi)))
    for e in ("live20", "live60"):
        dd = bs[e] - bs["hist"]
        lo, hi = np.percentile(dd, [2.5, 97.5], axis=0)
        print(f"Δ{e}  | " + " | ".join(f"{c_} [{l:+.2f},{h:+.2f}]" for c_, l, h in zip(comps, lo, hi)))

    print("\n== 2b. slope(y|shm) = Σ_j cov(y, P_j)/var(shm)  (by Ŝ PIECE; exact).  var share = cov(P_j, shm)/var(shm) (Σ=1);"
          " piece calib = cov(y,P_j)/var(P_j)")
    print("era     | " + " | ".join(f"{p:>9s}" for p in PIECES))
    for e in eras:
        x = A[A.era == e]
        v = x.shm.var()
        print(f"{e:7s} contrib | " + " | ".join(f"{np.cov(x.y, x[p])[0, 1] / v:+9.2f}" for p in PIECES))
        print(f"{e:7s} var sh  | " + " | ".join(f"{np.cov(x[p], x.shm)[0, 1] / v:+9.2f}" for p in PIECES))
        print(f"{e:7s} calib   | " + " | ".join(
            (f"{nw(x[p].values, x.y.values)[0]:+9.2f}" if x[p].std() > 1e-6 else f"{'—':>9s}") for p in PIECES))
        print(f"{e:7s} sd(P)   | " + " | ".join(f"{x[p].std():9.2f}" for p in PIECES))

    print("\n== 2c. cross matrix cov(R_i, P_j)/var(shm), main cells (wind/solar/load/res × P_wind/P_solar/P_load/rest/ov/drift)")
    pj = ["P_wind", "P_solar", "P_load", "P_thermal", "rest", "ov", "drift", "th"]
    for e in eras:
        x = A[A.era == e]
        v = x.shm.var()
        print(f"-- {e}")
        print("        " + " ".join(f"{p:>9s}" for p in pj))
        for r in comps:
            print(f"{r:7s} " + " ".join(f"{np.cov(x[r], x[p])[0, 1] / v:+9.2f}" for p in pj))

    # ---- 3. time shape
    print("\n== 3. rolling slopes (60-day window, non-overlapping steps of 30 days) — y|shm, R_wind|shm contrib, R_wind|P_wind, e_wind|ê_wind")
    A = A.asfreq("D") if False else A
    days = A.index
    print("window end  | era    | n  | y|shm | contrib wind | contrib res | contrib solar | R_w|P_w | e_w|ê_w | sd(shm)")
    rows = []
    for end in pd.date_range(days.min() + pd.Timedelta(days=60), days.max(), freq="30D"):
        x = A[(A.index > end - pd.Timedelta(days=60)) & (A.index <= end)]
        if len(x) < 40:
            continue
        v = x.shm.var()
        r = dict(end=end.date(), era=x.era.mode()[0], n=len(x), s=nw(x.shm.values, x.y.values)[0],
                 cw=np.cov(x.R_wind, x.shm)[0, 1] / v, cr=np.cov(x.R_res, x.shm)[0, 1] / v,
                 cs=np.cov(x.R_solar, x.shm)[0, 1] / v,
                 rw=nw(x.P_wind.values, x.R_wind.values)[0], ew=nw(x.eh_wind.values, x.e_wind.values)[0], sd=x.shm.std())
        rows.append(r)
        print(f"{r['end']} | {r['era']:6s} | {r['n']:2d} | {r['s']:+.2f} | {r['cw']:+.2f} | {r['cr']:+.2f} | {r['cs']:+.2f} | "
              f"{r['rw']:+.2f} | {r['ew']:+.2f} | {r['sd']:.2f}")
    pd.DataFrame(rows).to_csv(ROOT / f"research/sf_r9_slope/rolling60{SUF}.csv", index=False)

    # single break scan on y = a + b·shm over the joined series (hist + live), 15 % trimming
    x = A.dropna(subset=["shm", "y"])
    n = len(x)
    best = None
    sx, sy = x.shm.values, x.y.values

    def ssr(xx, yy):
        X = np.column_stack([np.ones(len(xx)), xx])
        b, *_ = np.linalg.lstsq(X, yy, rcond=None)
        return ((yy - X @ b) ** 2).sum()
    s0 = ssr(sx, sy)
    res = []
    for i in range(int(0.15 * n), int(0.85 * n)):
        s = ssr(sx[:i], sy[:i]) + ssr(sx[i:], sy[i:])
        F = (s0 - s) / 2 / (s / (n - 4))
        res.append((F, i))
    F, i = max(res)
    bd = x.index[i]
    print(f"\nsup-F single break (intercept+slope): {bd.date()} F {F:.1f} (Andrews 5 % crit ≈ 11.7 for 2 params, 15 % trim)")
    for lab, xx in (("pre", x.iloc[:i]), ("post", x.iloc[i:])):
        b, se, nn = nw(xx.shm.values, xx.y.values)
        print(f"  {lab}: n {nn} slope {fmt(b, se)}")
    # also F at the hist/live boundary
    j = int((x.index < pd.Timestamp("2025-01-01", tz="UTC")).sum())
    s = ssr(sx[:j], sy[:j]) + ssr(sx[j:], sy[j:])
    print(f"F at hist/live boundary (2025-01-10): {(s0 - s) / 2 / (s / (n - 4)):.1f}")
    # within-segment trend of the slope: interaction shm·t in each era
    for e in eras:
        xx = A[A.era == e]
        tt = (xx.index - xx.index.min()).days.values / 365.0
        X = np.column_stack([np.ones(len(xx)), xx.shm, xx.shm * tt, tt])
        b, *_ = np.linalg.lstsq(X, xx.y.values, rcond=None)
        u = xx.y.values - X @ b
        V = np.linalg.inv(X.T @ X) * u.var()
        print(f"{e:7s} slope drift within era: d slope/d yr {b[2]:+.2f} (t {b[2] / np.sqrt(V[2, 2]):+.2f}, iid SE)")
    A.to_parquet(D / f"daily{SUF}.parquet")


if __name__ == "__main__":
    main()
