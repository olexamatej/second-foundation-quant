"""One-off: derive the zero-team market price sets from history -> research/orders_decode/market_sets.json.

Verified on all 17 544 history hours: flexible demand bids at the SAME 552 on-grid prices every hour;
renewable supply uses a small fixed set of on-grid prices in [-18.8, -0.4]; thermal is off-grid.
"""
import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
H = next((ROOT / "data" / "history").iterdir())
dset, ren, thermal_lo, n = None, set(), 1e9, 0
for f in sorted(glob.glob(str(H / "day_ahead_curves" / "*.parquet"))):
    c = pd.read_parquet(f)
    for _, g in c.groupby("delivery_utc"):
        p = g.price_eur_mwh.values
        S = g.cumulative_supply_mw.values
        D = g.cumulative_demand_mw.values
        dD = D - np.r_[D[1:], 0.0]
        dS = np.diff(S, prepend=0.0)
        on = np.abs(p * 10 - np.round(p * 10)) < 1e-6
        ps = set(np.round(p[(dD > 1e-9) & (p < 1200)], 4).tolist())
        dset = ps if dset is None else dset & ps
        ren |= set(np.round(p[(dS > 1e-9) & on], 4).tolist())
        thermal_lo = min(thermal_lo, float(dS[(dS > 1e-9) & ~on].min(initial=1e9)))
        n += 1
out = dict(n_hours=n, demand_prices=sorted(dset), renewable_prices=sorted(ren), thermal_min_step_mw=thermal_lo)
(Path(__file__).parent / "market_sets.json").write_text(json.dumps(out))
print(n, len(dset), len(ren), thermal_lo)
