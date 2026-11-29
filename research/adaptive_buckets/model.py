"""adaptive_buckets model: the pre-registered 192-config grid + meta arm, scored as an increment over the live base book.

    .venv/bin/python -I research/adaptive_buckets/model.py   -> out_model.txt, out_grid.csv, out_model_daily.csv

Gate-legal: every estimate for day D uses settled deliveries d <= D-2 (calendar days). One chronological pass is a
(days x days) lag-weight matrix W[D, d] = lam^(D-d) * [d <= D-2], applied to per-day bucket sums.
"""
from __future__ import annotations
import os

import itertools
import warnings
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib  # noqa: E402

OUT = Path(__file__).resolve().parent
SFX = os.environ.get("AB_SUFFIX", "")  # e.g. _fresh
LAG = 2
B_WIN = 60
BLOCKS = np.array([0] + [1] * 5 + [2] * 3 + [3] * 5 + [4] * 6 + [5] * 4)  # 00 | 01-05 | 06-08 | 09-13 | 14-19 | 20-23
TARGETS, BUCKETS, HLS, CS, MODES = ["res", "raw"], ["H", "HxT", "BxT"], [7, 14, 28, 56], [0.5, 1, 2, 4], ["add", "replace"]
PRIMARY = ("res", "HxT", 28, 2.0, "add")
ERAS = ["hist", "r1", "r2", "r3"]


def lag_weights(dn: np.ndarray, hl: float) -> np.ndarray:
    """W[D, d] = 0.5^((D-d)/hl) for d <= D-LAG (calendar day numbers dn)."""
    g = dn[:, None] - dn[None, :]
    return np.where(g >= LAG, 0.5 ** (g / hl), 0.0)


def slope_wf(dn, Y, S) -> np.ndarray:
    """Walk-forward OLS slope of y on S_pre (with intercept) over settled days in [D-LAG-B_WIN+1, D-LAG]; 0 if < 14 d."""
    g = dn[:, None] - dn[None, :]
    M = ((g >= LAG) & (g < LAG + B_WIN)).astype(float)
    ok = np.isfinite(S) & np.isfinite(Y)
    s, y = np.where(ok, S, 0), np.where(ok, Y, 0)
    n, sx, sy = M @ ok.sum(1), M @ s.sum(1), M @ y.sum(1)
    sxx, sxy = M @ (s * s).sum(1), M @ (s * y).sum(1)
    var = sxx - sx * sx / np.maximum(n, 1)
    b = np.where((M.sum(1) >= 14) & (var > 0), (sxy - sx * sy / np.maximum(n, 1)) / np.where(var > 0, var, 1), 0.0)
    return b


def ewma(W, X, I):
    """Per-bucket EWMA mean, var, n_eff for each target day. X, I: (days, buckets) value sums / obs counts per day.
    X2 passed separately via closure-free tuple: X = (sum x, sum x^2)."""
    sx, sxx = X
    s0, s1, s2, w2 = W @ I, W @ sx, W @ sxx, (W * W) @ I
    with np.errstate(invalid="ignore", divide="ignore"):
        m = np.where(s0 > 0, s1 / s0, 0.0)
        v = np.where(s0 > 0, np.maximum(s2 / s0 - m * m, 0.0), 0.0)
        neff = np.where(w2 > 0, s0 * s0 / w2, 0.0)
        se2 = np.where(neff > 0, v / neff, np.inf)
    return m, se2, s0 > 0


def js(m, se2, ok, target=0.0):
    """EB shrink of m toward target across buckets (axis 1). tau2 = max(0, var(m-target) - mean(se2)) over observed."""
    d = np.where(ok, m - target, np.nan)
    se = np.where(ok, se2, np.nan)
    with np.errstate(invalid="ignore"):
        tau2 = np.maximum(0.0, np.nanvar(d, axis=1) - np.nanmean(se, axis=1))
    tau2 = np.nan_to_num(tau2)[:, None]
    f = np.where(ok & (tau2 + se2 > 0), tau2 / (tau2 + np.where(ok, se2, 1.0)), 0.0)
    return target + np.nan_to_num(d) * f


def bucket_sums(T, dtype, key):
    """Per-day (sum x, sum x^2, count) per bucket. key: 'H' (24), 'HT' (72 = h*3+t), 'BT' (18 = blk*3+t)."""
    nd = T.shape[0]
    ok = np.isfinite(T)
    x = np.where(ok, T, 0.0)
    if key == "H":
        return x, x * x, ok.astype(float)
    nb = 72 if key == "HT" else 18
    sx, sxx, cnt = np.zeros((nd, nb)), np.zeros((nd, nb)), np.zeros((nd, nb))
    for h in range(24):
        j = (h * 3 + dtype) if key == "HT" else (BLOCKS[h] * 3 + dtype)
        np.add.at(sx, (np.arange(nd), j), x[:, h])
        np.add.at(sxx, (np.arange(nd), j), x[:, h] ** 2)
        np.add.at(cnt, (np.arange(nd), j), ok[:, h])
    return sx, sxx, cnt


