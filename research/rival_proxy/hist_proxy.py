"""Run fitted rival proxies (out/fit_live.json) on history 2023-07-01..2024-12-31 with the DA-curve engine
(same settlement as research/solar180/hist.py: re-clear the DA curve with the order, realised -= 0.0195*net).

Proxy order per hour: one market order (sell at floor -500 / buy at cap 4000), volume |pos|*L.
Family d uses sign(our v2rs Ŝ) = recorded v2rb s_hat + solar adj (what our live bot uses), so it is gate-legal.
Writes out/hist_<team>_<fam>_<L>.parquet (day, hour, pnl, net).

  nice -n 19 .venv/bin/python research/rival_proxy/hist_proxy.py
"""
from __future__ import annotations

import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(Path(__file__).resolve().parent))
from bot import backtest as bk  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE  # noqa: E402
from fit_live import pos_matrix, hour_bias  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
SOL = ROOT / "research" / "solar180" / "out"
_G: dict = {}


def _init(pos, px, curves):
    _G.update(pos=pos, px=px, curves=curves)


def settle(job):
    key, L = job
    P, px, curves = _G["pos"][key], _G["px"], _G["curves"]
    rows = []
    for day, r in P.iterrows():
        for h, v in r.items():
            t = pd.Timestamp(f"{day} {h:02d}:00", tz="UTC")
            if t not in px.index or not np.isfinite(px.at[t, "realised"]):
                continue
            if v == 0 or not np.isfinite(v) or t not in curves:
                rows.append((day, h, 0.0, 0.0)); continue
            side = "buy" if v > 0 else "sell"
            ob = [(side, 4000.0 if side == "buy" else -500.0, abs(v) * L)]
            b0, p, fills = clear_book(*curves[t], ob)
            net = fills[0] * (1 if side == "buy" else -1)
            da = px.at[t, "da"] + (p - b0)
            realised = px.at[t, "realised"] - REALISED_K_IMBALANCE * net
            rows.append((day, h, net * (realised - da), net))
    return key, L, pd.DataFrame(rows, columns=["day", "hour", "pnl", "net"])


def main():
    fit = json.loads((OUT / "fit_live.json").read_text())
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    prices, curves = bk.load_prices(archive), load_curves(archive)
    prices = prices[prices["spread"].notna()]
    M = prices.assign(h=prices.delivery_utc.dt.hour).pivot(index="delivery_day", columns="h", values="spread")
    M = M[M.notna().sum(axis=1) == 24]
    hb = hour_bias(M)
    rec = pd.concat([pd.read_parquet(f) for f in sorted((ROOT / "runs/research/sizing/v2rb").glob("rec_*.parquet"))])
    rec = rec.drop_duplicates("delivery_utc")
    adj = pd.concat([pd.read_csv(f) for f in SOL.glob("adj_*.csv")]).drop_duplicates("delivery_utc")
    adj["delivery_utc"] = pd.to_datetime(adj["delivery_utc"], utc=True)
    rec = rec.merge(adj[["delivery_utc", "adj"]], on="delivery_utc", how="left").fillna({"adj": 0.0})
    rec["s"] = rec["s_hat"] + rec["adj"]
    us = rec.assign(h=rec.delivery_utc.dt.hour).pivot(index="day", columns="h", values="s")
    days = [d for d in M.index if d in us.index]  # 2023-07-01..2024-12-31
    pos = {}
    for team, f in fit.items():
        for fam in ("a", "c", "d"):
            p = f[fam]["params"]
            X = pos_matrix(M, p["nd"], p["w1"], p["c"], p["beta"], hb, p["gamma"], us)
            pos[f"{team}_{fam}"] = X.loc[days]
    px = prices.set_index("delivery_utc")
    need = {pd.Timestamp(f"{d} {h:02d}:00", tz="UTC") for d in days for h in range(24)}
    curves = {t: c for t, c in curves.items() if t in need}
    jobs = [(k, L) for L in (20.0, 60.0, 180.0) for k in pos]
    t0 = time.time()
    with Pool(2, initializer=_init, initargs=(pos, px, curves)) as pool:
        for k, L, d in pool.imap_unordered(settle, jobs):
            d.to_parquet(OUT / f"hist_{k}_{L:g}.parquet")
            print(k, L, round(d["pnl"].sum()), f"{time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
