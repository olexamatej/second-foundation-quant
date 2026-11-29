"""Agent E (adversarial verifier) for adaptive_buckets. Independent re-implementation (does NOT import model.py/lib.py).

    .venv/bin/python -I research/adaptive_buckets/skeptic.py   -> out_skeptic.txt

1. Independent primary (recursive calendar-day EWMA, loop OLS slope), oracle and sign-flip sanity.
2. Placebo for the 192-grid max zB: (a) within-day permutation of hour labels of the estimate, (b) estimates 180..360 d
   stale. Moving-block bootstrap of the primary.
3. POST-HOC (exploratory, NOT pre-registered) candidates C1..C6, fixed in this file before their PnL was seen.
"""
from __future__ import annotations
import os

import itertools
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
SFX = os.environ.get("AB_SUFFIX", "")  # e.g. _fresh
K = 0.0195
BETA = 0.025
BLK = np.array([0] + [1] * 5 + [2] * 3 + [3] * 5 + [4] * 6 + [5] * 4)
W_H = np.where(np.arange(24) < 12, 1.0, np.where(np.arange(24) < 18, 0.5, 0.0))
RNG = np.random.default_rng(20261129)
L: list[str] = []


def pr(s=""):
    L.append(str(s))
    print(s, flush=True)


# ---------------- data ----------------
P = pd.read_parquet(os.environ.get("AB_PANEL", ROOT / "data/adaptive_buckets/panel.parquet")).sort_values(["day", "h"]).reset_index(drop=True)
days = P.day.unique()
nd = len(days)
assert len(P) == nd * 24 and (P.h.to_numpy().reshape(nd, 24) == np.arange(24)).all()
dn = (pd.to_datetime(days) - pd.Timestamp("2000-01-01")).days.to_numpy()
Y = P.y.to_numpy(float).reshape(nd, 24)
S = P.S_pre.to_numpy(float).reshape(nd, 24)
NN = P.n.to_numpy(float).reshape(nd, 24)
SH = np.nan_to_num(P.shape14.to_numpy(float).reshape(nd, 24))
Z = np.nan_to_num(P.groupby("day").z.first().reindex(days).to_numpy(float))
CAP = P.groupby("day").cap.first().reindex(days).to_numpy(float)
DT = P.groupby("day").dtype.first().reindex(days).to_numpy(int)
ERA = P.groupby("day").era.first().reindex(days).to_numpy()
assert np.isfinite(Y).all()


def book(shape_mw=2.0, tilt=None):
    day = BETA / (2 * K) * np.nan_to_num(S) + shape_mw * SH + 80.0 * Z[:, None] * W_H[None, :]
    q = np.where(np.arange(24)[None, :] < 6, 40.0 * Z[:, None], day)
    if tilt is not None:
        q = q + np.nan_to_num(tilt)
    return np.clip(q, -CAP[:, None], CAP[:, None])


def pnl(q, k=K):
    return (q * (Y + k * NN) - k * q * q).sum(1)


BASE = {k: pnl(book(), k) for k in (K, 0.03)}


def tstat(x):
    x = np.asarray(x, float)
    return x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else np.nan


def ex5(x):
    x = np.sort(np.asarray(x, float))
    return x[:-5].mean()


def zb(inc):
    th, tr = tstat(inc[ERA == "hist"]), tstat(inc[ERA == "r3"])
    return (th + tr) / np.sqrt(2), th, tr


def row(name, inc, inc03=None):
    s = [f"{name:34s}"]
    for e in ("hist", "r1", "r2", "r3"):
        x = inc[ERA == e]
        s.append(f"{e} {x.mean():+6.0f} t{tstat(x):+5.2f} ex5 {ex5(x):+6.0f}")
    z, th, tr = zb(inc)
    tb = (np.sign(th) == np.sign(tr)) and z >= 2
    s.append(f"zB {z:+5.2f}{' TIERB' if tb else ''}")
    if inc03 is not None:
        s.append(f"| k.03 r3 {inc03[ERA == 'r3'].mean():+6.0f} zB {zb(inc03)[0]:+5.2f}")
    return " | ".join(s)


