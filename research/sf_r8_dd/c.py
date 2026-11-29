"""sf_r8_dd step C: history overlay table from out/bt (b.py). Run: .venv/bin/python -I research/sf_r8_dd/c.py"""
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from stats import HDR, fmt, paired  # noqa: E402

lines = []
for cap in (60, 180):
    lines.append(f"\n### history 550 d, cap {cap} (OOS overlay days 121..550; first 120 d r̂ = 0)\n" + HDR)
    for kr in (0.0087, 0.02, 0.028):
        b = pd.read_csv(HERE / f"out/bt/base_{cap}_k{kr}.csv", index_col="day").pnl
        for w in ("w1.0", "w0.5"):
            a = pd.read_csv(HERE / f"out/bt/{w}_{cap}_k{kr}.csv", index_col="day").pnl
            lines.append(fmt(f"{w} K{kr}", paired(b, a)))
txt = "\n".join(lines)
(HERE / "out/c.txt").write_text(txt + "\n")
print(txt)
