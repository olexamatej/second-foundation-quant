"""k1: per-hour DA impact on the base curve (live curves minus our orders), crowd net, our book, and PnL vs ladder K.

Read-only. Inputs: data/orders_decode/curves/*.json, runs/live/pnl.jsonl + /tmp/sfm/pnl.jsonl, Ŝ logs.
Output: out/hours.csv (one row per curve hour) and out/kgrid.csv (PnL of the H13 ladder re-cleared at other K).
Run: .venv/bin/python -I research/sf_r2_k1/build.py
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
sys.path.insert(0, str(ROOT / "research/orders_decode"))
sys.path.insert(0, str(ROOT / "research/sf_re_re6"))
from bot.impact import clear  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2rs as rs  # noqa: E402
from reclear import logs, strip, shat  # noqa: E402
import decode  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)
LO, HI = -500.0, 4000.0
SIZES = (6, 12, 24, 36, 48, 60)
KGRID = (0.004, 0.0077, 0.0125, 0.0195, 0.03)
K_LIVE = 0.0195


def d_hat_from_book(orders, s):
    """Back out D̂ from the passive half of the logged split book (K = 0.0195, FRAC 0.5, 5+5 tranches)."""
    side = orders[0][0]
    sg = 1 if side == "buy" else -1
    q = sum(o[2] for o in orders)
    pas = sorted(orders, key=lambda x: -sg * x[1])[5:]
    qh = q / 2
    lim1 = pas[0][1]  # most aggressive passive tranche, i = 1
    return lim1 - sg * (abs(s) - 2 * K_LIVE * 0.5 * qh / 5)


def book_at(s, d, K, cap):
    old = v2.K_REAL
    v2.K_REAL = K
    try:
        return rs.ladder(s, d, cap, 10, LO, HI)
    finally:
        v2.K_REAL = old


def main():
    L = logs()
    SH = shat()
    H, G = [], []
    for f in sorted(glob.glob(str(ROOT / "data/orders_decode/curves/curves_*.json"))):
        c = json.load(open(f))
        day = c["days"][0]["delivery_day"]
        lg = L.get(c["days"][0]["source_round_id"])
        cap = 60.0 if day >= "2025-07-31" else 20.0
        byh = {}
        if lg:
            for h in lg["hours"]:
                byh.setdefault(int(h["hour"]), []).append(h)
        try:
            dec, _ = decode.extract_day(c["products"], cap)
            dec = dec[dec.kind != "ambig"]
            tnet = (np.where(dec.side == "buy", 1, -1) * dec.fill_mw).groupby(dec.hour).sum()
        except Exception:
            tnet = pd.Series(dtype=float)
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
            own = sum((h["filled"] if h["side"] == "buy" else -h["filled"]) for h in rows)
            r = dict(day=day, hour=hr, cap=cap, matched=bool(lg), base=base, full=full, own=own,
                     team_dec=float(tnet.get(hr, 0.0)), n_ord=len(orders),
                     q=sum(o[2] for o in orders), filled=sum(h["filled"] for h in rows),
                     realised=rows[0]["realised"] if rows else np.nan, pnl=sum(h["pnl"] for h in rows),
                     shat=SH.get(t))
            for X in SIZES:
                pb = clear_book(p, Sb, Db, [("buy", HI, float(X))])[1]
                ps = clear_book(p, Sb, Db, [("sell", LO, float(X))])[1]
                r[f"Kb{X}"] = (pb - base) / X
                r[f"Ks{X}"] = (base - ps) / X
            H.append(r)
            s = r["shat"]
            if len(orders) != 10 or not np.isfinite(r["realised"]):
                continue
            sg = 1 if orders[0][0] == "buy" else -1
            if r["q"] < cap - 0.05:  # uncapped: |Ŝ| = 2·K·q exactly
                s = sg * 2 * K_LIVE * r["q"]
            elif s is None or np.sign(s) != sg:  # capped and Ŝ log missing/misaligned
                continue
            d = d_hat_from_book(orders, s)
            rs.WEAK_S = 13.0 if day >= "2026-01-26" else 0.0
            chk = book_at(s, d, K_LIVE, cap)
            rs.WEAK_S = 13.0  # K grid always on the live H13 ladder
            match = len(chk) == 10 and max(abs(a[1] - b[1]) for a, b in zip(sorted(chk), sorted(orders))) < 0.05 \
                and abs(sum(o[2] for o in chk) - r["q"]) < 0.05
            g = dict(day=day, hour=hr, cap=cap, match=match, shat=s, real=r["realised"])
            _, pa, fa = clear_book(p, Sb, Db, orders)
            net_act = sum((x if o[0] == "buy" else -x) for o, x in zip(orders, fa))
            for K in KGRID:
                bk = book_at(s, d, K, cap)
                _, pk, fk = clear_book(p, Sb, Db, bk)
                net = sum((x if o[0] == "buy" else -x) for o, x in zip(bk, fk))
                for kr in (0.0, 0.0195):
                    g[f"{K}|{kr}"] = net * (r["realised"] - kr * (net - net_act) - pk)
                g[f"{K}|net"] = net
            G.append(g)
    pd.DataFrame(H).to_csv(OUT / "hours.csv", index=False)
    pd.DataFrame(G).to_csv(OUT / "kgrid.csv", index=False)
    print(len(H), len(G))


if __name__ == "__main__":
    main()