# ---------------- independent estimator ----------------
def slope_loop():
    """OLS slope of y on S_pre (with intercept), pooled hours, days with dn in [dn_D-61, dn_D-2]; 0 if < 14 days."""
    b = np.zeros(nd)
    for i in range(nd):
        sel = (dn <= dn[i] - 2) & (dn >= dn[i] - 61)
        if sel.sum() < 14:
            continue
        s, y = S[sel].ravel(), Y[sel].ravel()
        ok = np.isfinite(s) & np.isfinite(y)
        s, y = s[ok], y[ok]
        v = ((s - s.mean()) ** 2).sum()
        if v > 0:
            b[i] = ((s - s.mean()) * (y - y.mean())).sum() / v
    return b


def keys(kind, dt):
    h = np.arange(24)
    return {"H": h, "HT": h * 3 + dt, "BT": BLK * 3 + dt}[kind]


NB = {"H": 24, "HT": 72, "BT": 18}


def ewma_recursive(T, hl, kind, mask_era=None):
    """For each target day i: weighted mean/var/neff per bucket over settled days d with dn_d <= dn_i - 2,
    weight 0.5^((dn_i - dn_d)/hl). Recursive accumulators re-referenced to dn_i. mask_era: only same-era data."""
    nb = NB[kind]
    M, SE, OK = np.zeros((nd, nb)), np.full((nd, nb), np.inf), np.zeros((nd, nb), bool)
    eras = [None] if mask_era is None else list(pd.unique(ERA))
    for e in eras:
        idx = np.arange(nd) if e is None else np.where(ERA == e)[0]
        A0, A1, A2, AW2 = (np.zeros(nb) for _ in range(4))
        ref, j = None, 0  # j: next settled day (position in idx) not yet added
        for i in idx:
            if ref is not None:
                f = 0.5 ** ((dn[i] - ref) / hl)
                A0 *= f; A1 *= f; A2 *= f; AW2 *= f * f
            ref = dn[i]
            while j < len(idx) and dn[idx[j]] <= dn[i] - 2:
                d = idx[j]
                w = 0.5 ** ((dn[i] - dn[d]) / hl)
                kk = keys(kind, DT[d])
                x = T[d]
                ok = np.isfinite(x)
                np.add.at(A0, kk[ok], w)
                np.add.at(A1, kk[ok], w * x[ok])
                np.add.at(A2, kk[ok], w * x[ok] ** 2)
                np.add.at(AW2, kk[ok], w * w)
                j += 1
            o = A0 > 0
            m = np.where(o, A1 / np.where(o, A0, 1), 0.0)
            v = np.where(o, np.maximum(A2 / np.where(o, A0, 1) - m * m, 0), 0.0)
            ne = np.where(AW2 > 0, A0 ** 2 / np.where(AW2 > 0, AW2, 1), 0.0)
            M[i], OK[i] = m, o
            SE[i] = np.where(ne > 0, v / np.where(ne > 0, ne, 1), np.inf)
    return M, SE, OK


def js_shrink(d, se, ok):
    out = np.zeros_like(d)
    for i in range(nd):
        o = ok[i]
        if o.sum() < 2:
            continue
        tau2 = max(0.0, np.var(d[i, o]) - np.mean(se[i, o]))
        f = np.where(o, tau2 / (tau2 + np.where(o, se[i], 1)), 0.0) if tau2 > 0 else np.zeros(d.shape[1])
        out[i] = np.where(o, d[i] * f, 0.0)
    return out


def per_hour(Mb, kind):
    """(nd, nb) bucket matrix -> (nd, 24) using the TARGET day's dtype."""
    return np.stack([Mb[i, keys(kind, DT[i])] for i in range(nd)])


