"""Task 1: does the live DA still clear on the fixed provider blend? Refit weights on live curves vs outlook.

Supply offered at price <= 0 = renewable bids (discovery §3); min demand ≈ inflexible load. NNLS-free OLS on the 8
renewable provider columns (and 4 load columns), with history-weight residuals for comparison.
"""
import numpy as np
import pandas as pd
from common import DA_WEIGHTS, PROV, live_curves, live_hours, CACHE
import json

# outlook for every curve hour (outlook exists even where realised is missing): rebuild from data files without filter
rows = {}
for f in sorted(CACHE.glob("data_*.json")):
    d = json.loads(f.read_text())
    for o in d["outlook"]:
        rows[o["delivery_start"]] = o
O = pd.DataFrame(rows.values())
O["t"] = pd.to_datetime(O["delivery_start"], utc=True)
C = live_curves()
df = O.merge(C, on="t").sort_values("t", ignore_index=True)
df["day"] = df.t.dt.strftime("%Y-%m-%d")
print(f"live hours with outlook+curves: {len(df)}  days {df.day.nunique()}  {df.day.min()}..{df.day.max()}")

sol = [f"solar_{p}" for p in PROV]
win = [f"wind_{p}" for p in PROV]
lod = [f"load_{p}" for p in PROV]
blend_hist = sum(w * df[c] for w, c in zip(DA_WEIGHTS["solar"], sol)) + sum(w * df[c] for w, c in zip(DA_WEIGHTS["wind"], win))
r = df["sup_le0"] - blend_hist
print("\n[supply<=0 vs HISTORY blend]")
print(f"  resid mean {r.mean():.1f} MW, sd {r.std():.1f}, rmse {np.sqrt((r**2).mean()):.1f}, max|r| {r.abs().max():.1f}, "
      f"R2 {1 - r.var() / df.sup_le0.var():.6f}")
for half, m in [("early", df.day < "2025-01-25"), ("late", df.day >= "2025-01-25")]:
    print(f"  {half}: rmse {np.sqrt((r[m]**2).mean()):.1f} MW (n={m.sum()})")

X = df[sol + win].to_numpy(float)
y = df["sup_le0"].to_numpy(float)
b, *_ = np.linalg.lstsq(X, y, rcond=None)
e = y - X @ b
print("\n[refit, no intercept] solar", np.round(b[:4], 4), " wind", np.round(b[4:], 4))
print("  history          solar", DA_WEIGHTS["solar"], " wind", DA_WEIGHTS["wind"])
print(f"  refit rmse {np.sqrt((e**2).mean()):.2f} MW, R2 {1 - e.var() / y.var():.6f}")
Xi = np.c_[X, np.ones(len(X))]
bi, *_ = np.linalg.lstsq(Xi, y, rcond=None)
print(f"  with intercept: intercept {bi[-1]:.2f} MW")

# load: min demand vs average of 4 providers (discovery: rmse 49 MW)
lm = df[lod].mean(axis=1)
rl = df["dem_min"] - lm
print("\n[min demand vs equal-weight load]  resid mean {:.1f}, sd {:.1f}, rmse {:.1f}".format(rl.mean(), rl.std(), np.sqrt((rl**2).mean())))
bl, *_ = np.linalg.lstsq(df[lod].to_numpy(float), df["dem_min"].to_numpy(float), rcond=None)
el = df["dem_min"].to_numpy(float) - df[lod].to_numpy(float) @ bl
print("  refit load weights", np.round(bl, 4), f" rmse {np.sqrt((el**2).mean()):.1f}")
f3 = df["dem_min"] - df["load_forecaster_3"]
print(f"  F3 alone rmse {np.sqrt((f3**2).mean()):.1f}")
