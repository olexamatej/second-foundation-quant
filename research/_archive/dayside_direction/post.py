"""Descriptive follow-ups (NOT pre-registered): C vs our book paired, by era; overlay by era; full vs naive.

  nice .venv/bin/python -I research/dayside_direction/post.py | tee research/dayside_direction/out_post.txt
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

import eval as ev

warnings.filterwarnings("ignore")


def main():
    B = pd.read_parquet(ev.D_ / "books_primary.parquet")
    gh, gl = B.loc["hist"], B.loc["live"]
    e60 = gl.index >= pd.Timestamp("2025-07-31", tz="UTC")
    for lab, g in (("hist OOS", gh), ("live all", gl), ("live 20MW era", gl[~e60]), ("live 60MW era", gl[e60])):
        print(f"{lab:14s} base {g.base.mean():7.0f}  C {g.C.mean():7.0f}  C−base {ev.stats(g.C - g.base)}")
        print(f"{'':14s} overlay D {ev.stats(g.D)}")
        print(f"{'':14s} corr(C, base) daily {np.corrcoef(g.C, g.base)[0, 1]:+.2f}")
    # 50/50 blend vs base (both at 60 MW cap scaled to 30+30)
    print("\n(blend = 0.5·our + 0.5·C positions is ~ overlay at w 0.5 when unclipped; see D)")


if __name__ == "__main__":
    main()
