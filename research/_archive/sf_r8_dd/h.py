"""sf_r8_dd step H: S1 tables. History (out/bt_s1) and live OOS 2026-02-01.. (out/s1_*.csv), 60 MW days."""
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from stats import HDR, fmt, paired  # noqa: E402

L = []
for cap in (60, 180):
    L.append(f"\n### S1 history 550 d (sign check), cap {cap}\n" + HDR)
    for kr in (0.0087, 0.02, 0.028):
        b = pd.read_csv(HERE / f"out/bt_s1/base_{cap}_k{kr}.csv", index_col="day").pnl
        for v, nm in (("S10.76", "S1 β0.24"), ("S10.5", "S1b β0.5")):
            L.append(fmt(f"{nm} K{kr}", paired(b, pd.read_csv(HERE / f"out/bt_s1/{v}_{cap}_k{kr}.csv", index_col="day").pnl)))
R = pd.read_csv(HERE / "out/s1_reclear.csv")
P = pd.read_csv(HERE / "out/s1_proxy.csv")
P = P[P.cap == 60]
for src, df in (("re-clear", R), ("proxy", P)):
    g = df.drop(columns=[c for c in df.columns if c in ("hour", "delivery_utc", "s", "spread", "cap")]).groupby("day").sum()
    for win, a, b_ in (("OOS 2026-02-01..", "2026-02-01", "2099"), ("in-sample ..2026-01-31", "2000", "2026-01-31")):
        gg = g[(g.index >= a) & (g.index <= b_)]
        if gg.empty:
            continue
        for cap in ("60", "180"):
            L.append(f"\n### S1 live {src} {win} cap {cap}; {gg.index.min()}..{gg.index.max()}\n" + HDR)
            for kr in ("0.0087", "0.02", "0.028"):
                for v, nm in (("S1", "S1 β0.24"), ("S1b", "S1b β0.5")):
                    L.append(fmt(f"{nm} K{kr}", paired(gg[f"base|{cap}|{kr}"], gg[f"{v}|{cap}|{kr}"])))
txt = "\n".join(L)
(HERE / "out/h.txt").write_text(txt + "\n")
print(txt)
