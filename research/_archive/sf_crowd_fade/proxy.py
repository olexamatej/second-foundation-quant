"""(a) proxy + (c) fresh block. Frozen sf_r4_br spec; three pre-named candidates, two controls.
  c1   = net~S+lag, K 0.029     (sf_r4_br #1)
  c1h  = net~S+lag, K 0.0145    (the K/2 variant sf_r4_br reported)
  c3   = net~lag only, K 0.029  (sf_r4_br #3)
Controls (not candidates): tilt = Ŝ + mean(−K·net_hat) over the scored block (constant long tilt, matched in size);
shape = Ŝ − K·(net_hat − mean over scored block) (candidate with its intercept removed).
Fits: X = cross-fit halves A 07-31..10-31 / B 11-01..01-27 as sf_r4_br; F = fit on A∪B, score 01-28..END (true OOS,
spec frozen before these days existed); WF = expanding monthly refit on all prior 60 MW days, scored 09-01..END.
PROXY PnL = clip(Ŝ/2K0, ±60)·spread over 24 h (frozen); 'nn' rows drop 00–05 UTC as the live -nonight book does.
Writes out/proxy_daily.parquet (daily Δ per candidate/fit) for the README. Run: .venv/bin/python -I proxy.py"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import frame as fr  # noqa: E402

CANDS = {"c1": ("S+lag", fr.K), "c1h": ("S+lag", fr.K / 2), "c3": ("lag", fr.K)}
s = fr.load()
A = s[s.index < fr.B0]
B = s[(s.index >= fr.B0) & (s.index < fr.F0)]
F = s[s.index >= fr.F0]
print("days A", A.index.floor("D").nunique(), "B", B.index.floor("D").nunique(), "F", F.index.floor("D").nunique(),
      "| net known in F", F.net.notna().mean().round(3), "| F ends", F.index.max())


def score(te, nh, kk, off=()):
    sh = te.s_final.to_numpy()
    base = fr.proxy(te, sh, off)
    eff = sh - kk * nh
    tilt = sh + np.mean(-kk * nh)
    shape = sh - kk * (nh - nh.mean())
    return dict(cand=fr.proxy(te, eff, off) - base, tilt=fr.proxy(te, tilt, off) - base,
                shape=fr.proxy(te, shape, off) - base, base=base,
                flips=float((np.sign(eff) != np.sign(sh)).mean()), shift=float(np.mean(-kk * nh)))


rows, daily = [], []


def run(tag, tr, te):
    for cn, (which, kk) in CANDS.items():
        b = fr.fit(tr, which)
        nh = fr.X(te, which) @ b
        ok = te.net.notna()
        r2 = 1 - ((te.net[ok] - nh[ok]) ** 2).mean() / te.net[ok].var() if ok.any() else np.nan
        for off, on in [((), "24h"), (tuple(range(6)), "nn")]:
            sc = score(te, nh, kk, off)
            for arm in ("cand", "tilt", "shape"):
                st = fr.stats(sc[arm])
                rows.append(dict(fit=tag, cand=cn, hours=on, arm=arm, r2=r2, flips=sc["flips"], shift=sc["shift"],
                                 base=sc["base"].mean(), **st))
                daily.append(sc[arm].rename("d").to_frame().assign(fit=tag, cand=cn, hours=on, arm=arm))
            d = sc["cand"] - sc["tilt"]
            rows.append(dict(fit=tag, cand=cn, hours=on, arm="cand-tilt", r2=r2, **fr.stats(d)))


run("X:A→B", A, B)
run("X:B→A", B, A)
run("F:AB→F", pd.concat([A, B]), F)
# expanding monthly walk-forward
wf = {}
for m0 in pd.date_range("2025-09-01", fr.END, freq="MS", tz="UTC"):
    te = s[(s.index >= m0) & (s.index < m0 + pd.offsets.MonthBegin(1))]
    tr = s[s.index < m0]
    for cn, (which, kk) in CANDS.items():
        wf.setdefault(cn, []).append((te, fr.X(te, which) @ fr.fit(tr, which), kk))
for cn, parts in wf.items():
    te = pd.concat([p[0] for p in parts]); nh = np.concatenate([p[1] for p in parts]); kk = parts[0][2]
    mid = te.index.floor("D").unique()[len(te.index.floor("D").unique()) // 2]
    for off, on in [((), "24h"), (tuple(range(6)), "nn")]:
        sc = score(te, nh, kk, off)  # note: tilt/shape use the whole WF block mean (control only)
        for arm in ("cand", "tilt", "shape"):
            for half, sel in [("WF:all", slice(None)), ("WF:h1", slice(None, mid - pd.Timedelta(hours=1))), ("WF:h2", slice(mid, None))]:
                x = sc[arm].loc[sel]
                rows.append(dict(fit=half, cand=cn, hours=on, arm=arm, flips=sc["flips"], shift=sc["shift"], **fr.stats(x)))
                if half == "WF:all":
                    daily.append(x.rename("d").to_frame().assign(fit=half, cand=cn, hours=on, arm=arm))
R = pd.DataFrame(rows)
R.to_csv(fr.HERE / "out/proxy.csv", index=False)
pd.concat(daily).to_parquet(fr.HERE / "out/proxy_daily.parquet")
pd.set_option("display.width", 220, "display.max_rows", 500)
for on in ("24h", "nn"):
    print(f"\n=== hours {on} ===")
    v = R[R.hours == on]
    print(v[["fit", "cand", "arm", "r2", "flips", "shift", "base", "n", "mean", "t", "ex5"]].round(
        {"r2": 2, "flips": 2, "shift": 2, "base": 0, "mean": 0, "t": 2, "ex5": 0}).to_string(index=False))
