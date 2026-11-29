"""Solar ON vs OFF on the 550-day engine (same settlement as research/aggr/h1_hist/run.py): v2rb (top0) and v2rs
(agg20_0.5) books at 60/180 MW, 10 orders/side. ON: Ŝ += solar_adjustment (research/solar180/adj.py), OFF: recorded Ŝ.
Writes per-hour pnl to out/hours_<sizer>_<on|off>_<L>.parquet.

  nice -n 19 .venv/bin/python research/solar180/hist.py
"""
from __future__ import annotations

import sys, time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research" / "sizing"))
import evaluate as ev  # noqa: E402
from bot import backtest as bk  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402

OUT = ROOT / "research" / "solar180" / "out"
_G: dict = {}


def _init(rec, px, curves):
    _G.update(rec=rec, px=px, curves=curves)


def settle(job):
    sz, sol, limit = job
    rec, px, curves = _G["rec"], _G["px"], _G["curves"]
    fn, rows = ev._sizer(sz), []
    for r in rec.itertuples(index=False):
        t = r.delivery_utc
        s = r.s_hat + (r.adj if sol == "on" else 0.0)
        ob = fn(s, r.d_hat + r.shift, limit, 10, -500.0, 4000.0)
        cv = curves.get(t)
        if not ob or cv is None or t not in px.index:
            rows.append((r.day, t.hour, 0.0, 0.0)); continue
        pr = px.loc[t]
        if not np.isfinite(pr["realised"]):
            continue
        b0, p, fills = clear_book(*cv, ob)
        net = sum(f if s_ == "buy" else -f for (s_, _, _), f in zip(ob, fills))
        da = pr["da"] + (p - b0)
        realised = pr["realised"] - REALISED_K_IMBALANCE * net
        rows.append((r.day, t.hour, net * (realised - da), net))
    return sz, sol, limit, pd.DataFrame(rows, columns=["day", "hour", "pnl", "net"])


def main():
    rec = pd.concat([pd.read_parquet(f) for f in sorted((ROOT / "runs/research/sizing/v2rb").glob("rec_*.parquet"))])
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    adj = pd.concat([pd.read_csv(f) for f in OUT.glob("adj_*.csv")])
    adj["delivery_utc"] = pd.to_datetime(adj["delivery_utc"], utc=True)
    rec = rec.merge(adj.drop_duplicates("delivery_utc")[["delivery_utc", "adj"]], on="delivery_utc", how="inner")
    print("rows", len(rec), "days", rec["day"].nunique(), flush=True)
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    prices, curves = bk.load_prices(archive), load_curves(archive)
    curves = {t: curves[t] for t in rec["delivery_utc"] if t in curves}
    px = prices.set_index("delivery_utc")
    jobs = [(sz, sol, L) for L in (180.0, 60.0) for sz in ("agg20_0.5", "top0") for sol in ("on", "off")]
    t0 = time.time()
    with Pool(3, initializer=_init, initargs=(rec, px, curves)) as pool:
        for sz, sol, L, d in pool.imap_unordered(settle, jobs):
            d.to_parquet(OUT / f"hours_{sz}_{sol}_{L:g}.parquet")
            print(sz, sol, L, round(d["pnl"].sum()), f"{time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
