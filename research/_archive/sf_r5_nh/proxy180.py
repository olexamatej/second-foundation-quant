"""(a) Why br's proxy disagreed with the re-clear: book size saturation. (b) What the crowd mechanism implies at 180 MW.
PROXY only (no curves at 180 MW exist): spread_180 = spread − (m−1)·K·net (crowd net scaled m = 3×, same K = 0.029),
position = sign·cap with the live ladder's saturation (q = min(cap, |Ŝ|/2K0)). Same folds / features as evalc.py.
Run: .venv/bin/python -I research/sf_r5_nh/proxy180.py
"""
import numpy as np
import pandas as pd
from pathlib import Path

OUT = Path(__file__).resolve().parent / "out"
K, K0 = 0.029, 0.0195
F = pd.concat([pd.read_parquet(OUT / f"hourly_{f}.parquet").assign(fold=f) for f in ("F1", "F2", "F3")])
sh = pd.read_parquet(OUT / "shat_full.parquet").set_index("delivery_utc")
F["spread"] = sh.spread.reindex(F.index).to_numpy()


def daily(x):
    d = x.groupby(x.index.floor("D")).sum()
    return f"{d.mean():+7.0f}/d t {d.mean() / d.std() * np.sqrt(len(d)):+5.2f} ex5 {d.drop(d.nlargest(5).index).sum() / 1e3:+6.0f}k (n {len(d)})"


g0 = F[F.fold == "F1"]
print(f"share of hours with |Ŝ| < 2·K0·60 = {2 * K0 * 60:.2f} € (book below full size): {(g0.s.abs() < 2 * K0 * 60).mean():.3f}")
print(f"share with |Ŝ| < 13 (H13 weak): {(g0.s.abs() < 13).mean():.3f}")
for ph, m in [("60a 07-31..10-31", g0.index < "2025-11-01"), ("60b 11-01..", g0.index >= "2025-11-01")]:
    n, s = g0.net[m], g0.s[m]
    c1 = np.polyfit(s, n, 1)[0]
    print(f"{ph}: crowd net sd {n.std():.0f} MW, mean {n.mean():+.0f}, slope on Ŝ {c1:.1f} MW/€, corr {np.corrcoef(s, n)[0, 1]:.2f}, tax K·c1 {K * c1:.2f}")

print("\n(a) br proxy (q = clip(Ŝ/2K0, ±60), continuous) vs saturating-sign proxy, test folds, c = 0.029:")
for f in ("F1", "F2", "F3"):
    g = F[(F.fold == f) & F.test]
    for nm, q in [("br continuous", lambda x: np.clip(x / (2 * K0), -60, 60)),
                  ("ladder-saturating", lambda x: np.sign(x) * np.minimum(60, np.abs(x) / (2 * K0)))]:
        pass
    br = (np.clip(g.eff / (2 * K0), -60, 60) - np.clip(g.s / (2 * K0), -60, 60)) * g.spread
    sat = (np.sign(g.eff) * np.minimum(60, g.eff.abs() / (2 * K0)) - np.sign(g.s) * np.minimum(60, g.s.abs() / (2 * K0))) * g.spread
    rc = g["K0.02"]
    print(f"  {f}: br-proxy {daily(br)} | sat-proxy {daily(sat)} | RE-CLEAR {daily(rc)}")

print("\n(b) 180 MW mechanism proxy (net scaled m×, K 0.029 kept, cap 180, saturating size):")
for m_ in (1, 2, 3):
    for f in ("F1", "F2", "F3"):
        g = F[(F.fold == f) & F.test]
        sp = g.spread - (m_ - 1) * K * g.net
        pos = lambda x: np.sign(x) * np.minimum(180, np.abs(x) / (2 * K0))
        base = pos(g.s) * sp
        eff = g.s - K * m_ * g.nh
        corr_s = np.corrcoef(g.s, sp)[0, 1]
        print(f"  m={m_} {f}: corr(Ŝ, spread_m) {corr_s:+.3f} | baseline {daily(base)} | Δ cand(Ŝ−{m_}·K·net_hat) {daily(pos(eff) * sp - base)} | flips {(np.sign(eff) != np.sign(g.s)).mean():.2f}")
