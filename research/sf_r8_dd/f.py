"""sf_r8_dd step F (generated from d.py): S1 day-level shrink Ŝ' = Ŝ − (1−β)·shm_D, β 0.24 (primary) / 0.5.
Original doc of step D: live test of Ŝ' = Ŝ + w·r̂_D.
(1) Re-clear (re6 method): released curves minus our logged orders = base curve; rebuilt v2rs+H13 books from the
    logged Ŝ (v2rb_shat) and D̂ (v2rd_dhat), w = 0 vs w; realised' = realised − kr·(net_book − net_logged).
(2) Proxy on all live days with Ŝ: q = clip(Ŝ'/2K0, ±cap), pnl = q·(spread − kr·q).
Writes out/s1_reclear.csv, out/s1_proxy.csv. Run: nice .venv/bin/python -I research/sf_r8_dd/d.py
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "research/sizing")); sys.path.insert(0, str(ROOT / "research/crowd180"))
sys.path.insert(0, str(ROOT / "research/sf_re_re6"))
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import clear  # noqa: E402
from bt import v2rs  # noqa: E402
from evaluate import K0  # noqa: E402
from reclear import strip  # noqa: E402

KS = (0.0087, 0.02, 0.028)
WS = (0.5, 1.0)


def lastval(path, key):
    d = {}
    for line in open(path):
        r = json.loads(line)
        d[pd.Timestamp(r["delivery_utc"])] = r[key]
    return d


def book(s, d, cap):
    if not np.isfinite(s):
        return []
    return v2rs(s, d, cap, 10, -500.0, 4000.0, off=10.0 if abs(s) < 13 else 20.0)


def main():
    days = pd.read_parquet(HERE / "out/days_live.parquet")
    rf = {k.strftime("%Y-%m-%d"): v for k, v in days.rhat_frozen.items() if np.isfinite(v)}
    rx = {k.strftime("%Y-%m-%d"): v for k, v in days.rhat_exp.items() if np.isfinite(v)}
    shm = {k.strftime("%Y-%m-%d"): v for k, v in days.shm.items() if np.isfinite(v)}
    rf = shm
    cap_day = {k.strftime("%Y-%m-%d"): v for k, v in days.cap.items()}
    SH = lastval(ROOT / "runs/live/v2rb_shat.jsonl", "s_hat")
    sf = pd.read_parquet(ROOT / "data/shat_full.parquet").dropna(subset=["logged_v2r"])
    for t, v in zip(pd.to_datetime(sf.delivery_utc, utc=True), sf.logged_v2r):
        SH.setdefault(t, float(v))  # same log (corr 1.000), fills 2025-05..10
    DH = lastval(ROOT / "runs/live/v2rd_dhat.jsonl", "d_hat")
    logs = {}
    for line in open(ROOT / "runs/live/pnl.jsonl"):
        r = json.loads(line)
        logs[r["round"]] = r
    R = []
    nchk = nbad = 0
    for f in sorted(glob.glob(str(ROOT / "data/orders_decode/curves/curves_*.json"))):
        c = json.load(open(f))
        day = c["days"][0]["delivery_day"]
        lg = logs.get(c["days"][0]["source_round_id"])
        if lg is None or cap_day.get(day) != 60 or day not in rf:
            continue
        byh = {}
        for h in lg["hours"]:
            byh.setdefault(int(h["hour"]), []).append(h)
        for pr in c["products"]:
            t = pd.Timestamp(pr["delivery_start"])
            rows = byh.get(t.hour, [])
            s, dh = SH.get(t), DH.get(t)
            if not rows or s is None or dh is None:
                continue
            p = np.asarray(pr["price_eur_mwh"], float)
            S = np.asarray(pr["cumulative_supply_mw"], float)
            D = np.asarray(pr["cumulative_demand_mw"], float)
            orders = [(h["side"], float(h["price"]), float(h["mw"])) for h in rows]
            Sb, Db = strip(p, S, D, orders)
            _, pa, fa = clear_book(p, Sb, Db, orders)
            nchk += 1
            nbad += abs(pa - rows[0]["da"]) > 0.01
            real = rows[0]["realised"]
            net_act = sum((f_ if o[0] == "buy" else -f_) for o, f_ in zip(orders, fa))
            rec = dict(day=day, hour=t.hour, act=sum(h["pnl"] for h in rows))
            for cap in (60.0, 180.0):
                variants = {"base": s, "S1": s - 0.76 * shm[day], "S1b": s - 0.5 * shm[day]}
                for name, sv in variants.items():
                    bk = book(sv, dh, cap)
                    if bk:
                        _, pb, fb = clear_book(p, Sb, Db, bk)
                        net = sum((f_ if o[0] == "buy" else -f_) for o, f_ in zip(bk, fb))
                    else:
                        pb, net = pa, 0.0
                    for kr in KS:
                        rec[f"{name}|{cap:g}|{kr}"] = net * (real - kr * (net - net_act) - pb)
            R.append(rec)
    R = pd.DataFrame(R)
    R.to_csv(HERE / "out/s1_reclear.csv", index=False)
    print(f"re-clear: {R.day.nunique()} days, {len(R)} hours; reclear(logged book) DA mismatch >1ct in {nbad}/{nchk} h")
    # proxy on all live days with Ŝ
    P = []
    for t, s in SH.items():
        day = t.strftime("%Y-%m-%d")
        if day not in rf:
            continue
        P.append(dict(delivery_utc=t, day=day, s=s))
    P = pd.DataFrame(P)
    sp = []
    for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
        x = json.load(open(f))
        for h in x["hours"]:
            if h.get("spread_eur_mwh") is not None and h.get("realised_price_eur_mwh") is not None:
                sp.append(dict(delivery_utc=pd.Timestamp(h["delivery_utc"]), spread=h["spread_eur_mwh"]))
    P = P.merge(pd.DataFrame(sp), on="delivery_utc")
    P["cap"] = P.day.map(cap_day)
    for cap in (60.0, 180.0):
        for name, sv in [("base", P.s), ("S1", P.s - 0.76 * P.day.map(shm)), ("S1b", P.s - 0.5 * P.day.map(shm))]:
            q = np.clip(sv / (2 * K0), -cap, cap)
            for kr in KS:
                P[f"{name}|{cap:g}|{kr}"] = q * (P.spread - kr * q)
    P.to_csv(HERE / "out/s1_proxy.csv", index=False)
    print(f"proxy: {P.day.nunique()} days")


if __name__ == "__main__":
    main()
