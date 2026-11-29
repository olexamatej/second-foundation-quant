"""dayside_leaders step D: history 2023-07..2024-12 test of the leader-free day tilt Ŝ' = Ŝ + c·L̂_D, L̂ = leader-side
ridge frozen on all live days (common gate features) applied to archive features; leaders60 gate engine (DA re-clear on
archive curves + realised self-impact kreal), v2rs+H13 book, cap 60. Secondary: yz = walk-forward ŷ on history rescaled.
Writes data/dayside_leaders/bt/*.csv. Run: nice .venv/bin/python -I research/dayside_leaders/d_hist.py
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
DATA = ROOT / "data/dayside_leaders"
_sp = importlib.util.spec_from_file_location("l60bt", ROOT / "research/leaders60/bt.py")
B = importlib.util.module_from_spec(_sp); sys.modules["l60bt"] = B; _sp.loader.exec_module(B)


def s_adj(name, s, h, sig, mh):  # L24 slot carries (L̂_D, yz_D)
    if name == "base":
        return s
    lh, yz = sig
    if name.startswith("yfree"):
        return s + float(name[5:]) * (yz if np.isfinite(yz) else 0.0)
    return s + float(name[1:]) * (lh if np.isfinite(lh) else 0.0)


def book(name, s, d, cap, n, mh):
    return B.v2rs(s, d, cap, n, -500.0, 4000.0, off=10.0 if abs(s) < 13 else 20.0)


B.s_adj = s_adj
B.book = book


def main():
    H = pd.read_parquet(DATA / "pred_hist.parquet")
    Lv = pd.read_parquet(DATA / "pred_live.parquet")
    H["yz"] = H.yhat_wf / H.yhat_wf.std() * Lv.Lhat.std()
    sig = {k.strftime("%Y-%m-%d"): (float(a), float(b)) for k, a, b in zip(H.index, H.Lhat, H.yz)}
    rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob("runs/research/sizing/rec_*.parquet"))])
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    archive = B.bk.newest_archive(B.bk.DEFAULT_HISTORY)
    prices = B.bk.load_prices(archive)
    curves = B.load_curves(archive)
    curves = {t: curves[t] for t in rec["delivery_utc"] if t in curves}
    feats = {t: (sig.get(t.strftime("%Y-%m-%d"), (np.nan, np.nan)), {}) for t in rec["delivery_utc"]}
    px = prices.set_index("delivery_utc")
    out = DATA / "bt"
    out.mkdir(parents=True, exist_ok=True)
    for kr in (0.0087, 0.02, 0.028):
        jobs = [(v, 60.0, 10) for v in ("base", "c10", "c20", "c40", "yfree20")]
        with Pool(5, initializer=B._init, initargs=(rec, px, curves, feats, kr)) as pool:
            for name, L, d in pool.imap_unordered(B.settle, jobs):
                d.to_csv(out / f"{name}_{L:g}_k{kr}.csv", index=False)
                print(kr, name, L, round(d.pnl.sum()), flush=True)


if __name__ == "__main__":
    main()
