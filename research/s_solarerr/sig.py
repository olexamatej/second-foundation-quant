"""s_solarerr: walk-forward forecasts of the solar error e = realised - da_view (GW). Written before any result.

PRE-REGISTERED (3 configs, nothing tuned after seeing results):
 M1 STACK_RG : per (hour-block, regime) ridge  e ~ a + sum b_i (sp_i - sd)  on trailing 120 days, data <= D-2,
               refit every 7 days. Blocks 6-9 / 10-14 / 15-19. Regime = 3x3 = clear-sky-index tercile x
               rel-dispersion tercile (tercile cuts from the same trailing window). Ridge lambda = 1 (GW^2 units,
               per-sample normalised), intercept unpenalised. Pooled-block fit needs >= 40 rows, else e_hat = 0.
 M2 B3_COND  : b3_h = mean e_h over D-4..D-2; applied (x0.5) only if D's ci and rel-disp terciles both equal the
               modal terciles of D-4..D-2 at that hour; else 0.
 M3 SHIFT    : per trailing day D-15..D-2 fit (tau, width) of sa(t) ~ k*sd(c + (t-c-tau)/w) over grid
               tau in [-1,1] step .25 h, w in [.85,1.15] step .05 (c = sd-weighted centroid); take the median
               tau,w; apply to D's sd, renormalise to D's sd daily sum (level-neutral). e_hat = shifted - sd.
Increment leg (all three): dq_h = clip(-40 * e_hat_GW * cap/180, +-40*cap/180), hours 7-17,
|q0+dq| <= cap, added on top of team.net_energy_mwh. Scored by incr.py (re-clear + proxy + placebo).
"""
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
d = pd.read_parquet(HERE.parents[0] / "t_solar_hunt/panel.parquet")
d = d.sort_values("t").reset_index(drop=True)
GW = 1000.0
for c in ["sd", "sa"] + [f"sp{i}" for i in range(4)]:
    d[c] = d[c] / GW
d["e"] = d.sa - d.sd
days = sorted(d.day.unique()); di = {x: i for i, x in enumerate(days)}
d["di"] = d.day.map(di)
H = 24; ND = len(days)
P = lambda col: d.pivot(index="di", columns="h", values=col).reindex(range(ND)).to_numpy()
SD, SA, E = P("sd"), P("sa"), P("e")
SP = np.stack([P(f"sp{i}") for i in range(4)], -1)
# clear-sky index: sd / trailing 30-day max of sa (days D-31..D-2)
ENV = np.full_like(SA, np.nan)
for i in range(31, ND):
    ENV[i] = np.nanmax(SA[i - 31:i - 1], axis=0)
CI = SD / np.where(ENV > 0.3, ENV, np.nan)
RD = np.nanstd(SP, -1) / np.where(SD > 0.3, SD, np.nan)

# ---------------- M1
blocks = [(6, 9), (10, 14), (15, 19)]
M1 = np.zeros_like(SD)
def terc(x, cuts):
    return np.where(np.isnan(x), -1, np.digitize(x, cuts))
for i0 in range(130, ND, 7):
    lo, hi = i0 - 121, i0 - 1  # training days [lo, hi) => <= D-2 for D = i0..i0+6? use hi = i0-1 (day i0-2 last)
    for (a, b) in blocks:
        hs = slice(a, b + 1)
        ci_tr, rd_tr = CI[lo:hi, hs].ravel(), RD[lo:hi, hs].ravel()
        ok = ~np.isnan(ci_tr) & ~np.isnan(rd_tr) & ~np.isnan(E[lo:hi, hs].ravel())
        if ok.sum() < 100:
            continue
        cc = np.nanquantile(ci_tr[ok], [1 / 3, 2 / 3]); cr = np.nanquantile(rd_tr[ok], [1 / 3, 2 / 3])
        X = (SP[lo:hi, hs] - SD[lo:hi, hs, None]).reshape(-1, 4)[ok]
        y = E[lo:hi, hs].ravel()[ok]
        g = (terc(ci_tr[ok], cc) * 3 + terc(rd_tr[ok], cr))
        coef = {}
        for k in range(9):
            m = g == k
            if m.sum() < 40:
                continue
            Xk = np.c_[np.ones(m.sum()), X[m]]; n = m.sum()
            L = np.eye(5) * n * 1.0 / 100; L[0, 0] = 0  # lambda=1 per 100 rows normalised
            coef[k] = np.linalg.solve(Xk.T @ Xk + L, Xk.T @ y[m])
        for j in range(i0, min(i0 + 7, ND)):
            for h in range(a, b + 1):
                if np.isnan(CI[j, h]) or np.isnan(RD[j, h]):
                    continue
                k = int(terc(np.array([CI[j, h]]), cc)[0] * 3 + terc(np.array([RD[j, h]]), cr)[0])
                if k in coef:
                    M1[j, h] = coef[k] @ np.r_[1.0, SP[j, h] - SD[j, h]]

