"""Out-of-sample extension of cf.py (same pre-declared variants, same code path), for windows cf.py never saw:
  OOS26  2026-06-22 .. last settled day with curves (after the MJ26 window that motivated SF_V2RB_SOLAR=1)
  S25b   2025-07-31 .. 2025-09-30 (summer 2025, 20 MW era; evaluated @20/1 order and @60/10 as cf.py does)
Read-only, no API (inputs come from the sf-shadow caches). Output: data/sf_mayjun/cf_days_oos.parquet + printed table.

  .venv/bin/python research/sf_mayjun/cf_oos.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cf  # noqa: E402

cf.WIN26 = ("2026-06-22", "2099-12-31")
cf.WIN25 = ("2025-07-31", "2025-09-30")
P = cf.OUT / "cf_days_oos.parquet"


def table(D: pd.DataFrame) -> None:
    def cell(x):
        x = x.dropna()
        t = x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else np.nan
        ex5 = x.drop(x.nlargest(5).index).mean() if len(x) > 5 else np.nan
        return f"{x.mean():+6.0f} (t {t:+.1f}) [ex5 {ex5:+6.0f}] pos {(x > 0).mean():.2f}"
    for name, sel in (("OOS26 06-22.. @60", (D.day >= "2026-06-22") & (D.cap == "60")),
                      ("S25b 07-31..09-30 @20", (D.day < "2026") & (D.cap == "20")),
                      ("S25b 07-31..09-30 @60", (D.day < "2026") & (D.cap == "60"))):
        g = D[sel]
        if g.empty:
            continue
        print(f"{name:24s} n {len(g):3d} {g.day.min()}..{g.day.max()} live/d {g['live@0.0195'].mean():+7.0f}")
        for v in ("solar", "s25cfg", "night"):
            print(f"    {v:7s} " + " | ".join(f"K{K}: " + cell(g[f'{v}@{K}'] - g[f'live@{K}']) for K in cf.KS))
        for m, gm in g.groupby(g.day.str[:7]):
            print(f"    {m} solar K0.0195: " + cell(gm["solar@0.0195"] - gm["live@0.0195"]))
        h = np.vstack(g["solar@h"].to_numpy()) - np.vstack(g["live@h"].to_numpy())
        print("    solar by block €/d: " + " | ".join(f"{a:02d}-{b:02d} {h[:, a:b + 1].sum(1).mean():+6.0f}"
                                                 for a, b in ((6, 8), (9, 15), (16, 19), (20, 23))))
        if (g.cap == "60").all() and "parity" in g:
            print(f"    live-book parity mean {g.parity.mean():.3f}")


if __name__ == "__main__":
    if "--table" not in sys.argv:
        orig = cf.OUT / "cf_days.parquet"
        keep = orig.read_bytes() if orig.exists() else None
        try:
            cf.main()  # writes cf_days.parquet; moved to the OOS path, original restored
            (cf.OUT / "cf_days.parquet").rename(P)
        finally:
            if keep is not None:
                orig.write_bytes(keep)
    table(pd.read_parquet(P))