def estimates(T, dtype, dn, hl):
    """Shrunk tilt signal m* (days x 24) for each bucket family, aligned to the target day's dtype."""
    W = lag_weights(dn, hl)
    rows = np.arange(len(dn))
    sH = bucket_sums(T, dtype, "H")
    mH, seH, okH = ewma(W, sH[:2], sH[2])
    msH = js(mH, seH, okH, 0.0)
    out = {"H": msH}
    sT = bucket_sums(T, dtype, "HT")
    mT, seT, okT = ewma(W, sT[:2], sT[2])
    mHr = np.repeat(mH, 3, axis=1)                       # raw H estimate per (h,t) column, target for the deviation
    dev = js(mT - mHr, seT, okT, 0.0)                    # deviation from H shrunk to 0 (== m_ht shrunk to m_h)
    msT = np.repeat(msH, 3, axis=1) + dev                # H part itself shrunk to 0
    out["HxT"] = np.stack([msT[rows, h * 3 + dtype] for h in range(24)], 1)
    sB = bucket_sums(T, dtype, "BT")
    mB, seB, okB = ewma(W, sB[:2], sB[2])
    msB = js(mB, seB, okB, 0.0)
    out["BxT"] = np.stack([msB[rows, BLOCKS[h] * 3 + dtype] for h in range(24)], 1)
    return out


def era_stats(d: pd.Series, era: pd.Series) -> dict:
    return {e: lib.stats(d[era == e]) for e in ERAS}


def tiers(st):
    th, tr = st["hist"]["t"], st["r3"]["t"]
    zb = (th + tr) / np.sqrt(2)
    A = th >= 2 and st["r3"]["mean"] >= 0 and st["hist"]["ex5"] > 0 and st["r3"]["ex5"] > 0
    B = np.sign(th) == np.sign(tr) and zb >= 2
    return zb, A, B


