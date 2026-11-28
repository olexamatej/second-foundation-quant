"""Settle sizing variants of the recorded v2rd signal (research/sizing/record.py) on the gate engine.

Same settlement as bot/_v2_backtest.run: all orders of a product go into that hour's zero-team DA curves, re-clear
(clear_book), realised moves by −REALISED_K_IMBALANCE·net. Only the book changes between variants; side = sign(Ŝ).

Variants (name -> tranches(s, d, cap, n, lo, hi)):
  base            v2.ladder (= live v2rd: K 0.0195 for size and prices)
  k<K>            q = min(cap, |Ŝ|/2K), prices with K           (candidate b)
  s0_<S>          q = cap·min(1, |Ŝ|/S), prices as base        (b, written as the |Ŝ| where the cap binds)
  thr<T>_<f>      |Ŝ| < T: q = f·(base q), else base             (candidate c)
  w<W>            base q, tranche price spacing × W              (candidate d)
  top<p>          base q, but tranche prices offset ±p EUR (p>0 = more aggressive)  (d)

  nice -n 19 .venv/bin/python research/sizing/evaluate.py --limits 60 180 --variants base k0.028 s0_10 --out runs/research/sizing/ev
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

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot import backtest as bk  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402

K0 = v2.K_REAL
MIN_TR = v2.MIN_TRANCHE_MW


def tranches(s: float, d: float, q: float, n: int, lo: float, hi: float, k: float = K0, w: float = 1.0,
             off: float = 0.0) -> list[tuple[str, float, float]]:
    """v2.ladder with explicit total q, price slope k, spacing multiplier w and price offset (sgn·off)."""
    if not (np.isfinite(s) and np.isfinite(d) and np.isfinite(q)) or s == 0 or q <= 0:
        return []
    sgn = 1.0 if s > 0 else -1.0
    m = max(1, min(n, int(q // MIN_TR)))
    vol = np.floor(q / m * 1000) / 1000
    if vol <= 0:
        return []
    side = "buy" if sgn > 0 else "sell"
    mid = k * q  # base ladder mean offset from |Ŝ|: spacing scales around the middle tranche
    out = []
    for i in range(1, m + 1):
        x = 2 * k * (i - 0.5) * q / m
        x = mid + w * (x - mid)
        p = d + sgn * (abs(s) - x + off)
        out.append((side, round(float(min(hi, max(lo, p))), 2), float(vol)))
    return out


# Others' net MW per UTC hour at a 20 MW round (team_net − own_net, research/scripts/live_impact/cache/live_hours.csv,
# 43 live days; includes the estimated buys at the 1200 cap). Crowd at limit L: CROWD_SCALE · PROF20 · L/20.
PROF20 = np.array([-9.9, -5.5, -9.1, -0.9, -12.6, 25.5, 87.4, 108.0, 98.9, 72.6, 32.1, 33.0, 33.8, 31.4, 49.9, 74.9,
                   69.2, 53.6, 37.1, 13.0, -19.7, -29.7, -49.0, -50.9])


def sizer(name: str):
    if name.startswith("cradj"):  # Ŝ − kk·F̂ (crowd's expected DA + realised push), no trade if the side flips
        kk = float(name[5:])

        def fn(s, d, cap, n, lo, hi, F=0.0):
            s2 = s - kk * F
            return [] if np.sign(s2) != np.sign(s) else v2.ladder(s2, d, cap, n, lo, hi)
        return fn
    if name.startswith("crcut"):  # scale q by f when our side is the crowd's side
        f = float(name[5:])

        def fn(s, d, cap, n, lo, hi, F=0.0):
            q = min(cap, abs(s) / (2 * K0))
            return tranches(s, d, q * (f if np.sign(s) == np.sign(F) and F != 0 else 1.0), n, lo, hi)
        return fn
    base = _sizer(name)
    return lambda s, d, cap, n, lo, hi, F=0.0: base(s, d, cap, n, lo, hi)


def quantile_book(s, d, q, n, lo, hi, sigma, off):
    """m equal tranches of q; tranche i priced at the centre d + sgn·(|Ŝ| − K0·q + off) + sgn·σ·z_i, z_i = normal
    quantiles (most aggressive first), i.e. spread over the D̂-error distribution instead of the 2K·q impact band."""
    from statistics import NormalDist
    if not (np.isfinite(s) and np.isfinite(d)) or s == 0 or q <= 0:
        return []
    sgn = 1.0 if s > 0 else -1.0
    m = max(1, min(n, int(q // MIN_TR)))
    vol = np.floor(q / m * 1000) / 1000
    c = abs(s) - K0 * q + off
    side = "buy" if sgn > 0 else "sell"
    z = [NormalDist().inv_cdf(1 - (i - 0.5) / m) for i in range(1, m + 1)] if m > 1 else [0.0]
    return [(side, round(float(min(hi, max(lo, d + sgn * (c + sigma * zi)))), 2), float(vol)) for zi in z]


def _sizer(name: str):
    if name.startswith("q"):  # q<sigma>_<off>
        sig, off = (float(x) for x in name[1:].split("_"))
        return lambda s, d, cap, n, lo, hi: quantile_book(s, d, min(cap, abs(s) / (2 * K0)), n, lo, hi, sig, off)
    if name.startswith("agg"):  # agg<x>_<frac>: frac of q at |Ŝ|+x (≈ taker), rest the base ladder on (1−frac)·q
        x, fr = (float(v) for v in name[3:].split("_"))

        def fn(s, d, cap, n, lo, hi):
            q = min(cap, abs(s) / (2 * K0))
            if not (np.isfinite(s) and np.isfinite(d)) or s == 0 or q <= 0:
                return []
            sgn = 1.0 if s > 0 else -1.0
            side = "buy" if sgn > 0 else "sell"
            na = max(1, round(n * fr))
            a = tranches(s, d, q * fr, na, lo, hi, off=x)
            return a + (tranches(s, d, q * (1 - fr), n - na, lo, hi) if n - na > 0 and fr < 1 else [])
        return fn
    if name == "base":
        return lambda s, d, cap, n, lo, hi: v2.ladder(s, d, cap, n, lo, hi)
    if name.startswith("k"):
        k = float(name[1:])
        return lambda s, d, cap, n, lo, hi: tranches(s, d, min(cap, abs(s) / (2 * k)), n, lo, hi, k=k)
    if name.startswith("s0_"):
        S = float(name[3:])
        return lambda s, d, cap, n, lo, hi: tranches(s, d, cap * min(1.0, abs(s) / S), n, lo, hi)
    if name.startswith("thr"):
        T, f = (float(x) for x in name[3:].split("_"))

        def fn(s, d, cap, n, lo, hi):
            q = min(cap, abs(s) / (2 * K0))
            return tranches(s, d, q * (f if abs(s) < T else 1.0), n, lo, hi)
        return fn
    if name.startswith("w"):
        W = float(name[1:])
        return lambda s, d, cap, n, lo, hi: tranches(s, d, min(cap, abs(s) / (2 * K0)), n, lo, hi, w=W)
    if name.startswith("top"):
        P = float(name[3:])
        return lambda s, d, cap, n, lo, hi: tranches(s, d, min(cap, abs(s) / (2 * K0)), n, lo, hi, off=P)
    raise ValueError(name)


_G: dict = {}


def _init(rec, prices, curves, kreal, crowd):
    _G.update(rec=rec, px=prices.set_index("delivery_utc"), curves=curves, kreal=kreal, crowd=crowd)


def settle(job: tuple[str, float, int]) -> tuple[str, float, pd.DataFrame]:
    name, limit, n = job
    fn = sizer(name)
    rec, px, curves = _G["rec"], _G["px"], _G["curves"]
    out = []
    for day, g in rec.groupby("day", sort=True):
        pnl = hrs = mwh = 0.0
        for r in g.itertuples(index=False):
            t = r.delivery_utc
            F = _G["crowd"] * PROF20[t.hour] * limit / 20.0
            ob = fn(r.s_hat, r.d_hat + r.shift, limit, n, -500.0, 4000.0, F)
            cv = curves.get(t)
            if not ob or cv is None or t not in px.index:
                continue
            pr = px.loc[t]
            if not np.isfinite(pr["realised"]):
                continue
            crowd = [("buy", 4000.0, F)] if F > 0 else [("sell", -500.0, -F)] if F < 0 else []
            base, p, fills = clear_book(*cv, ob + crowd)  # crowd = price-taking others, cleared together with us
            net = sum(f if s == "buy" else -f for (s, _, _), f in zip(ob, fills[:len(ob)]))
            fc = sum(f if s == "buy" else -f for (s, _, _), f in zip(crowd, fills[len(ob):]))
            da = pr["da"] + (p - base)
            realised = pr["realised"] - _G["kreal"] * (net + fc)
            pnl += net * (realised - da)
            hrs += abs(net) > 1e-9
            mwh += abs(net)
        out.append({"day": day, "pnl": pnl, "traded_hours": hrs, "filled_mwh": mwh})
    return name, limit, pd.DataFrame(out)


def summary(d: pd.DataFrame) -> dict:
    pnl = d["pnl"]
    cum = pnl.cumsum()
    return {"days": len(d), "all": round(pnl.sum()), "90d": round(pnl.tail(90).sum()), "30d": round(pnl.tail(30).sum()),
            "sharpe": round(float(pnl.mean() / pnl.std() * np.sqrt(365)), 2), "worst_day": round(pnl.min()),
            "maxdd": round(float((cum - cum.cummax()).min())), "mwh": round(d["filled_mwh"].sum())}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rec", default="runs/research/sizing/rec_*.parquet")
    ap.add_argument("--limits", nargs="+", type=float, default=[60.0, 180.0])
    ap.add_argument("--max-orders", type=int, default=10)
    ap.add_argument("--variants", nargs="+", default=["base"])
    ap.add_argument("--days", default="")  # "first:last" day filter (parity checks)
    ap.add_argument("--kreal", type=float, default=REALISED_K_IMBALANCE)  # true realised impact used to settle
    ap.add_argument("--crowd", type=float, default=0.0)  # crowd scale: 1 = others scale fully with the limit
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--out", type=Path, default=Path("runs/research/sizing/ev"))
    a = ap.parse_args()
    rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob(a.rec))], ignore_index=True)
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    if a.days:
        lo, hi = a.days.split(":")
        rec = rec[(rec["day"] >= lo) & (rec["day"] <= hi)]
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    prices, curves = bk.load_prices(archive), load_curves(archive)
    curves = {t: curves[t] for t in rec["delivery_utc"] if t in curves}
    jobs = [(v, L, a.max_orders) for L in a.limits for v in a.variants]
    a.out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with Pool(min(a.procs, len(jobs)), initializer=_init, initargs=(rec, prices, curves, a.kreal, a.crowd)) as pool:
        for name, L, d in pool.imap_unordered(settle, jobs):
            d.to_csv(a.out / f"{name}_{L:g}_{a.max_orders}.csv", index=False)
            s = {"variant": name, "limit": L, "kreal": a.kreal, "crowd": a.crowd} | summary(d) | {"secs": round(time.time() - t0)}
            with open(a.out / "summary.jsonl", "a") as f:
                f.write(json.dumps(s) + "\n")
            print(json.dumps(s), flush=True)


if __name__ == "__main__":
    main()
