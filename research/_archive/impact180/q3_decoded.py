"""impact180 Q3: per-MW slope of the fundamentals residual on OUR net vs on OTHER teams' decoded net, same hours.

Physics treats every MW of team position the same (DA curve + imbalance price). If our slope is several times the others'
slope, the excess is selection (where our model puts us), not impact. Others = decoded team orders on the released curve
(research/orders_decode, excludes 'ambig' and cannot see buys at the 1200 cap) minus our logged net.
Run after build.py: .venv/bin/python -I research/impact180/q3_decoded.py
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/orders_decode"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import decode  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
rows = []
for f in sorted(glob.glob(str(ROOT / "data/orders_decode/curves/curves_*.json"))):
    c = json.load(open(f))
    day = c["days"][0]["delivery_day"]
    cap = 60.0 if day >= "2025-07-31" else 20.0
    try:
        dec, hrs = decode.extract_day(c["products"], cap)
    except Exception as e:  # noqa: BLE001
        print("skip", day, e)
        continue
    dec = dec[dec.kind != "ambig"]
    net = (np.where(dec.side == "buy", 1, -1) * dec.fill_mw).groupby(dec.hour).sum()
    sell_mkt = dec[(dec.side == "sell") & (dec.kind == "market")].groupby("hour").fill_mw.sum()
    for h in range(24):
        rows.append(dict(day=day, hour=h, dec_net=float(net.get(h, 0.0)), dec_mktsell=float(sell_mkt.get(h, 0.0))))
dd = pd.DataFrame(rows)
H = pd.read_csv(OUT / "hours.csv").merge(dd, on=["day", "hour"], how="inner")
H = H[H.our_net.notna()]
H["others"] = H.dec_net - H.our_net
H.to_csv(OUT / "q3_hours.csv", index=False)

from analyse import ols, dummies, fmt  # noqa: E402  (reuse helpers; analyse prints its tables on import)

comps = ["c_wind", "c_load", "c_solar", "c_thermal"]
print("\n\n## Q3 decoded: c_residual ~ our_net + others_decoded (+ components) [EUR/MWh per MW]")
for era, g in H.groupby(H.cap >= 60):
    lab = "60" if era else "20"
    print(f"--- era {lab}: {len(g)} h, {g.day.nunique()} d ({g.day.min()}..{g.day.max()}), sd others {g.others.std():.0f} MW, "
          f"corr(our, others) {g.our_net.corr(g.others):+.2f}")
    for fe in ((), ("day",)):
        Xc = [g[["our_net", "others"]].to_numpy(float), g[comps].to_numpy(float)]
        Xc += [dummies(g.day)] if fe else [np.ones((len(g), 1))]
        r, n = ols(g.c_residual.to_numpy(float), np.column_stack(Xc), g.day, ["our_net", "others"])
        print(f"   {'day FE' if fe else 'pooled'}: {fmt(r)}")
    # daily level
    d = g.groupby("day").agg(rF=("c_residual", "mean"), our=("our_net", "mean"), oth=("others", "mean"),
                             **{c: (c, "mean") for c in comps}).reset_index()
    wk = pd.to_datetime(d.day).dt.strftime("%G%V")
    r, n = ols(d.rF.to_numpy(float), np.column_stack([d[["our", "oth"]].to_numpy(float), d[comps].to_numpy(float), np.ones(len(d))]), wk, ["our", "oth"])
    print(f"   daily n={n}: {fmt(r)}")
