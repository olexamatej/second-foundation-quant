"""size_k: rebuild the v2rs book at sizing K' and re-clear it on DA curves (protocol: research/size_k/README.md).

Inputs: out/dump_*.txt (`SIZEK|day|s,d;...` lines from the MetaCentrum `size_k` dump runs, one (Ŝ, D̂) per product),
live curves data/orders_decode/curves/ + live index own_results/realised, archive curves and prices.
Output: out/live_hourly.parquet, out/hist_hourly.parquet (one row per hour, pnl per cap|K|kr).
Run: .venv/bin/python -I research/size_k/reclear.py
"""
from __future__ import annotations

import glob
import json
import sqlite3
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research/sf_re_re6"))
from bot import backtest as bk  # noqa: E402
from bot import strategy_v2rs as rs  # noqa: E402
from bot import strategy_v2rs_size as sized  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from reclear import strip  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
LO, HI, N = -500.0, 4000.0, 10
KS = (0.0195, 0.035, 0.05, 0.1)
CAPS = (60.0, 180.0)
KRS = (0.0087, 0.02, 0.028)


def book(s: float, d: float, cap: float, k: float):
    sized.SIZE_K = k
    return sized.ladder(s, d, cap, N, LO, HI)


def net_of(orders, fills) -> float:
    return float(sum(f if o[0] == "buy" else -f for o, f in zip(orders, fills)))


def at_da(orders, da: float) -> float:
    """Net MW of a book filled at a fixed DA price (the harness fill rule)."""
    return float(sum((v if lim >= da else 0.0) if sd == "buy" else -(v if lim <= da else 0.0) for sd, lim, v in orders))


def dumps(pattern: str) -> dict[str, list[tuple[float, float]]]:
    by: dict[str, list[tuple[float, float]]] = {}
    for f in sorted(glob.glob(str(OUT / pattern))):
        for line in open(f):
            if not line.startswith("SIZEK|"):
                continue
            _, day, body = line.strip().split("|", 2)
            by[day] = [tuple(float(x) for x in pair.split(",")) for pair in body.split(";")]  # last one wins (test day)
    return by


def books_row(p, Sb, Db, s, d, rec, net_ref, real, da_ref, hist: bool):
    """Re-clear every (cap, K) book on the base curve; pnl for each kr."""
    for cap in CAPS:
        for k in KS:
            ob = book(s, d, cap, k)
            if ob:
                base, pk, fk = clear_book(p, Sb, Db, ob)
                net = net_of(ob, fk)
            else:
                base = pk = clear_book(p, Sb, Db, [])[0]
                net = 0.0
            key = f"{cap:g}|{k:g}"
            rec[key + "|net"] = net
            for kr in KRS:
                if hist:  # archive: realised has no position of ours; DA moves by our curve impact
                    rec[f"{key}|{kr:g}"] = net * ((real - kr * net) - (da_ref + (pk - base)))
                else:  # live: realised already holds our actual net
                    rec[f"{key}|{kr:g}"] = net * ((real - kr * (net - net_ref)) - pk)


