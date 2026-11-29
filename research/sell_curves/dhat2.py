"""Round 2: is the curve-implied DA (cpimp = cp(D-1) + impA) a better DA forecast than our logged D_hat, and does the gap
(D_hat - cpimp) predict the spread beyond S_hat?  D_hat = runs/live/v2rd_dhat.jsonl snapshot 05:2x UTC (gate-time log, 2025-01-07..).
  .venv/bin/python -I research/sell_curves/dhat2.py > research/sell_curves/out2_dhat.txt
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
from common2 import TMP, era, ROOT
m = pd.read_parquet(TMP / "hourly_c.parquet")
B = pd.read_parquet(TMP / "base.parquet")[["t", "da"]]
Dh = pd.DataFrame([json.loads(l) for l in open("/tmp/sell_curves2/v2rd_dhat.jsonl") if l.strip().startswith("{")])
Dh["t"] = pd.to_datetime(Dh.delivery_utc, utc=True); Dh = Dh.drop_duplicates("t", keep="last")[["t", "d_hat"]]
m = m.merge(B, on="t", how="left").merge(Dh, on="t", how="left")
m["cpimp"] = m.cp1 + m.impA; m["gap"] = m.d_hat - m.cpimp
m["era"] = [era(d) for d in m.day]
x = m.dropna(subset=["da", "d_hat", "cpimp"])
print("hours with da, d_hat, cpimp:", len(x), x.day.min(), x.day.max())
for e, g in x.groupby("era"):
    print(f"{e}: MAE d_hat {np.abs(g.da - g.d_hat).mean():6.2f}  cpimp {np.abs(g.da - g.cpimp).mean():6.2f}  naive cp(D-1) "
          f"{np.abs(g.da - g.cp1).mean():6.2f} | corr(da-d_hat, cpimp-d_hat) {(g.da - g.d_hat).corr(g.cpimp - g.d_hat):+.3f} n{len(g)}")
    g6 = g[g.h >= 6]
    X = np.c_[np.ones(len(g6)), g6.S, g6.gap]; b = np.linalg.lstsq(X, g6.y, rcond=None)[0]
    e_ = g6.y - X @ b; cov = np.linalg.inv(X.T @ X) * (e_ @ e_) / (len(g6) - 3)
    print(f"    hourly y ~ S + gap(06-23): b_gap {b[2]:+.3f} (t {b[2] / np.sqrt(cov[2, 2]):+.1f}); b_S {b[1]:+.2f}")
    d = g6.groupby("day").agg(y=("y", "mean"), S=("S", "mean"), gap=("gap", "mean"))
    X = np.c_[np.ones(len(d)), d.S, d.gap]; b = np.linalg.lstsq(X, d.y, rcond=None)[0]
    e_ = d.y - X @ b; cov = np.linalg.inv(X.T @ X) * (e_ @ e_) / (len(d) - 3)
    print(f"    daily  y ~ S + gap: b_gap {b[2]:+.3f} (t {b[2] / np.sqrt(cov[2, 2]):+.1f}) n{len(d)}")
m.to_parquet(TMP / "hourly_cd.parquet")