# ---------------- M2
M2 = np.zeros_like(SD)
for j in range(40, ND):
    for h in range(6, 20):
        lo, hi = j - 4, j - 1
        if np.isnan(CI[j, h]) or np.isnan(RD[j, h]):
            continue
        tr = E[lo:hi, h]
        if np.isnan(tr).any():
            continue
        cc = np.nanquantile(CI[max(0, j - 61):j - 1, h], [1 / 3, 2 / 3]); cr = np.nanquantile(RD[max(0, j - 61):j - 1, h], [1 / 3, 2 / 3])
        kd = (np.digitize(CI[j, h], cc), np.digitize(RD[j, h], cr))
        past = [(np.digitize(CI[i, h], cc), np.digitize(RD[i, h], cr)) for i in range(lo, hi) if not np.isnan(CI[i, h] + RD[i, h])]
        if not past:
            continue
        mc = max(set(p[0] for p in past), key=[p[0] for p in past].count)
        mr = max(set(p[1] for p in past), key=[p[1] for p in past].count)
        if kd == (mc, mr):
            M2[j, h] = 0.5 * tr.mean()

# ---------------- M3
taus = np.arange(-1, 1.01, 0.25); ws = np.arange(0.85, 1.151, 0.05)
hh = np.arange(H, dtype=float)
def warp(sd, tau, w):
    s = np.nan_to_num(sd); c = (hh * s).sum() / max(s.sum(), 1e-9)
    return np.interp(c + (hh - c - tau) / w, hh, s, left=0, right=0)
best = np.full((ND, 2), np.nan)
for i in range(ND):
    s, r = SD[i], SA[i]
    if np.isnan(s).any() or np.isnan(r).any() or np.nansum(s) < 5:
        continue
    bb, be = None, np.inf
    for t_ in taus:
        for w_ in ws:
            f = warp(s, t_, w_); k = (f @ r) / max(f @ f, 1e-9)
            err = ((r - k * f) ** 2).sum()
            if err < be:
                be, bb = err, (t_, w_)
    best[i] = bb
M3 = np.zeros_like(SD)
for j in range(16, ND):
    tw = best[j - 15:j - 1]
    tw = tw[~np.isnan(tw[:, 0])]
    if len(tw) < 7 or np.isnan(SD[j]).any():
        continue
    t_, w_ = np.median(tw[:, 0]), np.median(tw[:, 1])
    f = warp(SD[j], t_, w_); f = f * np.nansum(SD[j]) / max(f.sum(), 1e-9)
    M3[j] = f - SD[j]

out = d[["t", "day", "h", "m", "s", "q0", "sd", "sa", "e"]].copy()
for nm, M in [("M1", M1), ("M2", M2), ("M3", M3)]:
    out[nm] = M[d.di.values, d.h.values]
out["tau"] = best[d.di.values, 0]; out["wid"] = best[d.di.values, 1]
out.to_parquet(HERE / "sig.parquet")

# ---------------- forecast skill (h 6-19, sd > 0.3 GW)
def era(m):
    if "2026-04" <= m <= "2026-09": return "S26"
    if "2027-04" <= m <= "2027-09": return "S27"
    if m >= "2028-03": return "M28"
    return None
out["era"] = out.m.map(era)
z = out[out.h.between(6, 19) & (out.sd > 0.3) & out.e.notna() & out.era.notna()]
print("forecast skill: MAE GW of da_view vs da_view+e_hat, gain %, IC(e_hat,e), IC(e_hat,spread), h6-19")
for nm in ["M1", "M2", "M3"]:
    for er, g in z.groupby("era"):
        b = g.e.abs().mean(); n = (g.e - g[nm]).abs().mean()
        dm = (g.e.abs() - (g.e - g[nm]).abs()).groupby(g.day).mean(); tt = dm.mean() / dm.std() * np.sqrt(len(dm))
        ic = g[[nm, "e"]].corr().iloc[0, 1]; ics = g[[nm, "s"]].corr().iloc[0, 1]
        mid = g[g.h.between(9, 14)]; bm = mid.e.abs().mean(); nmid = (mid.e - mid[nm]).abs().mean()
        print(f"{nm} {er}: MAE {b:.3f}->{n:.3f} gain {100*(b-n)/b:+5.1f}% t{tt:+.2f} | mid9-14 {100*(bm-nmid)/bm:+5.1f}% | IC_e {ic:+.3f} IC_s {ics:+.3f} n{g.day.nunique()}")
print("M3 median tau/w by era:", z.groupby("era")[["tau", "wid"]].median().round(2).to_dict())