def live() -> pd.DataFrame:
    dm = dumps("dump_live*.txt")
    db = sqlite3.connect(f"file:{ROOT}/data/market_index/live.sqlite3?mode=ro", uri=True)
    rel = {}
    for rid, day, src, payload in db.execute(
        "select id, delivery_day, source_round_id, payload_json from releases where complete=1 and voided_by is null order by id"
    ):
        rel[src] = json.loads(payload)
    rows = []
    for f in sorted(glob.glob(str(ROOT / "data/orders_decode/curves/curves_*.json"))):
        c = json.load(open(f))
        info = c["days"][0]
        day = info["delivery_day"]
        r = rel.get(info["source_round_id"])
        sd = dm.get(day)
        if r is None or sd is None or day < "2025-07-31":
            continue
        own = {pd.Timestamp(h["delivery_start"]): h for h in r["own_results"]}
        mk = {pd.Timestamp(h["delivery_start"]): h for h in r["market"]}
        prods = sorted(c["products"], key=lambda x: x["delivery_start"])
        if len(prods) != len(sd):
            continue
        for pr, (s, d) in zip(prods, sd):
            t = pd.Timestamp(pr["delivery_start"])
            o, m = own.get(t), mk.get(t)
            if o is None or m is None or not np.isfinite(s) or m.get("settlement_price_eur_mwh") is None:
                continue
            da, real, net_own = float(m["day_ahead_price_eur_mwh"]), float(m["settlement_price_eur_mwh"]), float(o["net_energy_mwh"])
            ob0 = book(s, d, 60.0, 0.0195)  # the traded base book (cap 60)
            net_rep = at_da(ob0, da)
            rec = dict(day=day, t=t, s=s, d=d, da=da, real=real, net_own=net_own, net_rep=net_rep,
                       match=abs(net_rep - net_own) <= 0.5)
            p = np.asarray(pr["price_eur_mwh"], float)
            S = np.asarray(pr["cumulative_supply_mw"], float)
            D = np.asarray(pr["cumulative_demand_mw"], float)
            # matched: strip the replayed book (= the traded one). Unmatched (sensitivity only): strip our actual
            # net as one market order; our unfilled tranches stay in the curve.
            block = [("buy" if net_own > 0 else "sell", HI if net_own > 0 else LO, abs(net_own))] if net_own else []
            Sb, Db = strip(p, S, D, ob0 if rec["match"] else block)
            rec["da_full"] = clear_book(p, S, D, [])[0]
            books_row(p, Sb, Db, s, d, rec, net_own, real, da, hist=False)
            rows.append(rec)
    return pd.DataFrame(rows)


G: dict = {}


def _init(px, curves):
    G.update(px=px, curves=curves)


def _hist_day(item):
    day, sd = item
    px, curves = G["px"], G["curves"]
    out = []
    ts = pd.date_range(pd.Timestamp(day, tz="UTC"), periods=len(sd), freq="h")
    for t, (s, d) in zip(ts, sd):
        cv = curves.get(t)
        if cv is None or t not in px.index or not np.isfinite(s):
            continue
        pr = px.loc[t]
        if not (np.isfinite(pr["realised"]) and np.isfinite(pr["da"])):
            continue
        rec = dict(day=day, t=t, s=s, d=d, da=float(pr["da"]), real=float(pr["realised"]))
        p, S, D = (np.asarray(a, float) for a in cv)
        books_row(p, S, D, s, d, rec, 0.0, float(pr["realised"]), float(pr["da"]), hist=True)
        out.append(rec)
    return out


def hist() -> pd.DataFrame:
    dm = dumps("dump_hist*.txt")
    dm = {k: v for k, v in dm.items() if "2023-07-01" <= k <= "2024-12-31"}
    arch = bk.newest_archive(bk.DEFAULT_HISTORY)
    px = bk.load_prices(arch).set_index("delivery_utc")
    curves = load_curves(arch)
    with Pool(3, initializer=_init, initargs=(px, curves)) as pool:
        parts = pool.map(_hist_day, sorted(dm.items()), chunksize=10)
    return pd.DataFrame([r for part in parts for r in part])


if __name__ == "__main__":
    assert rs.ladder is sized._rs_ladder
    which = sys.argv[1:] or ["live", "hist"]
    if "live" in which:
        L = live()
        L.to_parquet(OUT / "live_hourly.parquet")
        m = L[L.match]
        print("live hours", len(L), "matched", len(m), f"({len(m) / max(len(L), 1):.1%})", "days", m.day.nunique(),
              "| full-curve DA vs observed DA, median |Δ|", round(float((m.da_full - m.da).abs().median()), 3), flush=True)
    if "hist" in which:
        H = hist()
        H.to_parquet(OUT / "hist_hourly.parquet")
        print("hist hours", len(H), "days", H.day.nunique(), flush=True)
