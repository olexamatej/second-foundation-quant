"""Multi-agent 180 MW market on history (2023-07..2024-12, 550 d): us + Mixstars proxy + N lag-1 rivals, one clearing.

Every hour, all orders go into that hour's zero-team DA curves together (bot/_v2_backtest.clear_book), so each agent
moves the DA price everyone gets. Realised moves by −k·(net of ALL agents). PnL_i = net_i·(realised − DA).

Agents (cap L = 180 MW each):
  us        v2rs book (research/crowd180/bt.py book(): base, adj<kk>) on the recorded v2rd Ŝ/D̂ (+shift).
            Our crowd variant assumes F̂ = Nhat·L·sign(mean last 24 known spreads) (= bot/strategy_v2rs_crowd.py).
  Mixstars  rival_proxy fit d: side = sign(ΣD−1 0–11 UTC + ΣD−2 − 400), pos_h = clip(side + sign(Ŝ_h), −1, 1).
  crowd i   lag-1 full day: side_i = sign(ΣD−1 0–11 UTC + c_i), c_i evenly in [0, −400] (sell threshold), all 24 h.

Rival behaviour modes (Mixstars and crowd alike):
  full    market orders, |pos|·L
  half    market orders, |pos|·L/2
  adapt   size by conviction: L·min(1, |K|/240) (|mean morning spread| ≥ 20 EUR/MWh ⇒ full)
  limit   full size, limit = DA of the same hour D−1 (sell only if DA ≥ yesterday's, buy only if ≤)
  drop    every other crowd member is absent (Mixstars stays full)

  nice -n 19 uv run python -I research/crowd_sim/sim.py --out research/crowd_sim/out/runs
"""
from __future__ import annotations

import argparse
import itertools
import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research/sizing"))
sys.path.insert(0, str(ROOT / "research/crowd180"))

from bot import backtest as bk  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bt import book  # noqa: E402  (crowd180 v2rs / adj books; read-only reuse)

L = 180.0
NORD = 10
FLOOR, CAP = -500.0, 4000.0
OURS = ["base"] + [f"adj{kk}@{n}" for kk in (0.0075, 0.0175) for n in (3, 5, 10)]


def day_features(prices: pd.DataFrame) -> pd.DataFrame:
    """Per delivery day: lag24 sign (our F̂), Kmorning = ΣD−1 0–11 UTC, KD2 = ΣD−2 (24 h)."""
    p = prices[prices["spread"].notna()].copy()
    p["h"] = p.delivery_utc.dt.hour
    M = p.pivot(index="delivery_day", columns="h", values="spread")
    M = M[M.notna().sum(axis=1) == 24]
    M.index = pd.Index([str(d) for d in M.index])
    am = M.loc[:, :11].sum(axis=1)
    full = M.sum(axis=1)
    days = sorted({str(d) for d in prices.delivery_day})
    idx = pd.Index(days)
    am, full = am.reindex(idx), full.reindex(idx)
    f = pd.DataFrame({"km": am.shift(1), "kd2": full.shift(2)}, index=idx)
    lag = {}
    for day, g in prices.groupby("delivery_day"):
        gate = g["gate_utc"].iloc[0]
        k = prices[(prices["end_utc"] <= gate) & prices["spread"].notna()].tail(24)
        lag[str(day)] = float(np.sign(k["spread"].mean())) if len(k) else 0.0
    f["lag"] = pd.Series(lag)
    return f


def rival_orders(K: float, mode: str, pos: float, lim_px: float) -> list[tuple[str, float, float]]:
    if not np.isfinite(K) or pos == 0 or not np.isfinite(pos):
        return []
    side = "buy" if pos > 0 else "sell"
    v = abs(pos) * L
    px = CAP if side == "buy" else FLOOR
    if mode == "half":
        v *= 0.5
    elif mode == "adapt":
        v *= min(1.0, abs(K) / 240.0)
    elif mode == "limit" and np.isfinite(lim_px):
        px = lim_px
    return [(side, px, v)] if v > 1e-6 else []


_G: dict = {}


def _init(rec, px, curves, feat, da_prev):
    _G.update(rec=rec, px=px, curves=curves, feat=feat, da_prev=da_prev)


