"""sf_r8_dd step G (from b.py): history sign check of S1 Ŝ' = Ŝ − (1−β)·shm_D (β 0.24 / 0.5).
Original step B doc: history overlay Ŝ' = Ŝ + w·r̂_D (walk-forward r̂ from a.py; r̂ = 0 before the first OOS day)
on the leaders60 gate engine (550 d, DA re-clear on archive curves + realised self-impact kreal), v2rs+H13 book.
Run: nice .venv/bin/python -I research/sf_r8_dd/b.py
"""
from __future__ import annotations

import importlib.util
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
_sp = importlib.util.spec_from_file_location("l60bt", ROOT / "research/leaders60/bt.py")
B = importlib.util.module_from_spec(_sp); sys.modules["l60bt"] = B; _sp.loader.exec_module(B)

RH: dict = {}


def s_adj(name, s, h, L24, mh):  # L24 slot carries r̂_D
    if name == "base":
        return s
    return s - float(name[2:]) * L24


def book(name, s, d, cap, n, mh):  # v2rs with H13 (+10 instead of +20 when |Ŝ'| < 13), as live
    off = 10.0 if abs(s) < 13 else 20.0
    return B.v2rs(s, d, cap, n, -500.0, 4000.0, off=off)


B.s_adj = s_adj
B.book = book


def main():
    days = pd.read_parquet(HERE / "out/days_hist.parquet")
    rh = days.shm
    rh.index = rh.index.strftime("%Y-%m-%d")
    rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob("runs/research/sizing/rec_*.parquet"))])
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    archive = B.bk.newest_archive(B.bk.DEFAULT_HISTORY)
    prices = B.bk.load_prices(archive)
    curves = B.load_curves(archive)
    curves = {t: curves[t] for t in rec["delivery_utc"] if t in curves}
    feats = {t: (float(rh.get(t.strftime("%Y-%m-%d"), np.nan)), {}) for t in rec["delivery_utc"]}
    px = prices.set_index("delivery_utc")
    out = HERE / "out/bt_s1"
    out.mkdir(parents=True, exist_ok=True)
    for kr in (0.0087, 0.02, 0.028):
        jobs = [(v, L, 10) for L in (60.0, 180.0) for v in ("base", "S10.76", "S10.5")]
        with Pool(6, initializer=B._init, initargs=(rec, px, curves, feats, kr)) as pool:
            for name, L, d in pool.imap_unordered(B.settle, jobs):
                d.to_csv(out / f"{name}_{L:g}_k{kr}.csv", index=False)
                print(kr, name, L, round(d.pnl.sum()), flush=True)


if __name__ == "__main__":
    main()
