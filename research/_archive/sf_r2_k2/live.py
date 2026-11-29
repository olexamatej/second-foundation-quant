"""Live re-clear of K0 variants on the real released curves (research/sf_re_re6/reclear.py method).

Per traded hour: strip our logged orders from the cumulative curves (base = everyone else), take Ŝ from the v2rb_shat
logs, recover D̂ from the logged book (logged prices − the rebuilt book at D̂ = 0, median), keep only hours where the
rebuilt base book (ks = kp = 0.0195) reproduces the logged book to ≤ 0.011 €, then re-clear every kbooks variant.
Per-hour cap = logged q when it is below |Ŝ|/2K0 (night20 caps etc.), else the phase cap. Live MIN_TRANCHE_MW = 1.
Realised' = realised − kr·(net_alt − net_logged), kr ∈ {0, 0.02}. Output out/live.csv (one row per hour).
Baseline = the H13 rule applied on every day (also before it went live 2026-01-26).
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
sys.path[:0] = [str(ROOT), str(HERE), str(ROOT / "research/sf_re_re6")]
from bot.impact import clear  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
import kbooks  # noqa: E402
from reclear import logs, strip, pnl, shat  # noqa: E402

kbooks.MIN_TR = 1.0  # live bot/strategy_v2.MIN_TRANCHE_MW
LO, HI = -500.0, 4000.0
OFF_OLD = 20.0  # before 01-26 the weak-Ŝ half sat +20: used only to validate D̂ recovery


def rebuild(name, s, d, cap, n, h13):
    if h13:
        return kbooks.book(name, s, d, cap, n, LO, HI)
    o = kbooks.book(name, s, d, cap, n, LO, HI)
    if abs(s) < 13 and n >= 2:  # undo H13 on the aggressive half for the validation of pre-H13 days
        sg = 1 if s > 0 else -1
        na = len(o) // 2 if len(o) > 1 else 0
        o = [(sd, round(p + sg * 10.0, 2), v) if i < na else (sd, p, v) for i, (sd, p, v) in enumerate(o)]
    return o


def main():
    L, SH = logs(), shat()
    R, bad = [], 0
    files = sorted(glob.glob(str(ROOT / "data/orders_decode/curves/curves_202[56]-*.json")))
    for f in files:
        c = json.load(open(f))
        day = c["days"][0]["delivery_day"]
        if day < "2025-05-16":
            continue
        lg = L.get(c["days"][0]["source_round_id"])
        if not lg:
            continue
        h13 = day >= "2026-01-26"
        byh = {}
        for h in lg["hours"]:
            byh.setdefault(int(h["hour"]), []).append(h)
        phase_cap = 60.0 if day >= "2025-07-31" else 20.0
        for pr in c["products"]:
            t = pd.Timestamp(pr["delivery_start"])
            rows = byh.get(t.hour, [])
            s = SH.get(t)
            if not rows or s is None or not np.isfinite(s) or s == 0:
                continue
            orders = [(h["side"], float(h["price"]), float(h["mw"])) for h in rows]
            if (orders[0][0] == "buy") != (s > 0):
                bad += 1; continue
            n = 10 if phase_cap == 60 else len(orders)
            qlog = sum(o[2] for o in orders)
            cap = phase_cap if abs(s) / (2 * kbooks.BASE) <= qlog * 1.02 + 0.05 or qlog > phase_cap - 0.1 else round(qlog, 1)
            z = rebuild(kbooks.nm(kbooks.BASE, kbooks.BASE), s, 0.0, cap, n, h13)
            if len(z) != len(orders):
                bad += 1; continue
            lp = sorted(orders, key=lambda o: o[1]); zp = sorted(z, key=lambda o: o[1])
            d = float(np.median([a[1] - b[1] for a, b in zip(lp, zp)]))
            chk = rebuild(kbooks.nm(kbooks.BASE, kbooks.BASE), s, d, cap, n, h13)
            if max(abs(a[1] - b[1]) for a, b in zip(sorted(orders, key=lambda o: o[1]), sorted(chk, key=lambda o: o[1]))) > 0.011 \
                    or max(abs(a[2] - b[2]) for a, b in zip(orders, chk)) > 0.002:
                bad += 1; continue
            p = np.asarray(pr["price_eur_mwh"], float)
            S = np.asarray(pr["cumulative_supply_mw"], float)
            D = np.asarray(pr["cumulative_demand_mw"], float)
            Sb, Db = strip(p, S, D, orders)
            real = rows[0]["realised"]
            _, pa, fa = clear_book(p, Sb, Db, orders)
            net_act, _ = pnl(orders, fa, pa, real)
            rec = dict(day=day, hour=t.hour, shat=s, cap=cap, phase=phase_cap, real=real, da_log=rows[0]["da"], da_re=pa,
                       log_pnl=sum(h["pnl"] for h in rows), act_pnl=net_act * (real - pa))
            for name in kbooks.CANDS:
                bk = kbooks.book(name, s, d, cap, n, LO, HI)
                _, pb, fb = clear_book(p, Sb, Db, bk)
                net, _ = pnl(bk, fb, pb, real)
                for kr in (0.0, 0.02):
                    rec[f"{name}|{kr:g}"] = net * (real - kr * (net - net_act) - pb)
                rec[f"{name}|net"] = net
                rec[f"{name}|q"] = sum(v for _, _, v in bk)
            R.append(rec)
    R = pd.DataFrame(R)
    (HERE / "out").mkdir(exist_ok=True)
    R.to_csv(HERE / "out" / "live.csv", index=False)
    print("hours kept", len(R), "dropped", bad, "days", R.day.nunique(), R.day.min(), R.day.max())


if __name__ == "__main__":
    main()
