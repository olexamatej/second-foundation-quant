"""≤10 min look: does the day / evening residual of the base book line up with gate-known fundamentals?"""
import numpy as np, pandas as pd
from cands import D
W = {"hist 23-07..24-12": ("2023-07-01", "2024-12-31"), "live 25-01..07-30": ("2025-01-01", "2025-07-30"),
     "live 07-31..10-31": ("2025-07-31", "2025-10-31"), "live 11-01..": ("2025-11-01", "2026-12-31")}
for w, (a, b) in W.items():
    x = D.loc[a:b]
    print(f"\n{w} n={len(x)} mean res {x.res.mean():.2f} (ev {x.res_ev.mean():.2f}); lag1 autocorr res {x.res.autocorr():.2f}")
    for f in ("wind", "netload", "load", "nl_rel", "da_lag", "wkend", "nl_ev", "ramp", "wind_ev"):
        print(f"  corr {f:8s} res {x[f].corr(x.res):+.3f}  res_ev {x[f].corr(x.res_ev):+.3f}")
