"""180 MW multi-agent sim with an HOURLY-structured crowd and a gate-legal "don't hurt yourself" cut (history 550 d).

Same engine as research/crowd_sim/sim.py (imported read-only): every hour our v2rs book, the Mixstars proxy and the
crowd go into the zero-team DA curves together (clear_book); realised moves by −k·(net of all); PnL = net·(realised − DA).

Crowd (each member L = 180 MW market orders, all 24 h):
  lag   members: side = sign(ΣD−1 0–11 UTC + c_i), c_i evenly in [0, −400]   (= crowd_sim)
  hb    members: side_h = sign(mean spread of hour h over the last 60 days ≤ D−2)  (the naive hourly bias seen live)
Worlds: (n_lag, n_hb) ∈ {(0,0), (5,0), (0,5), (5,3), (10,5)} + "vanish" = (5,3) present before 2024-04-01, absent after.

Our F̂_h (gate-legal, what flow.py measures on live curves): EWMA (hl 7 d) over days ≤ D−2 of the OTHERS' net flow
(crowd + Mixstars) in hour h. W_hat = max(0, side·F̂_h) = predicted same-side flow. Never flips the side.
  base     v2rs (agg20_0.5, 10 orders) = crowd_sim base
  cutda    q' = max(0, q − KDA/(2·K0)·W_hat)    (optimum if the crowd only moves DA)
  cuthalf  q' = max(0, q − 0.5·W_hat)           (optimum if it moves the spread at our own K0 per MW)

  nice -n 19 uv run python -I research/crowd_hours/sim_hours.py --procs 6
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

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (ROOT, ROOT / "research/sizing", ROOT / "research/crowd180", ROOT / "research/crowd_sim"):
    sys.path.insert(0, str(p))

from bt import KDA, v2rs  # noqa: E402
from evaluate import K0  # noqa: E402
from sim import FLOOR, CAP, L, NORD, day_features, rival_orders  # noqa: E402

OUT = HERE / "out/sim"
WORLDS = {"none": (0, 0), "lag5": (5, 0), "hb5": (0, 5), "lag5hb3": (5, 3), "lag10hb5": (10, 5), "vanish": (5, 3)}
VANISH = "2024-04-01"
OURS = ("base", "cutda", "cuthalf")
BETA = {"base": 0.0, "cutda": KDA / (2 * K0), "cuthalf": 0.5}
HL = 7.0


def our_book(name: str, s: float, d: float, what: float) -> list:
    if name == "base" or what <= 0:
        return v2rs(s, d, L, NORD, FLOOR, CAP)
    q = min(L, abs(s) / (2 * K0)) if np.isfinite(s) else 0.0
    q2 = max(0.0, q - BETA[name] * what)
    return v2rs(s, d, q2, NORD, FLOOR, CAP) if q2 > 1e-6 else []


def hb_sides(prices: pd.DataFrame) -> dict:
    """day -> array(24) of sign(mean spread of hour h over the 60 days ≤ D−2)."""
    p = prices[prices["spread"].notna()].copy()
    p["h"] = p.delivery_utc.dt.hour
    M = p.pivot_table(index="delivery_day", columns="h", values="spread")
    M.index = pd.Index([str(x) for x in M.index])
    R = M.rolling(60, min_periods=20).mean().shift(2)
    return {d: np.sign(R.loc[d].values) for d in R.index if R.loc[d].notna().all()}


_G: dict = {}


def _init(*a):
    _G.update(zip(("rec", "px", "curves", "feat", "hb"), a))


def run(job):
    ours, world, k = job
    rec, px, curves, feat, hb = (_G[x] for x in ("rec", "px", "curves", "feat", "hb"))
    nlag, nhb = WORLDS[world]
    cs = np.linspace(0, -400, nlag) if nlag > 1 else np.array([-200.0] * nlag)
    ew = np.zeros(24)
    have = 0
    hist: list[np.ndarray] = []  # observed others' net by hour, per day (for the lag-2 EWMA)
    a_ = 1 - 0.5 ** (1 / HL)
    out = []
    for day, g in rec.groupby("day", sort=True):
        if len(hist) >= 2:  # update with day D−2
            x = hist[-2]
            ew = x if have == 0 else (1 - a_) * ew + a_ * x
            have += 1
        f = feat.loc[day]
        present = not (world == "vanish" and day >= VANISH)
        kmix = f["km"] + f["kd2"] - 400.0
        smix = float(np.sign(kmix)) if np.isfinite(kmix) else 0.0
        hbs = hb.get(day)
        obs = np.zeros(24)
        a = dict(us=0.0, mix=0.0, us_mwh=0.0, cut_mwh=0.0, same_h=0, hours=0)
        for r in g.itertuples(index=False):
            t = r.delivery_utc
            cv = curves.get(t)
            if cv is None or t not in px.index:
                continue
            pr = px.loc[t]
            if not np.isfinite(pr["realised"]):
                continue
            h = t.hour
            side = np.sign(r.s_hat) if np.isfinite(r.s_hat) else 0.0
            what = max(0.0, side * ew[h]) if have >= 3 else 0.0
            ob = our_book(ours, r.s_hat, r.d_hat + r.shift, what)
            q0 = min(L, abs(r.s_hat) / (2 * K0)) if np.isfinite(r.s_hat) else 0.0
            pm = float(np.clip(smix + side, -1, 1))
            mo = rival_orders(kmix, "full", pm, np.nan)
            co = []
            if present:
                for i in range(nlag):
                    Ki = f["km"] + cs[i]
                    co += rival_orders(Ki, "full", float(np.sign(Ki)), np.nan)
                if nhb and hbs is not None and hbs[h] != 0:
                    co += [("buy" if hbs[h] > 0 else "sell", CAP if hbs[h] > 0 else FLOOR, nhb * L)]
            orders = ob + mo + co
            if not orders:
                continue
            from bot._v2_backtest import clear_book
            base, p, fills = clear_book(*cv, orders)
            sg = np.array([1.0 if s_ == "buy" else -1.0 for s_, _, _ in orders]) * fills
            nu, nm, nc = sg[:len(ob)].sum(), sg[len(ob):len(ob) + len(mo)].sum(), sg[len(ob) + len(mo):].sum()
            obs[h] = nm + nc
            da = pr["da"] + (p - base)
            sp = pr["realised"] - k * (nu + nm + nc) - da
            a["us"] += nu * sp
            a["mix"] += nm * sp
            a["us_mwh"] += abs(nu)
            a["cut_mwh"] += q0 - sum(v for _, _, v in ob)
            a["same_h"] += int(side != 0 and np.sign(nm + nc) == side)
            a["hours"] += 1
        hist.append(obs)
        out.append({"day": day, **a})
    return job, pd.DataFrame(out)


def main() -> None:
    from bot import backtest as bk
    from bot._v1_backtest import load_curves
    ap = argparse.ArgumentParser()
    ap.add_argument("--rec", default="runs/research/sizing/rec_*.parquet")
    ap.add_argument("--k", nargs="+", type=float, default=[0.0, 0.0075, 0.015])
    ap.add_argument("--worlds", nargs="+", default=list(WORLDS))
    ap.add_argument("--ours", nargs="+", default=list(OURS))
    ap.add_argument("--procs", type=int, default=6)
    ap.add_argument("--days", type=int, default=0, help="first N days only (smoke test)")
    a = ap.parse_args()
    rec = pd.concat([pd.read_parquet(f) for f in sorted(ROOT.glob(a.rec))], ignore_index=True)
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    rec["day"] = rec["day"].astype(str)
    if a.days:
        rec = rec[rec.day.isin(sorted(rec.day.unique())[: a.days])]
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    prices = bk.load_prices(archive)
    curves = load_curves(archive)
    curves = {t: curves[t] for t in rec["delivery_utc"] if t in curves}
    feat = day_features(prices)
    px = prices.set_index("delivery_utc")
    hb = hb_sides(prices)
    out = OUT if not a.days else OUT / "smoke"
    out.mkdir(parents=True, exist_ok=True)
    jobs = [(o, w, k) for w, k, o in itertools.product(a.worlds, a.k, a.ours)
            if not (out / f"{o}_{w}_k{k:g}.csv").exists()]
    print(f"{len(jobs)} jobs", flush=True)
    t0 = time.time()
    with Pool(a.procs, initializer=_init, initargs=(rec, px, curves, feat, hb)) as pool:
        for (o, w, k), d in pool.imap_unordered(run, jobs):
            d.to_csv(out / f"{o}_{w}_k{k:g}.csv", index=False)
            s = dict(ours=o, world=w, k=k, us=round(d.us.sum()), mix=round(d.mix.sum()), cut_mwh=round(d.cut_mwh.sum()),
                     same=round(d.same_h.sum() / max(1, d.hours.sum()), 3), secs=round(time.time() - t0))
            print(json.dumps(s), flush=True)


if __name__ == "__main__":
    main()
