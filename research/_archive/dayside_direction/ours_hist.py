"""History 'our book' net MW per hour: the live-config v2rs ladder (00–05 off, H13 on, cap 60, 10 orders) re-cleared on
archive curves, exactly the research/sf_mayjun/hist.py 'live' variant, but storing net MW per hour.

  nice .venv/bin/python -I research/dayside_direction/ours_hist.py -> data/dayside_direction/ours_hist.parquet
"""
from __future__ import annotations

import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot import backtest as bk, strategy_v2rs as rs  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402

CAP, N, LO, HI = 60.0, 10, -500.0, 4000.0
_G: dict = {}


def _init(curves):
    _G["curves"] = curves


def run(rows):
    out = []
    for r in rows.itertuples(index=False):
        t = r.delivery_utc
        cv = _G["curves"].get(t)
        net = 0.0
        if cv is not None and t.hour >= 6 and np.isfinite(r.s_hat) and r.s_hat != 0:
            ob = rs.ladder(r.s_hat, r.d_hat + r.shift, CAP, N, LO, HI)
            if ob:
                base, p, fills = clear_book(*cv, ob)
                net = sum(f if sd == "buy" else -f for (sd, _, _), f in zip(ob, fills))
        out.append((t, net))
    return out


def main():
    rec = pd.concat([pd.read_parquet(f) for f in sorted((ROOT / "runs/research/sizing/v2rb").glob("rec_*.parquet"))], ignore_index=True)
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    curves = load_curves(bk.newest_archive(bk.DEFAULT_HISTORY))
    curves = {t: curves[t] for t in rec.delivery_utc if t in curves}
    chunks = [g[["delivery_utc", "s_hat", "d_hat", "shift"]] for _, g in rec.groupby("day", sort=True)]
    with Pool(6, initializer=_init, initargs=(curves,)) as pool:
        res = pool.map(run, chunks, chunksize=10)
    D = pd.DataFrame([x for c in res for x in c], columns=["delivery_utc", "our"])
    D.to_parquet(ROOT / "data/dayside_direction/ours_hist.parquet")
    print(len(D), D.our.abs().mean())


if __name__ == "__main__":
    main()
