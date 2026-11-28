"""H1/H2 history: aggressive-limit variants on the 550-day engine, re-settling recorded v2rb predictions
(runs/research/sizing/v2rb/rec_*.parquet). Same settlement as research/sizing/evaluate.settle (zero-team curves
re-clear, realised − K·net), plus per-order logging for the base (fill frac, edge = sgn·(realised − DA)).

Bases: v2rb (limits off D̂ + shift) and no_dhat (limits off D̂, shift 0).
Variants: top<P> whole-book offset, agg<P>_0.5 half-book (agg20_0.5 = v2rs), h<P>_<a>_<b> whole-book P only in UTC hours a..b.

  nice -n 19 .venv/bin/python research/aggr/h1_hist/run.py
"""
from __future__ import annotations

import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research" / "sizing"))

import evaluate as ev  # noqa: E402
from bot import backtest as bk  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402

OUT = ROOT / "research" / "aggr" / "h1_hist" / "out"
VARIANTS = ["top0", "top10", "top20", "top40", "top60", "agg20_0.5", "agg40_0.5", "h40_16_19", "h40_16_23"]
BASES = ["v2rb", "no_dhat"]
LIMITS = [60.0, 180.0]
_G: dict = {}


def book(name, s, d, cap, n, hour):
    q = min(cap, abs(s) / (2 * ev.K0)) if np.isfinite(s) else 0.0
    if name.startswith("h"):
        p, a, b = (float(x) for x in name[1:].split("_"))
        return ev.tranches(s, d, q, n, -500.0, 4000.0, off=p if a <= hour <= b else 0.0)
    return ev._sizer(name)(s, d, cap, n, -500.0, 4000.0)


def _init(rec, px, curves):
    _G.update(rec=rec, px=px, curves=curves)


def settle(job):
    base, name, limit, n = job
    rec, px, curves = _G["rec"], _G["px"], _G["curves"]
    days, orders = [], []
    log = name == "top0"
    for day, g in rec.groupby("day", sort=True):
        pnl = mwh = 0.0
        for r in g.itertuples(index=False):
            t = r.delivery_utc
            d = r.d_hat + (r.shift if base == "v2rb" else 0.0)
            ob = book(name, r.s_hat, d, limit, n, t.hour)
            cv = curves.get(t)
            if not ob or cv is None or t not in px.index:
                continue
            pr = px.loc[t]
            if not np.isfinite(pr["realised"]):
                continue
            b0, p, fills = clear_book(*cv, ob)
            net = sum(f if s == "buy" else -f for (s, _, _), f in zip(ob, fills))
            da = pr["da"] + (p - b0)
            realised = pr["realised"] - REALISED_K_IMBALANCE * net
            pnl += net * (realised - da)
            mwh += abs(net)
            if log:
                sg = 1.0 if ob[0][0] == "buy" else -1.0
                # counterfactual edge of an unfilled MW: settles at this hour's DA, realised as after our fills
                for (s, lim, v), f in zip(ob, fills):
                    orders.append((day, t.hour, lim, v, f, sg * (realised - da), sg * (lim - da)))
        days.append({"day": day, "pnl": pnl, "filled_mwh": mwh})
    od = pd.DataFrame(orders, columns=["day", "hour", "limit", "vol", "fill", "edge", "lim_minus_da"]) if log else None
    return base, name, limit, pd.DataFrame(days), od


def main():
    rec = pd.concat([pd.read_parquet(f) for f in sorted((ROOT / "runs/research/sizing/v2rb").glob("rec_*.parquet"))])
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    prices, curves = bk.load_prices(archive), load_curves(archive)
    curves = {t: curves[t] for t in rec["delivery_utc"] if t in curves}
    px = prices.set_index("delivery_utc")
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [(b, v, L, 10) for L in LIMITS[::-1] for b in BASES for v in VARIANTS]
    t0 = time.time()
    with Pool(4, initializer=_init, initargs=(rec, px, curves)) as pool:
        for b, v, L, d, od in pool.imap_unordered(settle, jobs):
            d.to_csv(OUT / f"{b}_{v}_{L:g}.csv", index=False)
            if od is not None:
                od.to_parquet(OUT / f"orders_{b}_{L:g}.parquet")
            print(b, v, L, round(d["pnl"].sum()), f"{time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
