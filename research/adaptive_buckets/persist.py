"""Persistence / half-life / signal-to-noise of local bucket effects per era (pure statistics, no PnL).

  .venv/bin/python -I research/adaptive_buckets/persist.py > research/adaptive_buckets/out_persist.txt

Targets: res = y - b*S_pre (b: OLS slope with intercept on days D-61..D-2, >=30 days), rawd = y - day mean.
r3x: r3 extended with krejzac spreads to 2027-06-28 (rawd only; no S_pre after 04-04).
Buckets: HxT (hour x dtype, 72), BxT (block x dtype, 18).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import curve_fit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build  # noqa: E402
import lib  # noqa: E402

BLOCKS = {0: "00", **{h: "01-05" for h in range(1, 6)}, **{h: "06-08" for h in range(6, 9)},
          **{h: "09-13" for h in range(9, 14)}, **{h: "14-19" for h in range(14, 20)},
          **{h: "20-23" for h in range(20, 24)}}
BORDER = ["00", "01-05", "06-08", "09-13", "14-19", "20-23"]
ERAS = ["hist", "r1", "r2", "r3", "r3x"]


# ---------- data ----------
def rolling_b(P: pd.DataFrame, win: int = 60, lag: int = 2, min_days: int = 30) -> pd.Series:
    """Per day D: OLS slope of y on S_pre (with intercept) over days D-lag-win+1..D-lag (calendar), from day sums."""
    P = P.assign(yS=P.y * P.S_pre, SS=P.S_pre ** 2)
    g = P.groupby("day").agg(n=("y", "size"), sy=("y", "sum"), sS=("S_pre", "sum"), syS=("yS", "sum"),
                             sSS=("SS", "sum"))
    g.index = pd.to_datetime(g.index)
    full = g.reindex(pd.date_range(g.index.min(), g.index.max()), fill_value=0.0)
    cnt = (full.n > 0).astype(float).rolling(win, min_periods=1).sum().shift(lag)
    R = full.rolling(win, min_periods=1).sum().shift(lag)
    cov = R.syS - R.sy * R.sS / R.n
    var = R.sSS - R.sS ** 2 / R.n
    b = (cov / var).where(cnt >= min_days)
    b.index = b.index.strftime("%Y-%m-%d")
    return b


def load() -> pd.DataFrame:
    P = lib.load_panel()
    b = rolling_b(P)
    P["b"] = P.day.map(b)
    P["res"] = P.y - P.b * P.S_pre
    P["rawd"] = P.y - P.groupby("day").y.transform("mean")
    # r3 extension (krejzac spreads after 04-04)
    H = build.live_hours()
    H = H[(H.day > P.day.max())]
    ok = H.groupby("day").y.apply(lambda s: s.notna().sum() == 24) & (H.groupby("day").size() == 24)
    H = H[H.day.isin(ok[ok].index)].copy()
    H["era"] = "r3"
    H["dtype"] = H.day.map(lambda d: build.day_type(d)[0]).astype("int8")
    H["rawd"] = H.y - H.groupby("day").y.transform("mean")
    H["res"] = np.nan
    X = pd.concat([P[["day", "h", "era", "dtype", "y", "res", "rawd"]], H[["day", "h", "era", "dtype", "y", "res",
                                                                          "rawd"]]], ignore_index=True)
    X["blk"] = X.h.map(BLOCKS)
    X["date"] = pd.to_datetime(X.day)
    X["ext"] = X.day > P.day.max()
    return X.sort_values(["day", "h"]).reset_index(drop=True)


def era_mask(X: pd.DataFrame, era: str) -> pd.Series:
    if era == "r3x":
        return X.era == "r3"
    return (X.era == era) & ~X.ext


def bucket_key(X: pd.DataFrame, G: str) -> pd.Series:
    return (X.h.astype(str).str.zfill(2) if G == "HxT" else X.blk) + "|" + X.dtype.astype(str)


# ---------- Q1 persistence ----------
def window_means(X: pd.DataFrame, T: str, G: str, freq: str) -> pd.DataFrame:
    """Rows = windows (W-SUN weeks or months), cols = buckets; NaN where the bucket has no day in the window."""
    per = X.date.dt.to_period("W-SUN" if freq == "W" else "M")
    return X.assign(per=per, k=bucket_key(X, G)).pivot_table(index="per", columns="k", values=T, aggfunc="mean")


def lag_corr(M: pd.DataFrame, L: int, min_b: int = 6) -> tuple[float, int]:
    """Mean over w of corr across buckets of M[w] vs M[w+L] (period index arithmetic), with count."""
    idx = set(M.index)
    cs = []
    for p in M.index:
        q = p + L
        if q not in idx:
            continue
        a, b = M.loc[p], M.loc[q]
        m = a.notna() & b.notna()
        if m.sum() >= min_b and a[m].std() > 0 and b[m].std() > 0:
            cs.append(np.corrcoef(a[m], b[m])[0, 1])
    return (float(np.mean(cs)) if cs else np.nan), len(cs)


def signal_acf(X: pd.DataFrame, T: str, G: str, freq: str, Ls) -> tuple[np.ndarray, float]:
    """Noise-corrected cross-bucket autocorrelation of window means.

    Window-mean vectors are centred within day type (per window). num(L) = mean over pairs of the cross-bucket
    covariance of (m_w, m_{w+L}); independent sampling noise drops out. den = mean over w of the cross-bucket variance
    of m_w minus the mean sampling variance s2_b/n_bw (s2_b = variance of daily bucket values in the era; n_bw = days).
    rho(L) = num/den: share of window-level signal variance still there L windows later. Also returns the
    reliability of a single window mean = den / total cross-bucket variance."""
    per = X.date.dt.to_period("W-SUN" if freq == "W" else "M")
    d = X.assign(per=per, k=bucket_key(X, G)).groupby(["per", "date", "k"])[T].mean().dropna().reset_index()
    d[T] = d[T] - d.groupby("date")[T].transform("mean")  # day-centred across buckets (shape only)
    s2 = d.groupby("k")[T].var()
    g = d.groupby(["per", "k"])[T].agg(["mean", "size"]).reset_index()
    M = g.pivot(index="per", columns="k", values="mean")
    N = g.pivot(index="per", columns="k", values="size")
    dt_of = pd.Series([c.split("|")[1] for c in M.columns], index=M.columns)
    C = M.T.groupby(dt_of).transform(lambda v: v - v.mean()).T
    den, tot = [], []
    for p in M.index:
        c = C.loc[p]; m = c.notna()
        if m.sum() < 6:
            continue
        dof = m.sum() - dt_of[m].nunique()
        v = float((c[m] ** 2).sum() / dof)
        noise = float((s2[m] / N.loc[p][m]).mean())
        tot.append(v); den.append(v - noise)
    D0 = np.mean(den)
    idx = set(C.index)
    out = []
    for L in Ls:
        num = []
        for p in C.index:
            q = p + L
            if q not in idx:
                continue
            a, b = C.loc[p], C.loc[q]; m = a.notna() & b.notna()
            if m.sum() >= 6:
                num.append(float((a[m] * b[m]).sum() / (m.sum() - dt_of[m].nunique())))
        out.append(np.mean(num) / D0 if num and D0 > 0 else np.nan)
    return np.array(out), D0 / np.mean(tot)


def gamma_lags(X: pd.DataFrame, T: str, G: str, bins: list[tuple[int, int]]) -> tuple[np.ndarray, np.ndarray]:
    """Pooled day-level signal autocovariance of the day-centred bucket vector.

    For day pairs (d, d+k) of the same day type: g = mean over common buckets of x_{b,d} x_{b,d+k}, x day-centred.
    Averaged over pairs with k in each bin. Noise independent across days drops out (only k>=1). SE from the spread of
    per-anchor-month means."""
    D = X.assign(k=bucket_key(X, G)).pivot_table(index="date", columns="k", values=T, aggfunc="mean")
    D = D.sub(D.mean(axis=1), axis=0)
    D = D.reindex(pd.date_range(D.index.min(), D.index.max()))
    V = D.to_numpy(float)
    mo = D.index.to_period("M")
    out, se = [], []
    for lo, hi in bins:
        vals, mos = [], []
        for k in range(lo, hi + 1):
            A, B = V[:-k], V[k:]
            ok = np.isfinite(A) & np.isfinite(B)
            n = ok.sum(axis=1)
            g = np.where(n > 0, np.nansum(np.where(ok, A * B, 0.0), axis=1) / np.maximum(n, 1), np.nan)
            g[n < 3] = np.nan
            vals.append(g); mos.append(np.asarray(mo[:-k]))
        g = np.concatenate(vals); m = np.concatenate(mos)
        f = np.isfinite(g)
        s = pd.Series(g[f]).groupby(m[f]).mean()
        out.append(np.nanmean(g)); se.append(s.std(ddof=1) / np.sqrt(len(s)) if len(s) > 2 else np.nan)
    return np.array(out), np.array(se)


def q1b(X: pd.DataFrame) -> None:
    print("\n-- Q1b pooled day-level autocovariance of the day-centred bucket vector (EUR^2), same-day-type pairs.")
    print("   Bins: days 1-7, 8-14, ..., then months 31-60, 61-90, 91-120, 121-180. ratio = g / g(1-7);")
    print("   HL fit on the ratios vs bin centre (days). SE in brackets (across anchor months).")
    bins = [(1, 7), (8, 14), (15, 21), (22, 28), (29, 42), (43, 56), (57, 90), (91, 120), (121, 180)]
    ctr = np.array([(a + b) / 2 for a, b in bins])
    print("   " + " ".join(f"{a}-{b}".rjust(13) for a, b in bins) + "   HL_d   a")
    for T in ["rawd", "res"]:
        for G in ["HxT", "BxT"]:
            print(f"   target {T} {G}")
            for era in ERAS:
                if T == "res" and era == "r3x":
                    continue
                Xs = X[era_mask(X, era)]
                g, s = gamma_lags(Xs, T, G, bins)
                r = g / g[0] if g[0] > 0 else np.full_like(g, np.nan)
                a, hl = fit_hl(ctr, r, 1.0)
                print(f"   {era:5s}" + " ".join(f"{v:+6.1f}({e:4.1f})" for v, e in zip(g, s))
                      + f"  {hl:6.0f} {a:+.2f}")


def fit_hl(L: np.ndarray, r: np.ndarray, unit_days: float) -> tuple[float, float]:
    """Fit r = a*exp(-L*ln2/HL); returns (a, HL in days). HL=inf if no decay."""
    m = np.isfinite(r)
    L, r = L[m], r[m]
    if len(L) < 3 or r[0] <= 0:
        return np.nan, np.nan
    try:
        (a, k), _ = curve_fit(lambda x, a, k: a * np.exp(-k * x), L, r, p0=(r[0], 0.1),
                              bounds=([-2, -1], [2, 10]), maxfev=10000)
    except Exception:
        return np.nan, np.nan
    hl = np.log(2) / k * unit_days if k > 1e-6 else np.inf
    return a, (hl if hl > 0 else np.inf)


def q1(X: pd.DataFrame) -> None:
    print("=" * 100)
    print("Q1. Persistence: mean corr across buckets of window-mean vector at w vs w+L, per era")
    print("    fit r(L)=a*exp(-L ln2/HL); HL in days (weeks*7, months*30.4). 'inf' = no decay within the lags.")
    print("    row 'sig' = noise-corrected signal autocorrelation (see signal_acf); reliability = signal share of the")
    print("    cross-bucket variance of one window mean. Raw corrs are ~ reliability x sig.")
    for T in ["res", "rawd"]:
        for G in ["HxT", "BxT"]:
            for freq, Ls, ud in [("W", range(1, 9), 7.0), ("M", range(1, 7), 30.4)]:
                print(f"\n-- target {T}  bucket {G}  {'weekly' if freq == 'W' else 'monthly'}")
                print(f"{'era':5s} " + " ".join(f"L{L:<5d}" for L in Ls) + "   a      HL_days  (n pairs L1)")
                for era in ERAS:
                    if T == "res" and era == "r3x":
                        continue
                    M = window_means(X[era_mask(X, era)], T, G, freq)
                    rs = [lag_corr(M, L) for L in Ls]
                    r = np.array([x[0] for x in rs])
                    a, hl = fit_hl(np.array(list(Ls), float), r, ud)
                    print(f"{era:5s} " + " ".join(f"{v:+.3f}" if np.isfinite(v) else "  nan " for v in r)
                          + f"  {a:+.2f}  {hl:8.0f}  ({rs[0][1]})")
                    rho, rel = signal_acf(X[era_mask(X, era)], T, G, freq, Ls)
                    a2, hl2 = fit_hl(np.array(list(Ls), float), rho, ud)
                    print(f"{'  sig':5s} " + " ".join(f"{v:+.3f}" if np.isfinite(v) else "  nan " for v in rho)
                          + f"  {a2:+.2f}  {hl2:8.0f}  (window reliability {rel:+.2f})")


# ---------- Q2 EWMA predictive ----------
def day_bucket(X: pd.DataFrame, T: str, G: str) -> pd.DataFrame:
    D = X.assign(k=bucket_key(X, G)).pivot_table(index="date", columns="k", values=T, aggfunc="mean")
    return D.reindex(pd.date_range(D.index.min(), D.index.max()))


def ewma_lag(D: pd.DataFrame, hl: float, lag: int = 2) -> pd.DataFrame:
    """Calendar-time EWMA per bucket using observations with date <= D-lag (all prior eras included)."""
    lam = 0.5 ** (1.0 / hl)
    V = D.to_numpy(float)
    S = np.zeros(V.shape[1]); W = np.zeros(V.shape[1])
    E = np.full_like(V, np.nan)
    for i in range(V.shape[0]):
        if i >= lag:
            E[i] = np.where(W > 0, S / np.where(W > 0, W, 1), np.nan)
        S *= lam; W *= lam
        x = V[i]; m = np.isfinite(x)
        S[m] += x[m]; W[m] += 1.0
    return pd.DataFrame(E, index=D.index, columns=D.columns)


def q2(X: pd.DataFrame) -> dict:
    print("\n" + "=" * 100)
    print("Q2. Trailing EWMA bucket estimate m (HL days, lag 2, warm from prior eras) vs next-day bucket outcome x")
    print("    corr = pooled corr(m,x) over (day,bucket); R2_0 = 1 - sum(x-m)^2/sum x^2 (raw forecast, no shrink);")
    print("    slope = OLS slope of x on m (optimal shrink factor). 'xs' = cross-sectional: m,x demeaned across")
    print("    buckets within the day (shape only). Best HL by R2 at optimal shrink (= corr^2).")
    best = {}
    hls = [3, 7, 14, 28, 56, 112]
    for T in ["res", "rawd"]:
        for G in ["HxT", "BxT"]:
            Xs = X if T == "rawd" else X[~X.ext]
            D = day_bucket(Xs, T, G)
            era_day = Xs.groupby("date").era.first()
            ext_day = Xs.groupby("date").ext.first()
            Es = {hl: ewma_lag(D, hl) for hl in hls}
            print(f"\n-- target {T}  bucket {G}")
            print(f"{'era':5s} " + "".join(f"| HL{hl:<3d} corr  R2_0   slope  xs_corr " for hl in hls) + "| best")
            for era in ERAS:
                if T == "res" and era == "r3x":
                    continue
                if era == "r3x":
                    days = era_day.index[(era_day == "r3").to_numpy()]
                else:
                    days = era_day.index[((era_day == era) & ~ext_day.astype(bool)).to_numpy()]
                line = f"{era:5s} "
                sc = {}
                for hl in hls:
                    x = D.reindex(days).to_numpy(); m = Es[hl].reindex(days).to_numpy()
                    ok = np.isfinite(x) & np.isfinite(m)
                    c = np.corrcoef(x[ok], m[ok])[0, 1]
                    r2 = 1 - np.sum((x[ok] - m[ok]) ** 2) / np.sum(x[ok] ** 2)
                    sl = np.sum((x[ok] - x[ok].mean()) * (m[ok] - m[ok].mean())) / np.sum((m[ok] - m[ok].mean()) ** 2)
                    xd = x - np.nanmean(np.where(ok, x, np.nan), axis=1, keepdims=True)
                    md = m - np.nanmean(np.where(ok, m, np.nan), axis=1, keepdims=True)
                    ok2 = np.isfinite(xd) & np.isfinite(md)
                    cx = np.corrcoef(xd[ok2], md[ok2])[0, 1]
                    sc[hl] = c
                    line += f"| {c:+.3f} {r2:+.3f} {sl:+.2f}  {cx:+.3f}   "
                bh = max(sc, key=lambda k: sc[k] ** 2 * np.sign(sc[k]))
                best[(T, G, era)] = bh
                print(line + f"| {bh}")
    return best


def q2_reset(X: pd.DataFrame) -> None:
    """Era-reset variant: EWMA warm only from the same era (r3 estimates start fresh at 11-23)."""
    print("\n-- Q2b era-reset (EWMA uses only same-era data), rawd, corr / slope; r3 = r3x days")
    hls = [7, 14, 28, 56]
    for G in ["HxT", "BxT"]:
        print(f"   {G}: " + "  ".join(f"HL{hl}" for hl in hls))
        for era in ["hist", "r1", "r2", "r3x"]:
            Xs = X[era_mask(X, era)]
            D = day_bucket(Xs, "rawd", G)
            out = []
            for hl in hls:
                E = ewma_lag(D, hl)
                x = D.to_numpy(); m = E.to_numpy(); ok = np.isfinite(x) & np.isfinite(m)
                c = np.corrcoef(x[ok], m[ok])[0, 1]
                sl = np.sum((x[ok] - x[ok].mean()) * (m[ok] - m[ok].mean())) / np.sum((m[ok] - m[ok].mean()) ** 2)
                out.append(f"{c:+.3f}/{sl:.2f}")
            print(f"   {era:5s} " + "  ".join(out))


# ---------- Q3 r3 timeline ----------
def q3(X: pd.DataFrame) -> None:
    print("\n" + "=" * 100)
    print("Q3. r3 timeline: monthly block means (EUR/MWh), t over days in brackets; all day types pooled")
    R = X[X.era == "r3"].assign(mo=lambda d: d.date.dt.to_period("M"))
    for T in ["rawd", "res", "y"]:
        print(f"\n-- target {T}" + ("  (to 04-04 only)" if T == "res" else "  (to 06-28, krejzac after 04-04)"))
        dd = R.dropna(subset=[T]).groupby(["day", "mo", "blk"])[T].mean().reset_index()
        mos = sorted(dd.mo.unique())
        print(f"{'block':6s} " + " ".join(f"{str(m):>14s}" for m in mos))
        for b in ["01-05", "09-13", "14-19", "20-23", "06-08", "00"]:
            s = ""
            for m in mos:
                v = dd[(dd.blk == b) & (dd.mo == m)][T]
                s += f" {v.mean():+6.1f}({lib.tstat(v):+4.1f})".rjust(15)
            print(f"{b:6s}{s}")
        # halves
        spans = [("2026-11-23", "2027-04-04", "to 04-04")] + ([] if T == "res" else [("2026-11-23", "2027-06-28", "to 06-28")])
        for lo, hi, tag in spans:
            sub = dd[dd.day.between(lo, hi)]
            ds = sorted(sub.day.unique())
            if not ds:
                continue
            mid = ds[len(ds) // 2]
            print(f"   halves ({tag}, split {mid}):", end="")
            for b in ["01-05", "09-13", "14-19"]:
                a = sub[(sub.blk == b) & (sub.day < mid)][T]; c = sub[(sub.blk == b) & (sub.day >= mid)][T]
                print(f"  {b} {a.mean():+5.1f}(t{lib.tstat(a):+.1f}) -> {c.mean():+5.1f}(t{lib.tstat(c):+.1f})", end="")
            print()
    # half-month sign table for rawd
    print("\n-- rawd half-months (a = 1-15, b = 16-end): mean")
    R2 = R.assign(hm=R.date.dt.strftime("%m") + np.where(R.date.dt.day <= 15, "a", "b"),
                  ym=R.date.dt.strftime("%Y%m"))
    dd = R2.groupby(["day", "ym", "hm", "blk"]).rawd.mean().reset_index()
    keys = dd[["ym", "hm"]].drop_duplicates().sort_values(["ym", "hm"])
    print(f"{'block':6s} " + " ".join(f"{h:>6s}" for h in keys.hm))
    for b in ["01-05", "09-13", "14-19"]:
        print(f"{b:6s} " + " ".join(f"{dd[(dd.blk == b) & (dd.ym == y) & (dd.hm == h)].rawd.mean():+6.1f}"
                                    for y, h in keys.itertuples(index=False)))


# ---------- Q4 seasonality ----------
def q4(X: pd.DataFrame) -> None:
    print("\n" + "=" * 100)
    print("Q4. Month-of-year: corr across buckets of month-mean vectors, same calendar month vs other months")
    for T in ["rawd", "res"]:
        for G in ["HxT", "BxT"]:
            Xs = X if T == "rawd" else X[~X.ext]
            M = window_means(Xs, T, G, "M")
            M = M[M.notna().sum(axis=1) >= (50 if G == "HxT" else 12)]

            def c(p, q):
                a, b = M.loc[p], M.loc[q]; m = a.notna() & b.notna()
                return np.corrcoef(a[m], b[m])[0, 1]
            print(f"\n-- target {T}  bucket {G}")
            pairs = [("2023 vs 2024 (hist)", "2023", "2024"), ("2024 vs 2025 (hist->r1/r2)", "2024", "2025"),
                     ("2025 vs 2026 (r1/r2->r2)", "2025", "2026"), ("2024 vs 2026", "2024", "2026"),
                     ("2026 vs 2027 (r2->r3)", "2026", "2027"), ("2025 vs 2027", "2025", "2027"),
                     ("2024 vs 2027 (hist->r3)", "2024", "2027")]
            for tag, y1, y2 in pairs:
                same, other, lag1 = [], [], []
                P1 = [p for p in M.index if str(p.year) == y1]
                P2 = [p for p in M.index if str(p.year) == y2]
                for p in P1:
                    for q in P2:
                        (same if p.month == q.month else other).append(c(p, q))
                if not same:
                    continue
                det = " ".join(f"{p.month:02d}:{c(p, q):+.2f}" for p in P1 for q in P2 if p.month == q.month)
                print(f"   {tag:28s} same-month {np.mean(same):+.3f} (n{len(same):2d})  other-month "
                      f"{np.mean(other):+.3f} (n{len(other):3d})   [{det}]")
            # baselines: lag-1 month and lag-12 general
            ix = set(M.index)
            for L in [1, 2, 3, 6, 11, 12, 13]:
                v = [c(p, p + L) for p in M.index if p + L in ix]
                print(f"   all-era lag {L:2d} m: {np.mean(v):+.3f} (n{len(v)})", end="")
                if L in (1, 12):
                    for era in ["hist", "r2"]:
                        e = set(Xs[(Xs.era == era)].date.dt.to_period("M"))
                        v2 = [c(p, p + L) for p in M.index if p + L in ix and p in e]
                        print(f"  from {era}: {np.mean(v2):+.3f} (n{len(v2)})", end="")
                print()
            # predictive: next month vector ~ last month vs same month last year vs both
            rows = []
            for p in M.index:
                q1_, q12 = p - 1, p - 12
                if q1_ in ix and q12 in ix:
                    a, b1, b12 = M.loc[p], M.loc[q1_], M.loc[q12]
                    m = a.notna() & b1.notna() & b12.notna()
                    rows.append((np.corrcoef(a[m], b1[m])[0, 1], np.corrcoef(a[m], b12[m])[0, 1],
                                 np.corrcoef(a[m], (b1[m] + b12[m]) / 2)[0, 1]))
            if rows:
                r = np.array(rows)
                print(f"   predict month m: corr with m-1 {r[:, 0].mean():+.3f}, with m-12 {r[:, 1].mean():+.3f}, "
                      f"with avg(m-1,m-12) {r[:, 2].mean():+.3f}  (n{len(r)} months; m-12 wins {np.mean(r[:, 1] > r[:, 0]):.0%})")


def main() -> None:
    X = load()
    print("adaptive_buckets persist.py  — eras:",
          {e: int(X[era_mask(X, e)].day.nunique()) for e in ERAS},
          " res NaN share:", round(float(X[~X.ext].res.isna().mean()), 4))
    q1(X)
    q1b(X)
    q2(X)
    q2_reset(X)
    q3(X)
    q4(X)


if __name__ == "__main__":
    main()
