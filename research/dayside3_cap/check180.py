"""dayside3_cap: frozen 180 MW check of the field-impact prediction (run once >= 10 settled 180 MW days exist).

  .venv/bin/python -I research/krejzac/fetch.py            # external mirror, incremental (no game API)
  .venv/bin/python -I research/dayside3_cap/build.py       # refresh hourly frame (needs logged Ŝ for those days)
  .venv/bin/python -I research/dayside3_cap/check180.py

Frozen predictions (out_causal.txt, κ̂ from the 20 MW era only, written before any 180 MW day settled):
  daily slope R_res|shm at 180 MW
    field scales with the cap (crowd|Ŝ ≈ 3 × the 60 MW 16 MW/€):  −1.81  95 % [−2.49, −1.12]
    field does not scale further (stays at 60 MW size):           −0.63  95 % [−0.69, −0.57]
  and via field volume: b̂ = +0.08 − 0.0397·(crowd_D|shm, MW/€) once 180 MW curves are decoded.
Read: below −1.1 means the scaling model holds and the day-level Ŝ slope y|shm is expected to turn negative (the sign-
following day book then loses on the day level: escalate to the user with these numbers; no live change without OK).
Between −0.8 and −0.5 means the field did not scale and the 60 MW state continues.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

D = Path(__file__).resolve().parents[2] / "data/dayside3_cap"


def main():
    H = pd.read_parquet(D / "hourly.parquet")
    h = H[(H.era == "180") & (H.hour >= 6)].dropna(subset=["S", "R_res"])
    d = h.groupby("day").agg(shm=("S", "mean"), R=("R_res", "mean"), y=("spread", "mean"), n=("S", "size"))
    d = d[d.n >= 17]
    print(f"settled 180 MW days with Ŝ: {len(d)}")
    if len(d) < 10:
        print("fewer than 10 days: no verdict (frozen rule)")
        return
    x, y = d.shm.to_numpy(), d.R.to_numpy()
    b = np.polyfit(x, y, 1)[0]
    rng = np.random.default_rng(7)
    bs = [np.polyfit(x[i], y[i], 1)[0] for i in (rng.integers(0, len(d), len(d)) for _ in range(2000))]
    print(f"slope R_res|shm {b:+.3f}  95% [{np.percentile(bs, 2.5):+.3f}, {np.percentile(bs, 97.5):+.3f}]  "
          f"slope y|shm {np.polyfit(x, d.y.to_numpy(), 1)[0]:+.3f}")
    print("verdict:", "SCALES (field impact ∝ cap)" if b < -1.1 else ("NO FURTHER SCALING" if b > -0.8 else "IN BETWEEN"))


if __name__ == "__main__":
    main()
