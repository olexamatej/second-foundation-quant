"""Paired daily comparison of v4 ablation runs against a reference run (same engine, same days).

  uv run python research/_v4_paired.py --ref base=v2r --cfg base=v2r,k=0.028 base=v2r,conf --limit-mw 60 180
Reads runs/research/v4/abl/<tag>_<MW>_10.csv (tag as in _v4_ablate.py). Prints mean daily diff, its t-stat,
share of days better, and the 30 d / 90 d / total diff.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


def tag(cfg: str) -> str:
    return cfg.replace(",", "+").replace("=", "")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", required=True)
    ap.add_argument("--cfg", nargs="+", required=True)
    ap.add_argument("--limit-mw", nargs="+", type=float, default=[60.0, 180.0])
    ap.add_argument("--dir", type=Path, default=Path("runs/research/v4/abl"))
    a = ap.parse_args()
    for lim in a.limit_mw:
        ref = pd.read_csv(a.dir / f"{tag(a.ref)}_{lim:g}_10.csv")
        for c in a.cfg:
            d = pd.read_csv(a.dir / f"{tag(c)}_{lim:g}_10.csv")
            m = ref[["day", "pnl"]].merge(d[["day", "pnl"]], on="day", suffixes=("_ref", ""))
            x = (m["pnl"] - m["pnl_ref"]).to_numpy()
            t = x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if x.std() > 0 else 0.0
            print(f"{lim:g} MW {c} vs {a.ref}: n {len(x)}, mean {x.mean():+.0f}/day, t {t:+.2f}, "
                  f"better {np.mean(x > 0):.0%} (equal {np.mean(x == 0):.0%}), "
                  f"30d {x[-30:].sum():+.0f}, 90d {x[-90:].sum():+.0f}, all {x.sum():+.0f}")


if __name__ == "__main__":
    main()
