"""β-sizing neighbourhood on the new days (robustness of the oos.py β=0.10 cap 180 result). Same harness as oos.py."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "r3_N3"))
sys.argv = [sys.argv[0]]
import importlib.util
from common import pnl_hourly, hac_t, reclear_book  # noqa
import oos  # runs oos once (prints); reuse its objects
H, recs, beta_fn, ladder_fn, s = oos.H, oos.recs, oos.beta_fn, oos.ladder_fn, oos.s
SPLIT = oos.SPLIT
base = oos.R["BASE Q60"]
V = {f"β={b} cap {c}": beta_fn(b, c) for b, c in [(0.07, 180), (0.10, 60), (0.10, 120), (0.15, 180), (0.20, 180)]}
for k, f in V.items():
    n_, pb = reclear_book(recs, f)
    mw = np.abs(n_).mean()
    for g in (0.0, 0.31):
        dh = pd.Series(pnl_hourly(H, n_, pb, 0.0195, g) - pnl_hourly(H, *base, 0.0195, g), index=H.index)
        d = dh.groupby(dh.index.floor("D")).sum(); o, n = d[d.index < SPLIT], d[d.index >= SPLIT]
        print(f"{k:16s} γ={g}: OLD {o.mean():+6.0f} t {hac_t(o.to_numpy()):+.2f} | NEW {n.mean():+6.0f} t {hac_t(n.to_numpy()):+.2f} ex5 {n.drop(n.nlargest(5).index).sum()/1e3:+.0f}k | mean|net| {mw:.0f} MW")
print("BASE Q60 mean|net|", np.abs(base[0]).mean(), "| β0.10/180 mean|net|", np.abs(oos.R["β=0.10 cap 180"][0]).mean())
