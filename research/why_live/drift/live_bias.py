"""Live-only level overlay test: predictor = -1.2 + 0.235*am1 + k*(expanding/EWMA mean of live daily residual up to D-2)."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from drift import load, daily
h, l = load(); d = daily(l)
d["am1"] = d.am.shift(1); base = -1.195 + 0.235 * d.am1.fillna(0)
r = d.m - base
for name, lvl in {"expanding": r.expanding(3).mean().shift(2), "ewm hl7": r.ewm(halflife=7, min_periods=3).mean().shift(2),
                  "ewm hl14": r.ewm(halflife=14, min_periods=3).mean().shift(2)}.items():
    for k in (0, 0.5, 1.0):
        p = base + k * lvl.fillna(0); e = (d.m - p)
        # sign-trading proxy: pnl per MWh of trading sign(p) at daily mean spread
        print(f"{name:10s} k={k}: rmse {np.sqrt((e**2).mean()):.2f} mean err {e.mean():.2f} sign-pnl/MWh {(np.sign(p)*d.m).mean():.2f}")