def estimate_all(T, hl, mask_era=None, shrink="js"):
    """Bucket matrices (full) for H, HT (hierarchical), BT. shrink: 'js' or a fixed factor (float) or 'none'."""
    mH, seH, okH = ewma_recursive(T, hl, "H", mask_era)
    mT, seT, okT = ewma_recursive(T, hl, "HT", mask_era)
    mB, seB, okB = ewma_recursive(T, hl, "BT", mask_era)
    if shrink == "js":
        sH = js_shrink(mH, seH, okH)
        sT = np.repeat(sH, 3, 1) + js_shrink(mT - np.repeat(mH, 3, 1), seT, okT)
        sB = js_shrink(mB, seB, okB)
    else:
        f = 1.0 if shrink == "none" else float(shrink)
        sH, sT, sB = f * mH * okH, f * mT * okT, f * mB * okB
    return {"H": sH, "HT": sT, "BT": sB}


def hours(est):
    return {"H": est["H"], "HxT": per_hour(est["HT"], "HT"), "BxT": per_hour(est["BT"], "BT")}


# ================= 1. independent primary =================
pr("agent E skeptic: independent re-implementation (recursive EWMA, loop OLS), proxy k .0195, increment vs base book")
b = slope_loop()
T_res = Y - b[:, None] * np.nan_to_num(S)
T_raw = Y.copy()
T_dm = Y - Y.mean(1, keepdims=True)
TG = {"res": T_res, "raw": T_raw}

EST = {}
for tg, hl in itertools.product(("res", "raw"), (7, 14, 28, 56)):
    full = estimate_all(TG[tg], hl)
    EST[(tg, hl)] = (full, hours(full))
pr("estimates built")

prim_t = 2.0 * EST[("res", 28)][1]["HxT"]
inc_prim = pnl(book(2.0, prim_t)) - BASE[K]
inc_prim03 = pnl(book(2.0, prim_t), 0.03) - BASE[0.03]
pr()
pr("=== 1. PRIMARY res/HxT/HL28/c2/add — independent ===")
pr(row("primary (mine)", inc_prim, inc_prim03))
md = pd.read_csv(OUT / f"out_model_daily{SFX}.csv", index_col=0)
theirs = md.primary.reindex(days).to_numpy()
pr(f"  vs model.py daily primary: corr {np.corrcoef(theirs, inc_prim)[0, 1]:.6f}  max|diff| "
   f"{np.abs(theirs - inc_prim).max():.3f} EUR/day")
pr(f"  tilt sd per era (MW): " + "  ".join(f"{e} {prim_t[ERA == e].std():.1f}" for e in ("hist", "r1", "r2", "r3")))
pr(f"  share of days with JS tau2=0 for the H level (tilt all-zero rows of H-res-28): "
   f"{(np.abs(EST[('res', 28)][0]['H']).sum(1) == 0).mean():.0%}")
# lookahead check: perturb day X's spreads, verify estimates for days with dn < dn_X + 2 unchanged
X = nd // 2
Tp = T_res.copy(); Tp[X] += 1000.0
e2 = hours(estimate_all(Tp, 28, shrink="none"))["HxT"]
e1 = hours(estimate_all(T_res, 28, shrink="none"))["HxT"]
chg = np.where(np.abs(e2 - e1).max(1) > 1e-9)[0]
pr(f"  lookahead probe: +1000 on settled day {days[X]} first changes estimate of {days[chg.min()]} "
   f"(gap {dn[chg.min()] - dn[X]} d; must be >= 2; HxT only moves same-dtype days)")
eH2 = estimate_all(Tp, 28, shrink="none")["H"]
eH1 = estimate_all(T_res, 28, shrink="none")["H"]
cH = np.where(np.abs(eH2 - eH1).max(1) > 1e-9)[0]
pr(f"  lookahead probe H bucket: first changed day gap {dn[cH.min()] - dn[X]} d")
_S = S
S = S.copy(); S[X] += 50.0
b_p = slope_loop()
S = _S
cb = np.where(np.abs(b_p - slope_loop()) > 1e-12)[0]
pr(f"  slope probe: perturbing S_pre on {days[X]} first changes b on gap {dn[cb.min()] - dn[X]} d, last on gap "
   f"{dn[cb.max()] - dn[X]} d (expect 2 and 61)")
pr(f"  slope b: hist mean {b[ERA == 'hist'].mean():.2f}  r3 mean {b[ERA == 'r3'].mean():.2f}")

