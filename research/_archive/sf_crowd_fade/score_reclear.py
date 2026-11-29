"""Score reclear.py output: paired daily Δ(arm − base) per block, for each realised-side Kr, both ref modes.
Also base vs the logged live PnL on the same hours (06–23), as a sanity check. Run: .venv/bin/python -I score_reclear.py"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import frame as fr  # noqa: E402
import reclear as rc  # noqa: E402

days = rc.live_days()
logged = {(d, int(h["hour"])): 0.0 for d, r in days.items() for h in r["hours"]}
for d, r in days.items():
    for h in r["hours"]:
        logged[(d, int(h["hour"]))] += float(h.get("pnl") or 0.0)
rows = []
for ref in ("implied", "store"):
    H = pd.read_parquet(HERE / f"out/reclear_hours_{ref}.parquet")
    H["logged"] = [logged.get((d, h), np.nan) for d, h in zip(H.day, H.hour)]
    for blk in ("B", "F", "B+F"):
        g = H if blk == "B+F" else H[H.blk == blk]
        D = g.groupby("day").sum(numeric_only=True)
        if ref == "implied":
            print(f"{blk}: days {len(D)} | base(Kr .0195) {D['pnl_base_0.0195'].mean():+.0f}/d | logged live same hours {D.logged.mean():+.0f}/d")
        for k in rc.KR:
            for arm in ("c1", "c1h", "c3", "tilt_c1", "tilt_c1h", "tilt_c3"):
                d = (D[f"pnl_{arm}_{k}"] - D[f"pnl_base_{k}"])
                st = fr.stats(d)
                rows.append(dict(ref=ref, blk=blk, Kr=k, arm=arm, **st))
            for cn in ("c1", "c1h", "c3"):
                d = D[f"pnl_{cn}_{k}"] - D[f"pnl_tilt_{cn}_{k}"]
                rows.append(dict(ref=ref, blk=blk, Kr=k, arm=f"{cn}-tilt", **fr.stats(d)))
R = pd.DataFrame(rows)
R.to_csv(HERE / "out/reclear_summary.csv", index=False)
pd.set_option("display.width", 200, "display.max_rows", 400)
print(R[(R.Kr == 0.0195)].round({"mean": 0, "t": 2, "ex5": 0, "tot": 0}).to_string(index=False))
print("\nKr sensitivity (implied ref), c1 / c1h / c3:")
print(R[(R.ref == "implied") & R.arm.isin(["c1", "c1h", "c3"])].pivot_table(index=["blk", "arm"], columns="Kr", values=["mean", "t"]).round(2))
