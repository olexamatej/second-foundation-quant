"""dayside3_wind screen: does each gate-legal wind feature x
  (1) predict the realised wind error e_w (actual - gate consensus, GW)?      -> is it wind INFORMATION at all
  (2) predict our realised day residual: y ~ shm + x                          -> PnL-relevant, by era
  (3) explain the leaders' implied day direction beyond Ŝ: L ~ shm + x        -> is it THEIR info (live only)
on all days, ex-post wind days (largest |c_k e_k| is wind; descriptive split) and ex-ante windy days (W11 share
of load above the history median).

  .venv/bin/python -I research/dayside3_wind/screen.py > research/dayside3_wind/out_screen.txt
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
d = pd.read_parquet(ROOT / "data/dayside3_wind/days.parquet")
d = d[(d.n >= 16) & (d.nshat >= 16)]
FEATS = ["wrev", "wrev_late", "wacc", "wdisp", "wdisp_rel", "wdisp_anom", "wdisp_chg", "wdisp_x_anom", "wmed_m",
         "wskill", "wramp", "wramp_max", "wsd_h", "ws_mid", "ren_share_mid", "rl_min", "ew_d1m", "ew_d1late",
         "ew_d2", "ew_b7", "wanom"]
share = d.W11 / d.L11
thr = share[d.era == "hist"].median()
d["windy_ex_ante"] = share > thr
d["wind_day_ex_post"] = d.drv_ex == "wind"


def ols_t(y, X):
    X = np.column_stack([np.ones(len(y))] + X)
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    r = y - X @ b
    n, k = X.shape
    # HC1 robust
    XtXi = np.linalg.pinv(X.T @ X)
    S = (X * r[:, None]).T @ (X * r[:, None])
    V = XtXi @ S @ XtXi * n / (n - k)
    return b, b / np.sqrt(np.diag(V))


def test(sub, x, target, ctrl=("shm",)):
    s = sub[[x, target, *ctrl]].dropna()
    if len(s) < 40:
        return np.nan, np.nan, len(s)
    z = (s[x] - s[x].mean()) / s[x].std()
    b, t = ols_t(s[target].to_numpy(), [s[c].to_numpy() for c in ctrl] + [z.to_numpy()])
    return b[-1], t[-1], len(s)


ERAS = ["hist", "live20", "live60"]
SETS = [("all", lambda x: x), ("wind_ex_post", lambda x: x[x.wind_day_ex_post]), ("windy_ex_ante", lambda x: x[x.windy_ex_ante])]
print(f"days per era: {d.era.value_counts().to_dict()}; ex-ante windy threshold W11/L11 > {thr:.3f}")
print(f"ex-post wind-day share by era: {d.groupby('era').wind_day_ex_post.mean().round(2).to_dict()}")
for setname, f in SETS:
    print(f"\n=== {setname}: per 1 sd of x.  (1) e_w GW ~ x [no ctrl] | (2) y EUR/MWh ~ shm + x | (3) L ~ shm + x (live)")
    print("feature        | " + " | ".join(f"{e}: e_w b(t)  y b(t)" for e in ERAS) + " | L live20 b(t) | L live60 b(t) | (L-Lus) live60")
    for x in FEATS:
        cells = []
        for e in ERAS:
            sub = f(d[d.era == e])
            be, te, _ = test(sub, x, "e_w", ctrl=())
            by, ty, n = test(sub, x, "y")
            cells.append(f"{be:+.2f}({te:+.1f}) {by:+.2f}({ty:+.1f})")
        Ls = []
        for e in ("live20", "live60"):
            sub = f(d[d.era == e])
            bl, tl, _ = test(sub, x, "L")
            Ls.append(f"{bl:+.3f}({tl:+.1f})")
        sub = f(d[d.era == "live60"]).assign(dL=lambda z: z.L - z.L_us)
        bd, td, _ = test(sub, x, "dL")
        print(f"{x:14s} | " + " | ".join(cells) + " | " + " | ".join(Ls) + f" | {bd:+.3f}({td:+.1f})")

# how much of L does shm explain on wind days; and does e_w (realised, oracle) explain L beyond shm?
print("\n=== oracle check: L ~ shm + e_w (realised wind error) -- do leaders 'know' the wind error?")
for setname, f in SETS:
    for e in ("live20", "live60"):
        sub = f(d[d.era == e])
        b, t, n = test(sub, "e_w", "L")
        b2, t2, _ = test(sub, "e_w", "L_us")
        b3, t3, _ = test(sub, "R_wind", "y")
        print(f"{setname:14s} {e}: n {n}  L b {b:+.3f} (t {t:+.1f})  L_us b {b2:+.3f} (t {t2:+.1f})   y~shm+R_wind b {b3:+.2f} (t {t3:+.1f})")
print("\n=== for reference: corr(e_w, y | era), corr(shm, y)")
for e in ERAS:
    s = d[d.era == e]
    print(e, f"corr(e_w,y) {s.e_w.corr(s.y):+.2f}  corr(shm,y) {s.shm.corr(s.y):+.2f}  corr(e_w, shm) {s.e_w.corr(s.shm):+.2f}  sd e_w {s.e_w.std():.2f} GW")
