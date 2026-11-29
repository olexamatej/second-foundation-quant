"""sf_r8_dd step E: live tables from out/live_reclear.csv and out/live_proxy.csv (60 MW days only)."""
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from stats import HDR, fmt, paired  # noqa: E402

lines = []
R = pd.read_csv(HERE / "out/live_reclear.csv")
P = pd.read_csv(HERE / "out/live_proxy.csv")
P = P[P.cap == 60]
for src, df in (("re-clear (logged-book days)", R), ("proxy (all 60 MW days with Ŝ)", P)):
    g = df.drop(columns=[c for c in df.columns if c in ("hour", "delivery_utc", "s", "spread", "cap")]).groupby("day").sum()
    for cap in ("60", "180"):
        lines.append(f"\n### live {src}, cap {cap}; {g.index.min()}..{g.index.max()}\n" + HDR)
        for kr in ("0.0087", "0.02", "0.028"):
            b = g[f"base|{cap}|{kr}"]
            for v in ("w1.0", "w0.5", "x1.0", "x0.5"):
                lines.append(fmt(f"{v} K{kr}", paired(b, g[f"{v}|{cap}|{kr}"])))
    if "act" in g:
        lines.append(f"rebuilt base vs logged ACT: corr daily {g['act'].corr(g['base|60|0.02']):.3f}, "
                     f"sum ACT {g['act'].sum()/1e3:.0f}k vs base(K0.02) {g['base|60|0.02'].sum()/1e3:.0f}k")
txt = "\n".join(lines)
(HERE / "out/e.txt").write_text(txt + "\n")
print(txt)
