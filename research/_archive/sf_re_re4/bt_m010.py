"""History test (550 d, leaders60 gate engine) of the replicated-leader overlay Ŝ' = Ŝ + κ·m010,
m010 = mean spread of D−1 00–10 UTC (gate-known). Reuses research/leaders60/bt.py with its `lvl<κ>`
variants, swapping L24 for m010.  nice uv run python -I research/sf_re_re4/bt_m010.py --limits 60 --out research/sf_re_re4/out/bt
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import importlib.util  # noqa: E402
_sp = importlib.util.spec_from_file_location("l60bt", Path(__file__).resolve().parents[1] / "leaders60/bt.py")
B = importlib.util.module_from_spec(_sp); sys.modules["l60bt"] = B; _sp.loader.exec_module(B)

_orig = B.features


def features(prices, times):
    F = _orig(prices, times)
    p = prices[prices["spread"].notna()].copy()
    p["h"] = p["delivery_utc"].dt.hour
    m = p[p.h <= 10].groupby("delivery_day")["spread"].mean()
    days = sorted(prices["delivery_day"].unique())
    prev = dict(zip(days[1:], days[:-1]))
    out = {}
    for t, (L24, mh) in F.items():
        d = t.strftime("%Y-%m-%d") if not isinstance(next(iter(prev)), pd.Timestamp) else t.normalize().tz_localize(None)
        pd_ = prev.get(d)
        out[t] = (float(m.get(pd_, np.nan)) if pd_ is not None else np.nan, mh)
    return out


B.features = features
if __name__ == "__main__":
    if "--variants" not in sys.argv:
        sys.argv += ["--variants", "base", "lvl0.15", "lvl0.3", "lvl0.5"]
    B.main()
