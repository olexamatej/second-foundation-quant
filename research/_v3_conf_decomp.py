"""Bod 1: decomposition of v2 losses at 180 MW (recorded predictions, settled as bot/_v2_backtest.py)."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1])); sys.path.insert(0, str(Path(__file__).parent))
from _v3_conf_eval import settle, summary
from bot._v3_conf import size, conf_table

D = Path("runs/research/v3_conf")
START = pd.Timestamp("2023-07-01", tz="UTC")
for var in ("feeds", "nofeeds"):
    p = pd.read_parquet(D / f"pred_{var}.parquet")
    p["delivery_utc"] = pd.to_datetime(p["delivery_utc"], utc=True)
    p = p[p.delivery_utc >= START].reset_index(drop=True)
    for L, n in ((180, 1), (60, 1)):
        s, q = size(p.s_hat.to_numpy(), p.delivery_utc.dt.hour.to_numpy(), None, L, rule="v2")
        h = settle(p, s, q, n)
        h.to_parquet(D / f"settle_v2_{var}_{L}_{n}.parquet")
        print(var, L, n, summary(h, "v2"))
