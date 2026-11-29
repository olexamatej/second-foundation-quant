"""sf_crowd_fade copy of research/sf_r4_cr/build.py (output research/sf_crowd_fade/out/hours.parquet). sf_r4_cr: hourly crowd net (others' decoded positions) from released live DA curves, joined to traded S-hat and spread.

crowd = decoded team fills (limit + market sells + merged buys, excl. ambig) - our logged fill.
Hidden market buys at 1200 merge with inflexible load, so we also keep d_cap = demand at 1200 (load + hidden buys).
Output: out/hours.parquet.  Run: .venv/bin/python -I research/sf_r4_cr/build.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research/orders_decode"))
import decode  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)


def own_fills():
    by = {}
    for f in ["/tmp/sfm/pnl.jsonl", str(ROOT / "runs/live/pnl.jsonl"), str(ROOT / "data/orders_decode/pnl.jsonl")]:
        for line in open(f):
            r = json.loads(line)
            q = np.zeros(24)
            for o in r.get("hours") or []:
                q[int(o["hour"])] += float(o.get("filled") or 0) * (1 if o["side"] == "buy" else -1)
            by.setdefault(r["day"], q)  # first source wins (VM copy is the complete one up to 10-29)
    return by


def load_fc(day):
    p = ROOT / f"data/live_forecasts/{day}.json"
    if not p.exists():
        return np.full(24, np.nan)
    f = pd.DataFrame(json.loads(p.read_text())["forecasts"])
    f = f[f.technology == "load"]
    f["h"] = pd.to_datetime(f.value_date_utc).dt.hour
    f = f.sort_values("create_date_utc").groupby(["forecaster", "h"]).value_mw.last().groupby("h").mean()
    return f.reindex(range(24)).to_numpy()


def main():
    own = own_fills()
    rows = []
    for cp in sorted((ROOT / "data/orders_decode/curves").glob("curves_*.json")):
        day = cp.stem.split("_")[1]
        cap = 20.0 if day < "2025-07-31" else 60.0
        prods = json.loads(cp.read_text())["products"]
        orders, hrs = decode.extract_day(prods, cap)
        h = orders.assign(s=np.where(orders.side == "buy", 1, -1) * orders.fill_mw)
        amb = h[h.kind == "ambig"].groupby("hour").fill_mw.sum().reindex(range(24), fill_value=0.0)
        h = h[h.kind != "ambig"]
        agg = h.groupby("hour").s.sum().reindex(range(24), fill_value=0.0)
        gb = h[h.s > 0].groupby("hour").s.sum().reindex(range(24), fill_value=0.0)
        gs = h[h.s < 0].groupby("hour").s.sum().reindex(range(24), fill_value=0.0)
        dcap = {}
        for pr in prods:
            hh = pd.Timestamp(pr["delivery_start"]).hour
            p = np.asarray(pr["price_eur_mwh"])
            D = np.asarray(pr["cumulative_demand_mw"])
            dcap[hh] = float(D[np.argmin(np.abs(p - decode.CAP_PRICE))])
        q = own.get(day, np.zeros(24))
        lf = load_fc(day)
        hd = hrs.set_index("hour") if "hour" in hrs else None
        for hh in range(24):
            rows.append(dict(day=day, hour=hh, cap=cap, net=agg[hh], gbuy=gb[hh], gsell=gs[hh], ambig=amb[hh],
                             ours=q[hh], crowd=agg[hh] - q[hh], has_own=day in own, d_cap=dcap.get(hh, np.nan),
                             load_fc=lf[hh],
                             da=(hd.loc[hh, "da"] if hd is not None and "da" in hd else np.nan),
                             vol=(hd.loc[hh, "vol"] if hd is not None and "vol" in hd else np.nan)))
    df = pd.DataFrame(rows)
    df.to_parquet(OUT / "hours.parquet")
    print(df.shape, df.day.min(), df.day.max())


if __name__ == "__main__":
    main()
