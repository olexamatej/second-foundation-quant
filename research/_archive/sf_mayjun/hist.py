"""History check (2023-07..2024-12, 550 d) of the sf_mayjun variants, with the research/leaders60/bt.py gate engine:
DA-curve re-clear, realised − K·net, 60 MW, 10 orders/side, K 0.0195. Ŝ = recorded v2rb Ŝ (runs/research/sizing/v2rb,
drift K 0.5 cap 15 included; history has no thermal feed). Books use the bot's own bot/strategy_v2rs.ladder.

  live    00–05 dropped, H13 on (the live config)
  solar   Ŝ + walk-forward solar_geometry adj (research/solar180/out/adj_0of1.csv, = v2r.predict(physical_solar=True))
  night   00–05 traded
  h13off  WEAK_S = 0
  k1c30   drift K 1.0 cap 30: Ŝ − d + clip(2d, ±30)  (exact: clip(2·clip(r/2, ±15), ±30) = clip(r, ±30))
  s25cfg  solar + night
  f20     full book at +20 when |Ŝ| ≥ 20
  (wind: no archive replay here; research/sf60_diag measured the archive at −261 €/day)

  nice -n 19 .venv/bin/python -I research/sf_mayjun/hist.py   # -> data/sf_mayjun/hist.parquet (day × variant)
"""
from __future__ import annotations

import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot import backtest as bk, strategy_v2 as v2, strategy_v2rs as rs  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402

V = ("live", "solar", "night", "h13off", "k1c30", "s25cfg", "f20")
KR, CAP, N, LO, HI = 0.0195, 60.0, 10, -500.0, 4000.0
_G: dict = {}


def _init(rec, px, curves):
    _G.update(rec=rec, px=px, curves=curves)


def book(v, s, d, h):
    if h < 6 and v not in ("night", "s25cfg"):
        return []
    if not np.isfinite(s) or s == 0:
        return []
    if v == "h13off":
        ws = rs.WEAK_S; rs.WEAK_S = 0.0
        try:
            return rs.ladder(s, d, CAP, N, LO, HI)
        finally:
            rs.WEAK_S = ws
    if v == "f20" and abs(s) >= 20.0:
        return rs._tranches(s, d, min(CAP, abs(s) / (2 * v2.K_REAL)), N, LO, HI, rs.OFF)
    return rs.ladder(s, d, CAP, N, LO, HI)


def run(day_rows):
    day, g = day_rows
    px, curves = _G["px"], _G["curves"]
    out = {"day": day}
    for v in V:
        out[v] = 0.0
        out[v + "_h"] = np.zeros(24)
    for r in g.itertuples(index=False):
        t = r.delivery_utc
        cv = curves.get(t)
        if cv is None or t not in px.index or not np.isfinite(px.at[t, "realised"]):
            continue
        sv = {"live": r.s_hat, "solar": r.s_hat + r.adj, "night": r.s_hat, "h13off": r.s_hat,
              "k1c30": r.s_hat - r.drift + float(np.clip(2 * r.drift, -30, 30)), "s25cfg": r.s_hat + r.adj, "f20": r.s_hat}
        for v, s in sv.items():
            ob = book(v, s, r.d_hat + r.shift, t.hour)
            if not ob:
                continue
            base, p, fills = clear_book(*cv, ob)
            net = sum(f if sd == "buy" else -f for (sd, _, _), f in zip(ob, fills))
            pnl = net * (px.at[t, "realised"] - KR * net - (px.at[t, "da"] + (p - base)))
            out[v] += pnl
            out[v + "_h"][t.hour] += pnl
    return out


def main():
    rec = pd.concat([pd.read_parquet(f) for f in sorted((ROOT / "runs/research/sizing/v2rb").glob("rec_*.parquet"))], ignore_index=True)
    rec = rec.drop_duplicates("delivery_utc").sort_values("delivery_utc", ignore_index=True)
    adj = pd.read_csv(ROOT / "research/solar180/out/adj_0of1.csv", parse_dates=["delivery_utc"])
    rec = rec.merge(adj[["delivery_utc", "adj"]], on="delivery_utc", how="left")
    rec["adj"] = rec.adj.fillna(0.0)
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    prices = bk.load_prices(archive)
    curves = load_curves(archive)
    curves = {t: curves[t] for t in rec.delivery_utc if t in curves}
    px = prices.set_index("delivery_utc")[["realised", "da"]]
    with Pool(6, initializer=_init, initargs=(rec, px, curves)) as pool:
        res = pool.map(run, list(rec.groupby("day", sort=True)), chunksize=10)
    D = pd.DataFrame(res)
    for v in V:
        D[v + "_h"] = D[v + "_h"].map(list)
    (ROOT / "data/sf_mayjun").mkdir(parents=True, exist_ok=True)
    D.to_parquet(ROOT / "data/sf_mayjun/hist.parquet")
    print(len(D), "days", {v: round(D[v].mean()) for v in V})


if __name__ == "__main__":
    main()
