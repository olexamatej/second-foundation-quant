"""Stage 1: per live 60 MW hour (07-31..latest), the base curve (released curve minus our logged orders), the inferred
ladder anchor d_hat, realised price and our actual net fill. Also the gate-legal feature frame for net_hat.

d_hat: the passive half of the logged v2rs book sits at d + sgn(|Ŝ| − 2·K_REAL·(i−½)·q_p/m) (strategy_v2rs._tranches, off=0),
so A = d + sgn|Ŝ| is read from the logged book and d = A − sgn|Ŝ_recomputed|. Checked by rebuilding the logged book.
Output: out/hours_base.pkl, out/feat.parquet.  Run: .venv/bin/python -I research/sf_r5_nh/prep.py
"""
import glob
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot import strategy_v2 as v2  # noqa: E402
from bot import strategy_v2rs as rs  # noqa: E402
from bot.impact import clear  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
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


def book(s, d, weak_s):
    old = rs.WEAK_S
    rs.WEAK_S = weak_s
    try:
        return rs.ladder(s, d, 60.0, 10, LO, HI)
    finally:
        rs.WEAK_S = old


def anchor(orders):
    """A = d + sgn|Ŝ| from the passive half of a logged 10-order v2rs book."""
    sg = 1.0 if orders[0][0] == "buy" else -1.0
    o = sorted(orders, key=lambda x: -sg * x[1])  # most aggressive first
    pas = o[len(o) // 2:]
    m, qp = len(pas), sum(v for _, _, v in pas)
    a = [p + sg * 2 * v2.K_REAL * (i - 0.5) * qp / m for i, (_, p, _) in enumerate(pas, 1)]
    return float(np.median(a))


def main():
    sh = pd.read_parquet(OUT / "shat_full.parquet").set_index("delivery_utc")
    mk = {}
    for f in sorted(glob.glob("/tmp/sfrefit_nh/rd_*.json")):
        for m in json.load(open(f))["market"]:
            if m.get("realised_available") and m.get("settlement_price_eur_mwh") is not None:
                mk[pd.Timestamp(m["delivery_start"]).tz_convert("UTC")] = m["settlement_price_eur_mwh"]
    L = logs()
    recs, chk = [], []
    for f in sorted(glob.glob(str(ROOT / "data/orders_decode/curves/curves_*.json"))):
        day = Path(f).stem.split("_")[1]
        if day < "2025-07-31":
            continue
        c = json.load(open(f))
        lg = L.get(c["days"][0]["source_round_id"])
        if not lg:
            continue
        byh = {}
        for h in lg["hours"]:
            byh.setdefault(int(h["hour"]), []).append(h)
        weak = 13.0 if day >= "2026-01-26" else 0.0
        for pr in c["products"]:
            t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
            hr = t.hour
            if hr < 6 or t not in sh.index or t not in mk:
                continue
            p = np.asarray(pr["price_eur_mwh"], float)
            S = np.asarray(pr["cumulative_supply_mw"], float)
            D = np.asarray(pr["cumulative_demand_mw"], float)
            rows = byh.get(hr, [])
            orders = [(h["side"], float(h["price"]), float(h["mw"])) for h in rows]
            s = float(sh.loc[t, "s_final"])
            if len(orders) != 10 or not np.isfinite(s) or s == 0:
                continue  # only hours with a full logged v2rs book (anchor needs the passive half)
            Sb, Db = strip(p, S, D, orders)
            sg = 1.0 if orders[0][0] == "buy" else -1.0
            d = anchor(orders) - sg * abs(s)
            rb = book(s, d, weak)
            same_side = (np.sign(s) == sg)
            err = (max(abs(a[1] - b[1]) for a, b in zip(sorted(rb), sorted(orders))) if same_side and len(rb) == 10 else np.inf)
            chk.append(dict(day=day, hour=hr, same_side=same_side, max_px_err=err,
                            mw_err=abs(sum(o[2] for o in rb) - sum(o[2] for o in orders))))
            fills_log = sum((h["filled"] if h["side"] == "buy" else -h["filled"]) for h in rows)
            recs.append(dict(t=t, day=day, hour=hr, p=p, S=Sb, D=Db, d=d, s=s, real=float(mk[t]),
                             real_log=float(rows[0]["realised"]), net_act=float(fills_log),
                             base=clear(p, Sb, Db)[0]))
    chk = pd.DataFrame(chk)
    chk.to_csv(OUT / "check_rebuild.csv", index=False)
    print("hours", len(recs), "days", len({r['day'] for r in recs}))
    print("rebuild: same side %.3f | px err<0.02 %.3f | mw err<0.01 %.3f" % (
        chk.same_side.mean(), (chk.max_px_err < 0.02).mean(), (chk.mw_err < 0.01).mean()))
    r = pd.DataFrame([{k: v for k, v in x.items() if k not in ("p", "S", "D")} for x in recs])
    print("realised rd vs log max abs diff", (r.real - r.real_log).abs().max())
    pickle.dump(recs, open(OUT / "hours_base.pkl", "wb"))


if __name__ == "__main__":
    main()
