"""re6: DA microstructure on live curves + re-clear of our real book vs alternative books.

For every live curve day whose source_round_id matches one of our logged rounds (runs/live/pnl.jsonl,
VM copy /tmp/sfm/pnl.jsonl): strip our own orders from the released cumulative curves (base curve =
everyone except us), check clear(full) == logged DA and clear_book(base, our book) == logged DA/fills,
then re-clear alternative books on the base curve. Realised is the logged one; alternative books get
realised' = realised - kr*(net_alt - net_actual) (kr = 0 and 0.0195 reported).
Run: .venv/bin/python -I research/sf_re_re6/reclear.py
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot.impact import clear  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)
LO, HI = -500.0, 4000.0


def logs():
    by = {}
    for f in ["/tmp/sfm/pnl.jsonl", str(ROOT / "runs/live/pnl.jsonl")]:
        for line in open(f):
            r = json.loads(line)
            by[r["round"]] = r
    return by


def strip(p, S, D, orders):
    S2, D2 = S.copy(), D.copy()
    for side, lim, v in orders:
        if side == "buy":
            D2 = D2 - np.where(p <= lim + 1e-6, v, 0.0)
        else:
            S2 = S2 - np.where(p >= lim - 1e-6, v, 0.0)
    return np.maximum(S2, 0), np.maximum(D2, 0)


def pnl(orders, fills, p_da, real):
    net = sum((f if o[0] == "buy" else -f) for o, f in zip(orders, fills))
    return net, net * (real - p_da)


def books(orders, absS):
    """Alternative books derived from the logged book (same side, same hour)."""
    side = orders[0][0]
    sg = 1 if side == "buy" else -1
    lims = sorted({o[1] for o in orders}, reverse=(side == "buy"))
    q = sum(o[2] for o in orders)
    mk = HI if side == "buy" else LO
    out = {"ACT": orders}
    for m in (6, 12, 24, 36, 48, 60, 90, 120):
        out[f"MKT{m}"] = [(side, mk, float(m))]
    out["MKTq"] = [(side, mk, q)]  # same total MW as ours, unlimited
    # aggressive half = the 5 most aggressive rungs (only defined for the 10-rung 2-half book)
    if len(orders) == 10:
        o = sorted(orders, key=lambda x: -sg * x[1])
        agg, pas = o[:5], o[5:]
        out["H13"] = ([(s, l - sg * 10.0, v) for s, l, v in agg] if absS is not None and absS < 13 else agg) + pas
        out["PAS"] = [(s, l - sg * 20.0, v) for s, l, v in agg] + pas  # +20 half moved to passive level
        out["AGG"] = agg + [(s, l + sg * 20.0, v) for s, l, v in pas]  # all at +20
        out["MKTagg"] = [(side, mk, sum(v for _, _, v in agg))] + pas  # +20 half -> market
        out["MKTall60"] = [(side, mk, 60.0)]
    if absS is not None:  # |Ŝ|-scaled size (same ladder, volumes scaled)
        out["S13"] = [(s_, l, v * (0.5 if absS < 13 else 1.0)) for s_, l, v in orders]
        out["S21"] = [(s_, l, v * (1 / 3 if absS < 21 else 1.0)) for s_, l, v in orders]
        out["Z5"] = [] if absS < 5.4 else orders
    return out


def shat():
    d = {}
    for f in [str(ROOT / "runs/live/v2rb_shat.jsonl"), "/tmp/sfm/v2rb_shat.jsonl"]:
        try:
            for line in open(f):
                r = json.loads(line)
                d[pd.Timestamp(r["delivery_utc"])] = r["s_hat"]
        except FileNotFoundError:
            pass
    return d


def main():
    L = logs()
    SH = shat()
    K, R, chk = [], [], []
    for f in sorted(glob.glob(str(ROOT / "data/orders_decode/curves/curves_2025-*.json"))):
        c = json.load(open(f))
        day = c["days"][0]["delivery_day"]
        lg = L.get(c["days"][0]["source_round_id"])
        byh = {}
        if lg:
            for h in lg["hours"]:
                byh.setdefault(int(h["hour"]), []).append(h)
        for pr in c["products"]:
            t = pd.Timestamp(pr["delivery_start"])
            hr = t.hour
            p = np.asarray(pr["price_eur_mwh"], float)
            S = np.asarray(pr["cumulative_supply_mw"], float)
            D = np.asarray(pr["cumulative_demand_mw"], float)
            rows = byh.get(hr, [])
            orders = [(h["side"], float(h["price"]), float(h["mw"])) for h in rows]
            Sb, Db = strip(p, S, D, orders) if orders else (S, D)
            base = clear(p, Sb, Db)[0]
            full = clear(p, S, D)[0]
            # impact slopes on the base curve (market orders of size X), both sides
            k = dict(day=day, hour=hr, stripped=bool(lg), base=base, full=full)
            for X in (6, 20, 60, 120):
                pb = clear_book(p, Sb, Db, [("buy", HI, float(X))])[1]
                ps = clear_book(p, Sb, Db, [("sell", LO, float(X))])[1]
                k[f"Kb{X}"] = (pb - base) / X
                k[f"Ks{X}"] = (base - ps) / X
            K.append(k)
            if not orders:
                continue
            real = rows[0]["realised"]
            da_log = rows[0]["da"]
            _, pa, fa = clear_book(p, Sb, Db, orders)
            chk.append(dict(day=day, hour=hr, da_log=da_log, full=full, reclear=pa,
                            fill_log=sum(h["filled"] for h in rows), fill_re=float(fa.sum()),
                            pnl_log=sum(h["pnl"] for h in rows)))
            s = SH.get(t)
            net_act, _ = pnl(orders, fa, pa, real)
            rec = dict(day=day, hour=hr, side=orders[0][0], n=len(orders), q=sum(o[2] for o in orders),
                       real=real, base=base, da=pa, shat=s, own_imp=(pa - base) * (1 if orders[0][0] == "buy" else -1))
            for name, bk in books(orders, abs(s) if s is not None else None).items():
                _, pb, fb = clear_book(p, Sb, Db, bk)
                net, _ = pnl(bk, fb, pb, real) if bk else (0.0, 0.0)
                pb = pb if bk else pa
                for kr in (0.0, 0.0195):
                    rr = real - kr * (net - net_act)
                    rec[f"{name}|{kr}"] = net * (rr - pb)
                rec[f"{name}|mwh"] = abs(net)
            R.append(rec)
    K = pd.DataFrame(K); R = pd.DataFrame(R); chk = pd.DataFrame(chk)
    K.to_csv(OUT / "k.csv", index=False); R.to_csv(OUT / "reclear.csv", index=False); chk.to_csv(OUT / "check.csv", index=False)


if __name__ == "__main__":
    main()
