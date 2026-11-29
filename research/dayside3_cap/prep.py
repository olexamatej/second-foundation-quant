"""dayside3_cap P5 stage 1: re-clear frame for every curve day 2025-05-16..latest (hours 06–23).

Per hour: released curve with our logged orders stripped, the ladder anchor d̂ read from the passive half of the logged
v2rs book (research/deep_audit/r3_OOS/prep.py method), gate Ŝ (data/dayside3_cap/hourly.parquet), realised price
(krejzac), our actual net fill, game cap.  Output: data/dayside3_cap/recs.pkl
  nice .venv/bin/python -I research/dayside3_cap/prep.py
"""
from __future__ import annotations

import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research/deep_audit/r3_OOS"))
from bot import strategy_v2rs as rs  # noqa: E402
from bot.impact import clear  # noqa: E402
from prep import anchor, strip  # noqa: E402  (r3_OOS helpers, pure)

D = ROOT / "data/dayside3_cap"
LO, HI = -500.0, 4000.0


def logs():
    by_round, by_day = {}, {}
    for f in ["/tmp/sfm/pnl.jsonl", str(ROOT / "runs/live/pnl.jsonl")]:
        if not Path(f).exists():
            continue
        for line in open(f):
            r = json.loads(line)
            by_round[r["round"]] = r
            by_day.setdefault(r["day"], r)
    return by_round, by_day


def main():
    H = pd.read_parquet(D / "hourly.parquet")
    H = H[H.era != "hist"]
    Lr, Ld = logs()
    recs, chk = [], []
    for f in sorted((ROOT / "data/orders_decode/curves").glob("curves_*.json")):
        day = f.stem.split("_")[1]
        c = json.loads(f.read_text())
        lg = Lr.get(c["days"][0]["source_round_id"]) or Ld.get(day)
        if not lg:
            continue
        byh = {}
        for h in lg["hours"]:
            byh.setdefault(int(h["hour"]), []).append(h)
        for pr in c["products"]:
            t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
            if t.hour < 6 or t not in H.index:
                continue
            row = H.loc[t]
            s, real = float(row.S), float(row.real)
            rows = byh.get(t.hour, [])
            orders = [(h["side"], float(h["price"]), float(h["mw"])) for h in rows]
            if len(orders) != 10 or not np.isfinite(s) or s == 0 or not np.isfinite(real):
                continue
            p = np.asarray(pr["price_eur_mwh"], float)
            S = np.asarray(pr["cumulative_supply_mw"], float)
            Dm = np.asarray(pr["cumulative_demand_mw"], float)
            Sb, Db = strip(p, S, Dm, orders)
            sg = 1.0 if orders[0][0] == "buy" else -1.0
            d = anchor(orders) - sg * abs(s)
            # rebuild check with the logged regime's cap (60/20) and WEAK_S
            weak = 13.0 if day >= "2026-01-26" else 0.0
            old = rs.WEAK_S
            rs.WEAK_S = weak
            try:
                rb = rs.ladder(s, d, float(row.cap), 10, LO, HI)
            finally:
                rs.WEAK_S = old
            same = np.sign(s) == sg
            err = max(abs(a[1] - b[1]) for a, b in zip(sorted(rb), sorted(orders))) if same and len(rb) == 10 else np.inf
            chk.append(dict(day=day, hour=t.hour, same_side=same, px_err=err, strategy=lg.get("strategy")))
            net = sum((h["filled"] if h["side"] == "buy" else -h["filled"]) for h in rows)
            recs.append(dict(t=t, day=day, hour=t.hour, p=p, S=Sb, D=Db, d=d, s=s, real=real, net_act=float(net),
                             cap=float(row.cap), era=str(row.era), da=float(row.da)))
    chk = pd.DataFrame(chk)
    chk["exact"] = chk.same_side & (chk.px_err < 0.02)
    chk.to_csv(D / "check_rebuild.csv", index=False)
    chk["mo"] = chk.day.str[:7]
    print("hours", len(recs), "days", len({r["day"] for r in recs}))
    print(chk.groupby("mo").agg(h=("exact", "size"), exact=("exact", "mean"), same=("same_side", "mean")).round(3).T.to_string())
    pickle.dump(recs, open(D / "recs.pkl", "wb"))


if __name__ == "__main__":
    main()
