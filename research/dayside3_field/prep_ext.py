"""Re-clear frame for this study: research/deep_audit/r3_OOS/out/hours_base.pkl (60 MW, 2025-07-31..2026-08-29, read-only)
extended to the newest released curves (2026-08-30..) with the same method as r3_OOS/prep.py: strip our logged book from
the released curve, read the ladder anchor d from the passive half, Ŝ from runs/live/shat_final.jsonl (what the bot
traded), realised from krejzac. Output: data/dayside3_field/hours_ext.pkl.  No API calls.
"""
from __future__ import annotations

import glob
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research/deep_audit/r3_OOS"))
from bot.impact import clear  # noqa: E402
from prep import anchor, strip  # noqa: E402

D3 = ROOT / "data/dayside3_field"
START = "2026-08-30"


def main():
    base = pickle.load(open(ROOT / "research/deep_audit/r3_OOS/out/hours_base.pkl", "rb"))
    H = pd.read_parquet(D3 / "hourly.parquet")
    real = H.real.dropna()
    L = {}
    for line in open(ROOT / "runs/live/pnl.jsonl"):
        r = json.loads(line)
        L[r["round"]] = r
    sh = {}
    for line in open(ROOT / "runs/live/shat_final.jsonl"):
        r = json.loads(line)
        if r.get("aligned"):
            for p, s in zip(r["products"], r["s_hat"]):
                sh[pd.Timestamp(p).tz_convert("UTC")] = s
    files = {}
    for d in ["data/sf_shadow/curves", "data/orders_decode/curves"]:
        for f in glob.glob(str(ROOT / d / "curves_*.json")):
            files[Path(f).stem.split("_")[1]] = f
    recs, nd = [], 0
    for day, f in sorted(files.items()):
        if day < START:
            continue
        c = json.load(open(f))
        lg = L.get(c["days"][0]["source_round_id"])
        if not lg:
            continue
        byh = {}
        for h in lg["hours"]:
            byh.setdefault(int(h["hour"]), []).append(h)
        n0 = len(recs)
        for pr in c["products"]:
            t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
            hr = t.hour
            if hr < 6 or t not in sh or t not in real.index:
                continue
            rows = byh.get(hr, [])
            orders = [(h["side"], float(h["price"]), float(h["mw"])) for h in rows]
            s = float(sh[t])
            if len(orders) != 10 or not np.isfinite(s) or s == 0:
                continue
            p = np.asarray(pr["price_eur_mwh"], float)
            Sb, Db = strip(p, np.asarray(pr["cumulative_supply_mw"], float), np.asarray(pr["cumulative_demand_mw"], float), orders)
            sg = 1.0 if orders[0][0] == "buy" else -1.0
            d = anchor(orders) - sg * abs(s)
            recs.append(dict(t=t, day=day, hour=hr, p=p, S=Sb, D=Db, d=d, s=s, real=float(real[t]),
                             real_log=float(rows[0]["realised"]),
                             net_act=float(sum((h["filled"] if h["side"] == "buy" else -h["filled"]) for h in rows)),
                             base=clear(p, Sb, Db)[0], strategy=lg["strategy"]))
        nd += len(recs) > n0
    print("ext hours", len(recs), "days", nd, recs[0]["day"] if recs else None, recs[-1]["day"] if recs else None)
    r = pd.DataFrame([{k: v for k, v in x.items() if k not in ("p", "S", "D")} for x in recs])
    print("realised krejzac vs log max |Δ|", (r.real - r.real_log).abs().max())
    print(r.groupby("strategy").day.nunique())
    pickle.dump(base + recs, open(D3 / "hours_ext.pkl", "wb"))


if __name__ == "__main__":
    main()