def main():
    warnings.filterwarnings("ignore", category=RuntimeWarning)
    P = lib.load_panel()
    days = P.day.unique()
    nd = len(days)
    dn = (pd.to_datetime(days) - pd.Timestamp("2000-01-01")).days.to_numpy()
    Y = P.y.to_numpy().reshape(nd, 24)
    S = P.S_pre.to_numpy().reshape(nd, 24)
    dtype = P.dtype.to_numpy().reshape(nd, 24)[:, 0].astype(int)
    era = pd.Series(P.groupby("day").era.first().reindex(days).to_numpy(), index=days)

    b = slope_wf(dn, Y, S)                                # b known at gate for day d (data <= d-2)
    Tg = {"raw": Y, "res": Y - b[:, None] * np.nan_to_num(S)}  # each settled day residualised with its own gate slope

    base = {}
    for k in (0.0195, 0.03):
        base[k] = lib.daily(P, lib.proxy_pnl(P, lib.base_book(P), k))
    noshape_q = lib.base_book(P, shape_mw=0.0)
    shape_loo = {k: base[k] - lib.daily(P, lib.proxy_pnl(P, noshape_q, k)) for k in (0.0195, 0.03)}

    cfgs, inc, tilts = [], {0.0195: [], 0.03: []}, {}
    for tg, hl in itertools.product(TARGETS, HLS):
        est = estimates(Tg[tg], dtype, dn, hl)
        for bk in BUCKETS:
            for c, mode in itertools.product(CS, MODES):
                tilt = (c * est[bk]).ravel()
                q = lib.base_book(P, shape_mw=2.0 if mode == "add" else 0.0, tilt=tilt)
                cfg = (tg, bk, hl, c, mode)
                cfgs.append(cfg)
                tilts[cfg] = (tilt, q)
                for k in (0.0195, 0.03):
                    inc[k].append((lib.daily(P, lib.proxy_pnl(P, q, k)) - base[k]).to_numpy())
    I = {k: np.array(v) for k, v in inc.items()}         # (192, days)
    ip = cfgs.index(PRIMARY)

    # META: day D trades argmax over configs of sum inc[d] for d in [D-LAG-55, D-LAG] (k 0.0195); primary if no history
    g = dn[:, None] - dn[None, :]
    Mm = ((g >= LAG) & (g < LAG + 56)).astype(float)
    trail = Mm @ I[0.0195].T                              # (days, 192)
    has = Mm.sum(1) > 0
    pick = np.where(has, trail.argmax(1), ip)
    Qcfg = np.stack([tilts[c][1].reshape(nd, 24) for c in cfgs])  # (192, days, 24)
    q_meta = Qcfg[pick, np.arange(nd)].ravel()
    meta = {k: pd.Series(I[k][pick, np.arange(nd)], index=days) for k in I}

    L = []
    pr = lambda s="": L.append(s)  # noqa: E731
    pr("adaptive_buckets model: 192-config grid + meta, increment over live base book (β .025, shape 2, jump 80/40)")
    pr("Gate: estimates for D use settled days <= D-2; b = walk-forward OLS slope (60 cal. days, <= D-2, all 24 h).")
    pr()
    rows = []
    for j, cfg in enumerate(cfgs):
        r = dict(target=cfg[0], bucket=cfg[1], hl=cfg[2], c=cfg[3], mode=cfg[4])
        for k, kk in ((0.0195, ""), (0.03, "_k03")):
            st = era_stats(pd.Series(I[k][j], index=days), era)
            for e in ERAS:
                for f in ("mean", "t", "ex5", "worst", "mpos", "mneg"):
                    r[f"{e}_{f}{kk}"] = st[e][f]
            zb, A, B = tiers(st)
            r[f"zB{kk}"], r[f"tierA{kk}"], r[f"tierB{kk}"] = zb, A, B
        rows.append(r)
    G = pd.DataFrame(rows)
    G.to_csv(OUT / f"out_grid{SFX}.csv", index=False)

    def block(name, d03):
        for k, d in d03.items():
            st = era_stats(d, era)
            zb, A, B = tiers(st)
            pr(f"{name}  proxy k {k}:  zB {zb:+.2f}  TierA {'PASS' if A else 'fail'}  TierB {'PASS' if B else 'fail'}")
            for e in ERAS:
                pr(f"  {e:5s} {lib.fmt(st[e])}")

    pr("=== PRIMARY res/HxT/HL28/c2/add ===")
    prim = {k: pd.Series(I[k][ip], index=days) for k in I}
    block("primary", prim)
    d3 = prim[0.0195][era == "r3"]
    pr("  r3 by month (k .0195):")
    for m, x in d3.groupby(pd.to_datetime(d3.index).to_period("M")):
        pr(f"    {m}  {x.mean():+7.0f}  t{lib.tstat(x):+5.2f}  n{len(x)}")
    h1, h2 = d3.iloc[: len(d3) // 2], d3.iloc[len(d3) // 2:]
    pr(f"  r3 halves: 1st {h1.mean():+.0f} (t{lib.tstat(h1):+.2f}, {h1.index[0]}..{h1.index[-1]})  "
       f"2nd {h2.mean():+.0f} (t{lib.tstat(h2):+.2f}, {h2.index[0]}..{h2.index[-1]})")
    pr()
    pr("=== META (trailing-56d best of 192, scored <= D-2, picked on k .0195 increments) ===")
    block("meta", meta)
    pc = pd.Series([cfgs[i] for i in pick], index=days)
    for e in ERAS:
        vc = pc[era == e].value_counts()
        pr(f"  {e} picks: {len(vc)} distinct; top {vc.index[0]} {vc.iloc[0]}/{(era == e).sum()} d")
    pr()

    # re-clear (r2 + r3 curve days) at k 0.02
    sel = P.era.isin(["r2", "r3"]).to_numpy()
    Pc = P[sel]
    q_base = lib.base_book(P)
    q_prim = tilts[PRIMARY][1]
    q_prep = tilts[("res", "HxT", 28, 2.0, "replace")][1]
    books = {"base": q_base[sel], "prim": q_prim[sel], "prim_replace": q_prep[sel], "meta": q_meta[sel]}
    da2, _, full = lib.reclear_da(Pc, books)
    rc = {b: lib.daily(Pc, lib.reclear_pnl(Pc, books[b], da2[b], 0.02)) for b in books}
    fd = sorted(full)
    pr(f"=== RE-CLEAR k 0.02 (curve days r2+r3: {len(fd)}) increment over base ===")
    for b in ("prim", "prim_replace", "meta"):
        d = (rc[b] - rc["base"]).reindex(fd)
        for e in ("r2", "r3"):
            de = d[era.reindex(fd).to_numpy() == e]
            pr(f"  {b:13s} {e} {lib.fmt(lib.stats(de))}")
    pr()

    # add vs replace vs base; corr with shape14
    pr("=== ADD vs REPLACE vs BASE (primary res/HxT/HL28/c2), proxy k .0195; shape14 LOO = base - base(shape 0) ===")
    rep = pd.Series(I[0.0195][cfgs.index(("res", "HxT", 28, 2.0, "replace"))], index=days)
    for e in ERAS:
        m = era == e
        pr(f"  {e:5s} add {prim[0.0195][m].mean():+6.0f} t{lib.tstat(prim[0.0195][m]):+5.2f} | replace "
           f"{rep[m].mean():+6.0f} t{lib.tstat(rep[m]):+5.2f} | shape14 LOO {shape_loo[0.0195][m].mean():+6.0f} "
           f"t{lib.tstat(shape_loo[0.0195][m]):+5.2f}")
    pr("  all-mode share: configs with replace beating add (same other params), per era mean:")
    for e in ERAS:
        a = G[G["mode"] == "add"].reset_index(drop=True)[f"{e}_mean"]
        r_ = G[G["mode"] == "replace"].reset_index(drop=True)[f"{e}_mean"]
        pr(f"    {e:5s} {(r_ > a).mean():.0%}  (mean add {a.mean():+.0f}, replace {r_.mean():+.0f})")
    pr()
    pr("=== CORR primary tilt Δq vs shape14 (hourly) | daily increment vs shape14 LOO daily delta ===")
    tp = tilts[PRIMARY][0]
    sh = np.nan_to_num(P.shape14.to_numpy())
    for e in ERAS:
        m = (P.era == e).to_numpy()
        md = m & (P.h >= 6).to_numpy()
        pr(f"  {e:5s} corr(Δq,shape14) all-h {np.corrcoef(tp[m], sh[m])[0, 1]:+.2f}  day-h "
           f"{np.corrcoef(tp[md], sh[md])[0, 1]:+.2f}  | sd Δq {tp[m].std():.1f} MW  sd 2*shape14 {2 * sh[m].std():.1f}"
           f" | corr(inc, shapeLOO) add {np.corrcoef(prim[0.0195][era == e], shape_loo[0.0195][era == e])[0, 1]:+.2f}"
           f" replace {np.corrcoef(rep[era == e], shape_loo[0.0195][era == e])[0, 1]:+.2f}")
    pr()

    pr("=== GRID (descriptive; proxy k .0195) ===")
    cols = ["target", "bucket", "hl", "c", "mode", "zB", "hist_mean", "hist_t", "r1_t", "r2_t", "r3_mean", "r3_t",
            "r3_ex5", "zB_k03", "tierA", "tierB"]
    with pd.option_context("display.width", 250, "display.max_columns", 30, "display.float_format", "{:.2f}".format):
        Gs = G.sort_values("zB", ascending=False)
        pr("top 10 by zB:")
        pr(Gs[cols].head(10).to_string(index=False))
        pr("bottom 5 by zB:")
        pr(Gs[cols].tail(5).to_string(index=False))
    pr(f"share r3_mean>0: {(G.r3_mean > 0).mean():.0%}  hist_mean>0: {(G.hist_mean > 0).mean():.0%}  both: "
       f"{((G.r3_mean > 0) & (G.hist_mean > 0)).mean():.0%}  r1>0 {(G.r1_mean > 0).mean():.0%}  "
       f"r2>0 {(G.r2_mean > 0).mean():.0%}")
    pr(f"TierA passes: {int(G.tierA.sum())}  TierB passes: {int(G.tierB.sum())} (k .03: A {int(G.tierA_k03.sum())}, "
       f"B {int(G.tierB_k03.sum())})")
    q = G.r3_t.quantile([0, .1, .25, .5, .75, .9, 1]).round(2).to_dict()
    pr(f"t_r3 distribution: {q}")
    pr(f"t_hist distribution: {G.hist_t.quantile([0, .1, .25, .5, .75, .9, 1]).round(2).to_dict()}")
    pr("by factor (mean zB / mean t_r3 / mean t_hist):")
    for f in ("target", "bucket", "hl", "c", "mode"):
        pr("  " + f + ": " + "  ".join(f"{v}: {x.zB.mean():+.2f}/{x.r3_t.mean():+.2f}/{x.hist_t.mean():+.2f}"
                                       for v, x in G.groupby(f)))
    (OUT / f"out_model{SFX}.txt").write_text("\n".join(L) + "\n")
    pd.DataFrame({"era": era, "primary": prim[0.0195], "meta": meta[0.0195], "replace": rep,
                  "shape_loo": shape_loo[0.0195], "meta_pick": [str(c) for c in pc]}).to_csv(OUT / f"out_model_daily{SFX}.csv")
    print("\n".join(L))


if __name__ == "__main__":
    main()
