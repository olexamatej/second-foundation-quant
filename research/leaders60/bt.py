"""Gate-engine backtest (550 d, 2023-07..2024-12, DA-curve re-clear + realised self-impact, as research/crowd180/bt.py)
of drift overlays that copy the leaders' 60 MW edge onto the v2rs book. All inputs are known at the gate (D−1 12:00 UTC).

  base        v2rs book on recorded Ŝ (= crowd180 'base', N=0)
  lvl<κ>      Ŝ' = Ŝ + κ·L24,   L24 = mean spread of the last 24 settled hours before the gate (daily direction)
  hd<N>_<κ>   Ŝ' = Ŝ + κ·m_h,   m_h = mean spread of the same hour over its last N settled days (hourly drift)
  hbs<X>      Ŝ' = Ŝ + X·b_h,   b_h = +1 (06–16 UTC), −1 (20–23 UTC), else 0 (dashboard 'hourly bias')
  agst<f>     v2rs book, q × f in hours where sign(Ŝ) ≠ sign(m_h, N=14) (shrink bets against the drift)

  nice -n 19 uv run python -I research/leaders60/bt.py --limits 60 180 --out research/leaders60/out/bt
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/sizing")); sys.path.insert(0, str(ROOT / "research/crowd180"))

from bot import backtest as bk  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bt import v2rs  # noqa: E402  (research/crowd180/bt.py)
from evaluate import K0, tranches  # noqa: E402

HB = np.zeros(24); HB[6:17] = 1.0; HB[20:24] = -1.0


def s_adj(name, s, h, L24, mh):
    if name == "base" or name.startswith("agst"):
        return s
    if name.startswith("lvl"):
        return s + float(name[3:]) * L24
    if name.startswith("hd"):
        N, k = name[2:].split("_")
        return s + float(k) * mh[int(N)]
    if name.startswith("hbs"):
        return s + float(name[3:]) * HB[h]
    raise ValueError(name)


def book(name, s, d, cap, n, mh):
    lo, hi = -500.0, 4000.0
    if name.startswith("agst") and np.isfinite(mh[14]) and np.sign(s) != np.sign(mh[14]):
        f = float(name[4:])
        q = min(cap, abs(s) / (2 * K0)) * f
        if q <= 0 or not np.isfinite(s):
            return []
        na = max(1, round(n * 0.5))
        return tranches(s, d, q * 0.5, na, lo, hi, off=20.0) + tranches(s, d, q * 0.5, n - na, lo, hi)
    return v2rs(s, d, cap, n, lo, hi)


_G: dict = {}


def _init(rec, px, curves, feats, kreal):
    _G.update(rec=rec, px=px, curves=curves, feats=feats, kreal=kreal)


def settle(job):
    name, limit, n = job
    rec, px, curves, feats = _G["rec"], _G["px"], _G["curves"], _G["feats"]
    out = []
    for day, g in rec.groupby("day", sort=True):
        pnl = mwh = 0.0
        for r in g.itertuples(index=False):
            t = r.delivery_utc
            cv = curves.get(t)
            if cv is None or t not in px.index:
                continue
            pr = px.loc[t]
            if not np.isfinite(pr["realised"]):
                continue
            L24, mh = feats[t]
            s = s_adj(name, r.s_hat, t.hour, L24, mh)
            if not np.isfinite(s):
                s = r.s_hat
            ob = book(name, s, r.d_hat + r.shift, limit, n, mh)
            if not ob:
                continue
            base, p, fills = clear_book(*cv, ob)
            net = sum(f if sd == "buy" else -f for (sd, _, _), f in zip(ob, fills))
            da = pr["da"] + (p - base)
            realised = pr["realised"] - _G["kreal"] * net
            pnl += net * (realised - da)
            mwh += abs(net)
        out.append({"day": day, "pnl": pnl, "mwh": mwh})
    return name, limit, pd.DataFrame(out)


def features(prices: pd.DataFrame, times) -> dict:
    """t -> (L24, {N: m_h}) using only rows with end_utc <= gate of t's delivery day."""
    p = prices[prices["spread"].notna()].sort_values("end_utc")
    p = p.assign(h=p["delivery_utc"].dt.hour)
    gates = prices.groupby("delivery_day")["gate_utc"].first()
    F = {}
    for day, gate in gates.items():
        k = p[p["end_utc"] <= gate]
        if k.empty:
            continue
        L24 = float(k["spread"].tail(24).mean())
        tail = k.tail(24 * 30)
        by_h = {h: g["spread"].to_numpy() for h, g in tail.groupby("h")}
        for h in range(24):
            v = by_h.get(h, np.array([]))
            F[(day, h)] = (L24, {N: float(v[-N:].mean()) if len(v) >= min(N, 3) else np.nan for N in (7, 14, 28)})
    return {t: F.get((t.strftime("%Y-%m-%d"), t.hour), (np.nan, {7: np.nan, 14: np.nan, 28: np.nan})) for t in times}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rec", default="runs/research/sizing/rec_*.parquet")
    ap.add_argument("--limits", nargs="+", type=float, default=[60.0, 180.0])
    ap.add_argument("--variants", nargs="+", default=["base", "lvl0.25", "lvl0.5", "hd14_0.25", "hd14_0.5", "hd28_0.5",
                                                       "hbs5", "hbs10", "agst0.5", "agst0"])
    ap.add_argument("--kreal", type=float, default=0.0195)
    ap.add_argument("--procs", type=int, default=6)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob(a.rec))], ignore_index=True)
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    prices = bk.load_prices(archive)
    curves = load_curves(archive)
    curves = {t: curves[t] for t in rec["delivery_utc"] if t in curves}
    feats = features(prices, rec["delivery_utc"])
    px = prices.set_index("delivery_utc")
    a.out.mkdir(parents=True, exist_ok=True)
    jobs = [(v, L, 10) for L in a.limits for v in a.variants]
    t0 = time.time()
    with Pool(a.procs, initializer=_init, initargs=(rec, px, curves, feats, a.kreal)) as pool:
        for name, L, d in pool.imap_unordered(settle, jobs):
            d.to_csv(a.out / f"{name}_{L:g}.csv", index=False)
            s = {"variant": name, "limit": L, "days": len(d), "all": round(d.pnl.sum()), "secs": round(time.time() - t0)}
            print(json.dumps(s), flush=True)


if __name__ == "__main__":
    main()
