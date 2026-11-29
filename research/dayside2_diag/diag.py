"""dayside2_diag diagnostics on data/dayside2_diag/{hist,live}_hourly.parquet (build.py). Descriptive only.

  nice .venv/bin/python -I research/dayside2_diag/diag.py > research/dayside2_diag/out_diag.txt
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot import _v2_core as core  # noqa: E402

D = ROOT / "data/dayside2_diag"
KS = ["solar", "wind", "load", "thermal"]
C_FROZEN = None
PIECES = ["P_wind", "P_solar", "P_load", "P_thermal", "P_const", "rest", "ov", "drift", "th"]


def daily(H: pd.DataFrame, c: np.ndarray) -> pd.DataFrame:
    H = H[H.index.hour >= 6].copy()
    H["S"] = H[PIECES].sum(axis=1)
    for i, k in enumerate(KS):
        H[f"R_{k}"] = c[i + 1] * H[f"e_{k}"]
    H["R_res"] = H.spread - c[0] - H[[f"R_{k}" for k in KS]].sum(axis=1)
    cols = PIECES + ["S", "spread"] + [f"R_{k}" for k in KS] + ["R_res"] + [f"Pt_{k}" for k in KS] + \
        [f"e_{k}" for k in KS] + [f"eh_{k}" for k in KS] + [c_ for c_ in H.columns if c_.startswith("kc_")]
    g = H.groupby(H.index.floor("D"))
    d = g[cols].mean()
    d["n"] = g.spread.count()
    if "cap" in H:
        d["cap"] = g.cap.first()
    d = d[(d.n >= 17) & d.S.notna()]
    return d.rename(columns={"spread": "y", "S": "shm"})


def ols(x, y):
    m = np.isfinite(x) & np.isfinite(y)
    x, y = x[m], y[m]
    X = np.column_stack([np.ones(len(x)), x])
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ b
    se = np.sqrt(e @ e / (len(x) - 2) / ((x - x.mean()) ** 2).sum())
    return b[1], b[1] / se, len(x)


def cs(a, b, v):  # cov(a, b)/v
    m = np.isfinite(a) & np.isfinite(b)
    return np.cov(a[m], b[m])[0, 1] / v


def era_report(lab: str, d: pd.DataFrame, kc: bool) -> dict:
    print(f"\n=== {lab}: n={len(d)} days, {d.index.min().date()}..{d.index.max().date()}")
    y, s = d.y.to_numpy(), d.shm.to_numpy()
    v = np.var(s, ddof=1)
    b, t, n = ols(s, y)
    print(f"slope y|shm {b:+.3f} (t {t:+.2f}); sd shm {np.sqrt(v):.2f}, sd y {y.std():.2f}, corr {np.corrcoef(s, y)[0,1]:+.3f}")
    out = {"slope": b}
    # (a) by realised component: slope = Σ cov(R_k, shm)/var(shm)
    print("realised component contributions to slope y|shm (cov(R_k, shm)/var shm):")
    parts = {}
    for k in [f"R_{k}" for k in KS] + ["R_res"]:
        parts[k] = cs(d[k].to_numpy(), s, v)
    print("  " + "  ".join(f"{k} {x:+.3f}" for k, x in parts.items()) + f"  | sum {sum(parts.values()):+.3f}")
    out.update(parts)
    # (b) by Ŝ piece: slope = Σ_j cov(y, P_j)/var(shm); also var share and own slope y|P_j
    print("Ŝ piece: mean, sd, var share cov(P_j, shm)/var shm, contribution cov(y, P_j)/var shm, slope y|P_j (t)")
    for p in PIECES:
        x = d[p].to_numpy()
        if np.nanstd(x) < 1e-9:
            continue
        bp, tp, _ = ols(x, y)
        print(f"  {p:9s} mean {np.nanmean(x):+6.2f} sd {np.nanstd(x):5.2f} share {cs(x, s, v):+.3f} contrib {cs(y, x, v):+.3f} slope {bp:+.3f} ({tp:+.2f})")
        out[f"c_{p}"] = cs(y, x, v)
        out[f"sh_{p}"] = cs(x, s, v)
    # (c) cross matrix cov(R_k, P_j)/var shm for the structural pieces
    print("matrix cov(R_k, P_j)/var shm (rows realised, cols Ŝ pieces):")
    pj = ["P_wind", "P_solar", "P_load", "P_thermal", "rest", "ov", "drift"]
    print("           " + " ".join(f"{p:>9s}" for p in pj))
    for k in [f"R_{k}" for k in KS] + ["R_res"]:
        print(f"  {k:8s} " + " ".join(f"{cs(d[k].to_numpy(), d[p].to_numpy(), v):+9.3f}" for p in pj))
    # (d) own forecast calibration: R_k on raw Pt_k and e_k on eh_k
    print("daily calibration of each structural forecast: slope R_k|Pt_k (t), corr; slope e_k|ê_k; sd(Pt_k), sd(R_k)")
    for k in KS:
        bk, tk, _ = ols(d[f"Pt_{k}"].to_numpy(), d[f"R_{k}"].to_numpy())
        be, te, _ = ols(d[f"eh_{k}"].to_numpy(), d[f"e_{k}"].to_numpy())
        print(f"  {k:8s} R|Pt {bk:+.3f} ({tk:+.2f}) corr {d[[f'Pt_{k}', f'R_{k}']].corr().iloc[0,1]:+.3f} | e|ê {be:+.3f} ({te:+.2f}) | "
              f"sd Pt {d[f'Pt_{k}'].std():5.2f} sd R {d[f'R_{k}'].std():5.2f}")
        out[f"cal_{k}"] = bk
    # (e) price mapping per era: OLS daily y on realised e_k
    E = np.column_stack([np.ones(len(d))] + [d[f"e_{k}"].to_numpy() for k in KS])
    m = np.isfinite(E).all(1) & np.isfinite(y)
    cc, *_ = np.linalg.lstsq(E[m], y[m], rcond=None)
    r2 = 1 - ((y[m] - E[m] @ cc) ** 2).sum() / ((y[m] - y[m].mean()) ** 2).sum()
    print("daily price map y ~ e_k (€/MWh per GW): " + " ".join(f"{k} {x:+.2f}" for k, x in zip(["c0"] + KS, cc)) + f"  R2 {r2:.2f}")
    Ef = E[:, 1:]
    mapshift = Ef @ (cc[1:] - C_FROZEN[1:])           # (c_era − c_frozen)·e
    res_era = y - E @ cc                               # residual after the era's own map
    out["R_res_map"] = cs(mapshift, s, v)
    out["R_res_era"] = cs(res_era, s, v)
    print(f"R_res split: map-shift part (c_era−c_frozen)·e contrib {out['R_res_map']:+.3f}; residual after era map contrib "
          f"{out['R_res_era']:+.3f}; sd residual after era map {np.nanstd(res_era):.2f}; corr(res_era, shm) {np.corrcoef(res_era[m], s[m])[0,1]:+.3f}")
    # structural (c_era·e) vs shm pieces: which Ŝ pieces carry the R_res relation
    print("  cov(R_res_era, P_j)/var shm: " + " ".join(f"{p} {cs(res_era, d[p].to_numpy(), v):+.3f}" for p in ["P_wind", "P_solar", "P_load", "rest", "ov", "drift", "th"]))
    if kc:
        print("krejzac components (06–23 daily mean): contribution cov(kc_k, shm)/var shm, slope kc_k|P_k-match (t)")
        mp = {"wind": "P_wind", "solar": "P_solar", "load": "P_load", "thermal": "P_thermal", "residual": None}
        acc = 0
        for k, p in mp.items():
            x = d[f"kc_{k}"].to_numpy()
            c_ = cs(x, s, v); acc += c_
            extra = ""
            if p:
                bk, tk, _ = ols(d[f"Pt_{p[2:]}"].to_numpy(), x)
                extra = f" | kc_{k}|Pt_{p[2:]} {bk:+.3f} ({tk:+.2f}) corr {np.corrcoef(d[f'Pt_{p[2:]}'], np.nan_to_num(x))[0,1]:+.3f}"
            print(f"  kc_{k:8s} contrib {c_:+.3f} sd {np.nanstd(x):5.2f}{extra}")
            out[f"kc_{k}"] = c_
        print(f"  sum {acc:+.3f}; corr(kc sum, y) {np.corrcoef(d[[f'kc_{k}' for k in mp]].sum(axis=1), d.y)[0,1]:+.3f}")
        for k in ["wind", "solar", "load"]:
            print(f"  corr(kc_{k}, R_{k}) {d[[f'kc_{k}', f'R_{k}']].corr().iloc[0,1]:+.3f}")
    return out


def roll(d: pd.DataFrame, xcol: str, ycol: str, w: int) -> pd.Series:
    out = {}
    for i in range(w, len(d) + 1):
        x = d.iloc[i - w:i]
        m = x[[xcol, ycol]].dropna()
        if len(m) > w * 0.7:
            out[x.index[-1]] = np.polyfit(m[xcol], m[ycol], 1)[0]
    return pd.Series(out)


def break_scan(d: pd.DataFrame, lab: str) -> None:
    x, y = d.shm.to_numpy(), d.y.to_numpy()
    n = len(d)
    t = np.arange(n) / n

    def ssr(X):
        b, *_ = np.linalg.lstsq(X, y, rcond=None)
        return ((y - X @ b) ** 2).sum()
    s0 = ssr(np.column_stack([np.ones(n), x]))
    sm = ssr(np.column_stack([np.ones(n), x, t, x * t]))
    best = (np.inf, None)
    for i in range(int(0.15 * n), int(0.85 * n)):
        z = (np.arange(n) >= i).astype(float)
        s1 = ssr(np.column_stack([np.ones(n), x, z, x * z]))
        if s1 < best[0]:
            best = (s1, i)
    i = best[1]
    pre, post = ols(x[:i], y[:i]), ols(x[i:], y[i:])
    F_step = ((s0 - best[0]) / 2) / (best[0] / (n - 4))
    F_lin = ((s0 - sm) / 2) / (sm / (n - 4))
    print(f"{lab}: best single break {d.index[i].date()} (sup-F {F_step:.1f}); slope pre {pre[0]:+.3f} (t {pre[1]:+.2f}, n {pre[2]}) "
          f"post {post[0]:+.3f} (t {post[1]:+.2f}, n {post[2]}); linear-in-time interaction F {F_lin:.1f}; "
          f"SSR step {best[0]/s0:.4f} vs smooth {sm/s0:.4f} of base")


def main():
    t_end = int(core.training_arrays()["t"].max()) + 1
    c = core.fitted(t_end, True, 50.0)["c"]
    global C_FROZEN
    C_FROZEN = c
    print("frozen structural c (end of archive): " + " ".join(f"{k} {x:+.2f}" for k, x in zip(["c0"] + KS, c)))
    Hh = pd.read_parquet(D / "hist_hourly.parquet")
    Lh = pd.read_parquet(D / "live_hourly.parquet")
    Lh["drift"] = Lh["drift"].fillna(0.0); Lh["th"] = Lh["th"].fillna(0.0)
    # sanity: rebuilt ingredients vs logged / round-1 Ŝ
    hv = Hh.dropna(subset=["rec_shat"])
    print(f"sanity hist: corr(v2+ov+drift, v2rb rec s_hat) {np.corrcoef(hv[['v2','ov','drift']].sum(axis=1), hv.rec_shat)[0,1]:.4f}, "
          f"mean abs diff {np.abs(hv[['v2','ov','drift']].sum(axis=1) - hv.rec_shat).mean():.3f}")
    lv = Lh.dropna(subset=["logged_v2r"])
    print(f"sanity live: corr(v2+ov, logged_v2r) {np.corrcoef(lv.v2 + lv.ov, lv.logged_v2r)[0,1]:.4f}, "
          f"mean abs diff {np.abs(lv.v2 + lv.ov - lv.logged_v2r).mean():.3f} (n {len(lv)}); "
          f"corr(v2+ov, sf s_v2r) {np.corrcoef((Lh.v2 + Lh.ov)[Lh.sf_v2r.notna()], Lh.sf_v2r.dropna())[0,1]:.4f}")
    dh = daily(Hh, c)
    dl = daily(Lh, c)
    dl = dl[dl.index <= "2026-07-31"]
    d20 = dl[dl.index < "2025-07-31"]
    d60 = dl[dl.index >= "2025-07-31"]
    res = {"hist": era_report("HISTORY 2023-07..2024-12", dh, False),
           "live20": era_report("LIVE 20 MW 2025-01-10..2025-07-30", d20, True),
           "live60": era_report("LIVE 60 MW 2025-07-31..2026-07", d60, True),
           "live": era_report("LIVE all", dl, True)}
    R = pd.DataFrame(res)
    R["Δ60−hist"] = R["live60"] - R["hist"]
    R["Δ20−hist"] = R["live20"] - R["hist"]
    print("\n=== summary table (slope contributions)\n" + R.round(3).to_string())
    # history by year
    for yr in (2023, 2024):
        x = dh[dh.index.year == yr]
        print(f"hist {yr}: slope y|shm {ols(x.shm.to_numpy(), x.y.to_numpy())[0]:+.3f}; wind contribution "
              f"{cs(x.R_wind.to_numpy(), x.shm.to_numpy(), x.shm.var()):+.3f}; R_wind|Pt_wind {ols(x.Pt_wind.to_numpy(), x.R_wind.to_numpy())[0]:+.3f}")
    # time shape
    A = pd.concat([dh, dl]).sort_index()
    A.to_parquet(D / "daily.parquet")
    print("\n=== rolling slopes (end-date, every ~30 d)")
    for w in (60, 120):
        rs = pd.DataFrame({"y|shm": roll(A, "shm", "y", w), "Rw|Ptw": roll(A, "Pt_wind", "R_wind", w),
                           "y|Pwind": roll(A, "P_wind", "y", w), "y|rest+ov+drift": roll(A.assign(o=A.rest + A.ov + A.drift), "o", "y", w),
                           "Rs|Pts": roll(A, "Pt_solar", "R_solar", w), "Rl|Ptl": roll(A, "Pt_load", "R_load", w),
                           "Rres|shm": roll(A, "shm", "R_res", w), "y|struct": roll(A.assign(o=A.P_wind + A.P_solar + A.P_load + A.P_thermal), "o", "y", w)})
        rs.to_parquet(D / f"roll{w}.parquet")
        print(f"-- window {w} d")
        print(rs.iloc[::30].round(2).to_string())
        for lab, a, b in (("hist", "2023", "2024"), ("live20", "2025-01", "2025-07-30"), ("live60", "2025-07-31", "2026-07")):
            x = rs.loc[a:b]
            print(f"   {lab}: y|shm mean {x['y|shm'].mean():+.2f} sd {x['y|shm'].std():.2f} min {x['y|shm'].min():+.2f} max {x['y|shm'].max():+.2f}; "
                  f"Rw|Ptw mean {x['Rw|Ptw'].mean():+.2f} sd {x['Rw|Ptw'].std():.2f}; y|NS mean {x['y|rest+ov+drift'].mean():+.2f} sd {x['y|rest+ov+drift'].std():.2f}; "
                  f"Rres|shm mean {x['Rres|shm'].mean():+.2f} sd {x['Rres|shm'].std():.2f}; y|struct mean {x['y|struct'].mean():+.2f}")
    print("\n=== break scans (slope y|shm, single break with intercept shift, 15 % trim)")
    break_scan(A, "hist+live joined")
    break_scan(dh, "history only")
    break_scan(dl, "live only")
    break_scan(d60, "live 60 MW only")
    # culprit component break scan: R_wind on Pt_wind
    for lab, X in (("hist+live", A), ("live", dl)):
        break_scan(X.assign(shm=X.Pt_wind, y=X.R_wind), f"R_wind|Pt_wind {lab}")
        NS = X.rest + X.ov + X.drift
        break_scan(X.assign(shm=NS), f"y|NS(rest+ov+drift) {lab}")
        break_scan(X.assign(y=X.R_res), f"R_res|shm {lab}")
    # quarter table
    print("\n=== by quarter: slope y|shm, R_wind|Pt_wind, contribution of wind to slope, corr(shm,y)")
    for q, x in A.groupby(A.index.to_period("Q")):
        if len(x) < 40:
            continue
        v = x.shm.var()
        print(f"  {q}: n {len(x):3d} y|shm {ols(x.shm.to_numpy(), x.y.to_numpy())[0]:+.2f}  Rw|Ptw {ols(x.Pt_wind.to_numpy(), x.R_wind.to_numpy())[0]:+.2f}  "
              f"windC {cs(x.R_wind.to_numpy(), x.shm.to_numpy(), v):+.2f}  resC {cs(x.R_res.to_numpy(), x.shm.to_numpy(), v):+.2f}  "
              f"NSc {cs(x.y.to_numpy(), (x.rest + x.ov + x.drift).to_numpy(), v):+.2f}  STc {cs(x.y.to_numpy(), (x.P_wind + x.P_solar + x.P_load + x.P_thermal).to_numpy(), v):+.2f}  "
              f"solarC {cs(x.R_solar.to_numpy(), x.shm.to_numpy(), v):+.2f}  loadC {cs(x.R_load.to_numpy(), x.shm.to_numpy(), v):+.2f}  sd shm {x.shm.std():.1f}")


if __name__ == "__main__":
    main()