def run(job):
    ours, N, mode, k = job
    rec, px, curves, feat, da_prev = _G["rec"], _G["px"], _G["curves"], _G["feat"], _G["da_prev"]
    if ours == "base":
        bname, nhat = "base", 0
    else:
        bname, nhat = ours.split("@")
        nhat = int(nhat)
    cs = np.linspace(0, -400, N) if N > 1 else np.array([-200.0] * N)
    active = [i for i in range(N) if not (mode == "drop" and i % 2 == 1)]
    out = []
    for day, g in rec.groupby("day", sort=True):
        f = feat.loc[day]
        Fhat = nhat * L * f["lag"]
        kmix = f["km"] + f["kd2"] - 400.0
        smix = float(np.sign(kmix)) if np.isfinite(kmix) else 0.0
        a = dict(us=0.0, mix=0.0, crowd=0.0, us_mwh=0.0, crowd_net=0.0)
        for r in g.itertuples(index=False):
            t = r.delivery_utc
            cv = curves.get(t)
            if cv is None or t not in px.index:
                continue
            pr = px.loc[t]
            if not np.isfinite(pr["realised"]):
                continue
            lp = da_prev.get(t, np.nan)
            ob = book(bname, r.s_hat, r.d_hat + r.shift, L, NORD, Fhat) if (bname == "base" or Fhat != 0) \
                else book("base", r.s_hat, r.d_hat + r.shift, L, NORD, 0.0)
            pm = float(np.clip(smix + np.sign(r.s_hat), -1, 1)) if np.isfinite(r.s_hat) else smix
            mo = [] if mode == "none" else rival_orders(kmix, "full" if mode == "drop" else mode, pm, lp)
            co = []
            for i in active:
                Ki = f["km"] + cs[i]
                co += rival_orders(Ki, "full" if mode == "drop" else mode, float(np.sign(Ki)), lp)
            orders = ob + mo + co
            if not orders:
                continue
            base, p, fills = clear_book(*cv, orders)
            sg = np.array([1.0 if s == "buy" else -1.0 for s, _, _ in orders]) * fills
            nu, nm, nc = sg[:len(ob)].sum(), sg[len(ob):len(ob) + len(mo)].sum(), sg[len(ob) + len(mo):].sum()
            da = pr["da"] + (p - base)
            realised = pr["realised"] - k * (nu + nm + nc)
            sp = realised - da
            a["us"] += nu * sp
            a["mix"] += nm * sp
            a["crowd"] += nc * sp / max(1, len(active))
            a["us_mwh"] += abs(nu)
            a["crowd_net"] += nc
        out.append({"day": day, **a})
    return job, pd.DataFrame(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rec", default="runs/research/sizing/rec_*.parquet")
    ap.add_argument("--N", nargs="+", type=int, default=[0, 3, 5, 10])
    ap.add_argument("--modes", nargs="+", default=["full", "half", "adapt", "limit", "drop"])
    ap.add_argument("--k", nargs="+", type=float, default=[0.0, 0.0075, 0.015])
    ap.add_argument("--ours", nargs="+", default=OURS)
    ap.add_argument("--procs", type=int, default=10)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob(a.rec))], ignore_index=True)
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    rec["day"] = rec["day"].astype(str)
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    prices = bk.load_prices(archive)
    curves = load_curves(archive)
    curves = {t: curves[t] for t in rec["delivery_utc"] if t in curves}
    feat = day_features(prices)
    px = prices.set_index("delivery_utc")
    da_prev = {t + pd.Timedelta(days=1): v for t, v in px["da"].items()}
    a.out.mkdir(parents=True, exist_ok=True)
    done = {p.stem for p in a.out.glob("*.csv")}
    jobs = []
    for N, mode, k, o in itertools.product(a.N, a.modes, a.k, a.ours):
        if N == 0 and mode == "drop":
            continue
        key = f"{o}_N{N}_{mode}_k{k:g}"
        if key not in done:
            jobs.append((o, N, mode, k))
    print(f"{len(jobs)} jobs", flush=True)
    t0 = time.time()
    with Pool(a.procs, initializer=_init, initargs=(rec, px, curves, feat, da_prev)) as pool:
        for (o, N, mode, k), d in pool.imap_unordered(run, jobs):
            key = f"{o}_N{N}_{mode}_k{k:g}"
            d.to_csv(a.out / f"{key}.csv", index=False)
            s = dict(ours=o, N=N, mode=mode, k=k, us=round(d.us.sum()), mix=round(d.mix.sum()),
                     crowd=round(d.crowd.sum()), secs=round(time.time() - t0))
            with open(a.out / "summary.jsonl", "a") as f:
                f.write(json.dumps(s) + "\n")
            print(json.dumps(s), flush=True)


if __name__ == "__main__":
    main()
