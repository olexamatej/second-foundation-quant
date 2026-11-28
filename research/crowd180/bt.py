"""Crowd-aware v2rs at 60/180 MW on the gate engine (research/sizing/evaluate.py settlement) with a simulated lag-1 crowd.

Crowd: N teams × cap MW, all 24 h on side sign(L), L = mean spread of the last 24 hours known at the gate
(D−2 12:00 .. D−1 12:00 UTC), i.e. gate-legal for us. The crowd follows the rule on a fraction `--agree` of days
(seeded), otherwise it is flat; our F̂ always assumes it follows. Crowd orders are price-takers cleared with ours;
realised moves by −kreal·(our net + crowd net) (kreal = 0 ⇒ the crowd only moves DA).

Variants (all on the v2rs book agg20_0.5 = bot/strategy_v2rs.ladder):
  base             v2rs, ignores the crowd
  adj<kk>          Ŝ' = Ŝ − kk·F̂, D̂' = D̂ + KDA·F̂; side may flip (contra); v2rs book on (Ŝ', D̂')
  adjnf<kk>        same, but no trade when Ŝ' flips the side (= sizing cradj)
  dhat             only D̂' = D̂ + KDA·F̂ (limit prices follow the expected DA move)
  cut<f>           v2rs book, q × f when our side = crowd side (f=0 skip, 0.5 halve)

  nice -n 19 .venv/bin/python research/crowd180/bt.py --limits 60 180 --n 10 --kreal 0.0195 --out research/crowd180/out/bt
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

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research/sizing"))

from bot import backtest as bk  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from evaluate import K0, tranches  # noqa: E402

KDA = 0.0075  # mechanical DA shift per MW of same-side flow (mech.py: hist 0.0083, live curves 0.0074)


def v2rs(s, d, cap, n, lo, hi, off=20.0, frac=0.5):
    q = min(cap, abs(s) / (2 * K0))
    if not (np.isfinite(s) and np.isfinite(d)) or s == 0 or q <= 0:
        return []
    na = max(1, round(n * frac))
    return tranches(s, d, q * frac, na, lo, hi, off=off) + tranches(s, d, q * (1 - frac), n - na, lo, hi)


def book(name, s, d, cap, n, F):
    lo, hi = -500.0, 4000.0
    if name == "base":
        return v2rs(s, d, cap, n, lo, hi)
    if name == "dhat":
        return v2rs(s, d + KDA * F, cap, n, lo, hi)
    if name.startswith("adjnf"):
        s2 = s - float(name[5:]) * F
        return [] if np.sign(s2) != np.sign(s) else v2rs(s2, d + KDA * F, cap, n, lo, hi)
    if name.startswith("adjs"):  # Ŝ shift only, D̂ unchanged (= bot/strategy_v2rs_crowd.py)
        return v2rs(s - float(name[4:]) * F, d, cap, n, lo, hi)
    if name.startswith("adj"):
        return v2rs(s - float(name[3:]) * F, d + KDA * F, cap, n, lo, hi)
    if name.startswith("cut"):
        f = float(name[3:])
        if F != 0 and np.sign(s) == np.sign(F):
            q = min(cap, abs(s) / (2 * K0)) * f
            if q <= 0:
                return []
            na = max(1, round(n * 0.5))
            return tranches(s, d, q * 0.5, na, lo, hi, off=20.0) + tranches(s, d, q * 0.5, n - na, lo, hi)
        return v2rs(s, d, cap, n, lo, hi)
    raise ValueError(name)


_G: dict = {}


def _init(rec, px, curves, lag, follow, kreal):
    _G.update(rec=rec, px=px, curves=curves, lag=lag, follow=follow, kreal=kreal)


def settle(job):
    name, limit, n, ncrowd = job
    rec, px, curves, lag, follow = _G["rec"], _G["px"], _G["curves"], _G["lag"], _G["follow"]
    out = []
    for day, g in rec.groupby("day", sort=True):
        sg = lag.get(day, 0.0)
        Fhat = ncrowd * limit * sg
        Fact = Fhat if follow.get(day, True) else 0.0
        pnl = mwh = 0.0
        for r in g.itertuples(index=False):
            t = r.delivery_utc
            cv = curves.get(t)
            if cv is None or t not in px.index:
                continue
            pr = px.loc[t]
            if not np.isfinite(pr["realised"]):
                continue
            ob = book(name, r.s_hat, r.d_hat + r.shift, limit, n, Fhat)
            crowd = [("buy", 4000.0, Fact)] if Fact > 0 else [("sell", -500.0, -Fact)] if Fact < 0 else []
            if not ob and not crowd:
                continue
            base, p, fills = clear_book(*cv, ob + crowd)
            net = sum(f if s == "buy" else -f for (s, _, _), f in zip(ob, fills[:len(ob)]))
            fc = sum(f if s == "buy" else -f for (s, _, _), f in zip(crowd, fills[len(ob):]))
            da = pr["da"] + (p - base)
            realised = pr["realised"] - _G["kreal"] * (net + fc)
            pnl += net * (realised - da)
            mwh += abs(net)
        out.append({"day": day, "pnl": pnl, "mwh": mwh, "lag_sign": sg, "crowd_on": bool(Fact != 0)})
    return name, limit, ncrowd, pd.DataFrame(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rec", default="runs/research/sizing/rec_*.parquet")
    ap.add_argument("--limits", nargs="+", type=float, default=[60.0, 180.0])
    ap.add_argument("--n", nargs="+", type=int, default=[10])
    ap.add_argument("--variants", nargs="+", default=["base", "dhat", "adj0.0075", "adj0.0175", "adj0.028",
                                                       "adjnf0.028", "cut0.5", "cut0"])
    ap.add_argument("--kreal", type=float, default=0.0195)
    ap.add_argument("--agree", type=float, default=1.0)
    ap.add_argument("--procs", type=int, default=2)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob(a.rec))], ignore_index=True)
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    prices = bk.load_prices(archive)
    curves = load_curves(archive)
    curves = {t: curves[t] for t in rec["delivery_utc"] if t in curves}
    lag = {}
    for day, g in prices.groupby("delivery_day"):
        gate = g["gate_utc"].iloc[0]
        k = prices[(prices["end_utc"] <= gate) & prices["spread"].notna()].tail(24)
        lag[day] = float(np.sign(k["spread"].mean())) if len(k) else 0.0
    rng = np.random.default_rng(7)
    follow = {d: bool(rng.random() < a.agree) for d in sorted(rec["day"].unique())}
    px = prices.set_index("delivery_utc")
    jobs = [(v, L, a.max_orders if hasattr(a, "max_orders") else 10, N) for N in a.n for L in a.limits for v in a.variants]
    a.out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with Pool(a.procs, initializer=_init, initargs=(rec, px, curves, lag, follow, a.kreal)) as pool:
        for name, L, N, d in pool.imap_unordered(settle, jobs):
            d.to_csv(a.out / f"{name}_{L:g}_N{N}.csv", index=False)
            s = {"variant": name, "limit": L, "N": N, "kreal": a.kreal, "agree": a.agree, "days": len(d),
                 "all": round(d.pnl.sum()), "per_day": round(d.pnl.mean()), "secs": round(time.time() - t0)}
            with open(a.out / "summary.jsonl", "a") as f:
                f.write(json.dumps(s) + "\n")
            print(json.dumps(s), flush=True)


if __name__ == "__main__":
    main()