pr()
pr("=== 1b. SIGN / ORACLE sanity ===")
for name, tl in (("sign-flip primary (-2*m*)", -prim_t),
                 ("ORACLE same-day res, c2", 2.0 * T_res),
                 ("ORACLE same-day raw dm, c2", 2.0 * T_dm),
                 ("ORACLE same-day res, c0.5", 0.5 * T_res)):
    q = book(2.0, tl)
    pr(row(name, pnl(q) - BASE[K]))
pr("  (oracle must be hugely positive; sign-flip should be ~ -primary minus a convexity cost)")

# ================= 2. grid + placebo =================
CFG = [(tg, bk, hl, c, mo) for tg, hl, bk, c, mo in itertools.product(("res", "raw"), (7, 14, 28, 56), ("H", "HxT", "BxT"), (0.5, 1, 2, 4), ("add", "replace"))]
BASE_NOSHAPE = book(0.0)


def grid_z(tr_fn):
    """max zB over 192 configs where tr_fn(tg, hl, bk) -> (nd,24) estimate."""
    zs = []
    for tg, hl in itertools.product(("res", "raw"), (7, 14, 28, 56)):
        for bk in ("H", "HxT", "BxT"):
            m = tr_fn(tg, hl, bk)
            for c, mode in itertools.product((0.5, 1, 2, 4), ("add", "replace")):
                q = book(2.0 if mode == "add" else 0.0, c * m)
                zs.append(zb(pnl(q) - BASE[K])[0])
    return np.array(zs)


real = grid_z(lambda tg, hl, bk: EST[(tg, hl)][1][bk])
ib = int(np.nanargmax(real))
pr()
pr("=== 2. GRID max zB vs PLACEBO ===")
pr(f"real grid: max zB {real.max():+.2f} at {CFG[ib]}; share zB>0 {np.mean(real > 0):.0%}")
mz = pd.read_csv(OUT / f"out_grid{SFX}.csv")
pr(f"  model.py grid max zB {mz.zB.max():+.2f}; corr of 192 zB mine vs theirs "
   f"{np.corrcoef(real, mz.zB.to_numpy())[0, 1]:.4f} (same config order)")

NPERM = 200
perm_max, perm_cnt = [], []
for r in range(NPERM):
    pm = np.argsort(RNG.random((nd, 24)), axis=1)
    zz = grid_z(lambda tg, hl, bk: np.take_along_axis(EST[(tg, hl)][1][bk], pm, 1))
    perm_max.append(np.nanmax(zz))
perm_max = np.array(perm_max)
pr(f"(a) within-day hour-label permutation, {NPERM} reps: max zB p50 {np.median(perm_max):+.2f} "
   f"p95 {np.quantile(perm_max, .95):+.2f} max {perm_max.max():+.2f}; P(placebo max >= real {real.max():+.2f}) = "
   f"{np.mean(perm_max >= real.max()):.2f}")


def stale(full, kind, lagd):
    """Estimate for D from the latest day with dn <= dn_D - (lagd - 2) (so data <= D - lagd), D's dtype."""
    src = np.searchsorted(dn, dn - (lagd - 2), side="right") - 1
    out = np.zeros((nd, 24))
    for i in range(nd):
        if src[i] >= 0 and dn[src[i]] >= dn[0] + 2:
            out[i] = full[src[i], keys(kind, DT[i])]
    return out


st_max = {}
for lagd in range(180, 361, 20):
    zz = grid_z(lambda tg, hl, bk: stale(EST[(tg, hl)][0][{"H": "H", "HxT": "HT", "BxT": "BT"}[bk]], {"H": "H", "HxT": "HT", "BxT": "BT"}[bk], lagd))
    st_max[lagd] = np.nanmax(zz)
sv = np.array(list(st_max.values()))
pr(f"(b) stale estimates (data <= D-L), L=180..360 step 20: max zB per L "
   + " ".join(f"{k}:{v:+.2f}" for k, v in st_max.items()) + f"  | p50 {np.median(sv):+.2f} max {sv.max():+.2f}")

# block bootstrap primary
pr()
pr("=== 2c. moving-block bootstrap of primary daily increment (block 10 d, 5000 reps) ===")


