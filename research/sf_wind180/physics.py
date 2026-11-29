"""Gate 1 (physics, crowd-free) for the frozen sf_refit26 `wind` arm (PREREG.md).
Target e = wind_mw − wind_da (MW, wind_da = bot/_v2_core.da_blend). Baseline ê0 = frozen wind imbalance ridge.
Arm ê1 = ê0 + b̂·ΔŜ, ΔŜ = arm Ŝ − frozen Ŝ (€/MWh, walk-forward from walk.py), b̂ = no-intercept OLS of (e − ê0) on ΔŜ
over prior live rows (delivery < D−1 12:00 UTC, expanding, ≥ 90 days). Needs /tmp/sfwind180/{live_rows,arm_*}.parquet.
  physics.py > out_physics.txt"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import walk as W  # noqa: E402  (verbatim sf_refit26 walk; FROZEN fitted at import on the archive only)
core, v1 = W.core, W.v1

lv = pd.read_parquet(W.OUT / "live_rows.parquet")
hist = core.history_frame()
comb = pd.concat([hist, lv[[c for c in lv.columns if c in hist.columns]]]).sort_index()
comb = comb[~comb.index.duplicated(keep="last")]
core.history_frame = lambda: comb
A = core.training_arrays.__wrapped__()
live = A["t"] >= W.D0.value
t = pd.to_datetime(A["t"][live], utc=True)
e = A["E"][live, 1] * 1000.0
e0 = v1.ridge_predict(W.FROZEN["base"]["imb"][1], A["I"][live]) * 1000.0
fz, wd = pd.read_parquet(W.OUT / "arm_frozen.parquet"), pd.read_parquet(W.OUT / "arm_wind.parquet")
X = pd.DataFrame({"e": e, "e0": e0, "s": A["s"][live]}, index=t)
X["ds"] = (wd.on - fz.on).reindex(X.index)
X["sfz"] = fz.on.reindex(X.index)
X = X.dropna()
X["day"] = X.index.floor("D")

# walk-forward b̂ per day
b, rows = {}, []
for day in sorted(X.day.unique()):
    cut = day - pd.Timedelta(hours=12)
    k = X[(X.index < cut) & (X.ds != 0)]
    if k.day.nunique() >= W.WIND_MIN_DAYS:
        b[day] = float((k.ds * (k.e - k.e0)).sum() / (k.ds ** 2).sum())
X["b"] = X.day.map(b)
X["e1"] = X.e0 + X.b * X.ds
Y = X[X.b.notna() & (X.ds != 0)]
print(f"live hours {len(X)}, scored (ΔŜ≠0, b̂ exists) {len(Y)}, days {Y.day.nunique()} {Y.day.min().date()}..{Y.day.max().date()}")
print("b̂ (MW per €/MWh) quantiles:", np.round(np.nanquantile(list(b.values()), [0, .25, .5, .75, 1]), 1))
ok = True
for w, m in (("2025", Y.index.year == 2025), ("2026", Y.index.year == 2026)):
    y = Y[m]
    mae0, mae1 = (y.e - y.e0).abs().mean(), (y.e - y.e1).abs().mean()
    c0, c1 = np.corrcoef(y.e0, y.e)[0, 1], np.corrcoef(y.e1, y.e)[0, 1]
    cr = np.corrcoef(y.ds, y.e - y.e0)[0, 1]
    cs = np.corrcoef(y.ds, y.s - y.sfz)[0, 1]
    # day-block bootstrap of the MAE gain
    rng = np.random.default_rng(0); g = (y.e - y.e0).abs() - (y.e - y.e1).abs()
    gd = g.groupby(y.day).sum(); nh = y.groupby("day").size()
    bs = [gd.iloc[i].sum() / nh.iloc[i].sum() for i in (rng.integers(0, len(gd), len(gd)) for _ in range(2000))]
    p = mae1 < mae0 and c1 > c0
    ok &= p
    print(f"{w}: n {len(y)} h / {y.day.nunique()} d | MAE ê0 {mae0:.1f} MW, ê1 {mae1:.1f} MW (gain {mae0 - mae1:+.2f}, "
          f"boot 5-95% {np.percentile(bs, 5):+.2f}..{np.percentile(bs, 95):+.2f}) | corr ê0 {c0:.4f}, ê1 {c1:.4f} | "
          f"corr(ΔŜ, e−ê0) {cr:+.3f} | corr(ΔŜ, spread−Ŝ_frozen) {cs:+.3f} | pass {p}")
print("Gate 1 PASS" if ok else "Gate 1 FAIL")