def mbb(x, blk=10, reps=5000):
    n = len(x)
    nb_ = int(np.ceil(n / blk))
    st = RNG.integers(0, n - blk + 1, size=(reps, nb_))
    idx = (st[:, :, None] + np.arange(blk)[None, None, :]).reshape(reps, -1)[:, :n]
    return x[idx].mean(1)


for e in ("hist", "r1", "r2", "r3"):
    bs = mbb(inc_prim[ERA == e])
    pr(f"  {e:5s} mean {inc_prim[ERA == e].mean():+6.0f}  90% CI [{np.quantile(bs, .05):+6.0f}, {np.quantile(bs, .95):+6.0f}]"
       f"  P(mean>0) {np.mean(bs > 0):.2f}")
bh, b3 = mbb(inc_prim[ERA == "hist"]), mbb(inc_prim[ERA == "r3"])
pr(f"  joint: P(hist>0 & r3>0) {np.mean((bh > 0) & (b3 > 0)):.2f}")

# ================= 3. post-hoc candidates =================
pr()
pr("=== 3. POST-HOC CANDIDATES (EXPLORATORY, not pre-registered; fixed before PnL) — target dm = y - day mean ===")
pr("C1 dm/HxT(hier JS)/HL14/c1/add | C2 = C1 era reset | C3 dm/HxT fixed x0.15/HL14/c1/add | "
   "C4 dm/HxT fixed x0.85/HL14/c1/add | C5 dm/BxT JS/HL14/c1/add, blocks 01-05 & 14-19 only | "
   "C6 dm/HxT unshrunk/HL14/c2/REPLACE (shape14 generalised to hour x daytype)")
E_dm = hours(estimate_all(T_dm, 14))
E_dm_reset = hours(estimate_all(T_dm, 14, mask_era=True))
E_dm_015 = hours(estimate_all(T_dm, 14, shrink=0.15))
E_dm_085 = hours(estimate_all(T_dm, 14, shrink=0.85))
E_dm_raw = hours(estimate_all(T_dm, 14, shrink="none"))
blkmask = np.isin(BLK, [1, 4]).astype(float)[None, :]
CAND = {
    "C1": (2.0, 1.0 * E_dm["HxT"]),
    "C2": (2.0, 1.0 * E_dm_reset["HxT"]),
    "C3": (2.0, 1.0 * E_dm_015["HxT"]),
    "C4": (2.0, 1.0 * E_dm_085["HxT"]),
    "C5": (2.0, 1.0 * E_dm["BxT"] * blkmask),
    "C6": (0.0, 2.0 * E_dm_raw["HxT"]),
}
shape_loo = BASE[K] - pnl(BASE_NOSHAPE)
pr(row("ref: shape14 itself (base - no-shape)", shape_loo, BASE[0.03] - pnl(BASE_NOSHAPE, 0.03)))
cz = {}
for name, (smw, tl) in CAND.items():
    q = book(smw, tl)
    inc, inc03 = pnl(q) - BASE[K], pnl(q, 0.03) - BASE[0.03]
    cz[name] = zb(inc)[0]
    pr(row(f"{name} (sd tilt {tl[ERA == 'r3'].std():.1f} MW r3)", inc, inc03))
    x3 = inc[ERA == "r3"]
    pr(f"     r3 halves {x3[:len(x3) // 2].mean():+.0f} / {x3[len(x3) // 2:].mean():+.0f}")
pm_c = []
for r in range(NPERM):
    pm = np.argsort(RNG.random((nd, 24)), axis=1)
    zz = [zb(pnl(book(smw, np.take_along_axis(tl, pm, 1))) - BASE[K])[0] for smw, tl in CAND.values()]
    pm_c.append(np.nanmax(zz))
pm_c = np.array(pm_c)
best = max(cz, key=cz.get)
pr(f"candidate placebo (perm, max over 6, {NPERM} reps): p50 {np.median(pm_c):+.2f} p95 {np.quantile(pm_c, .95):+.2f}; "
   f"best real {best} {cz[best]:+.2f}; P(placebo >= real) {np.mean(pm_c >= cz[best]):.2f}")

(OUT / f"out_skeptic{SFX}.txt").write_text("\n".join(L) + "\n")
