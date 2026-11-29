"""Fresh panel: the original panel, with r3 extended past 2027-04-04 using the Lufy VM refresh (see research/FRESH_DATA.md).

    .venv/bin/python -I research/adaptive_buckets/build_fresh.py   -> data/adaptive_buckets/panel_fresh.parquet

The source is /tmp/sf_r3x/fresh/h/base.parquet (pre-tilt S, built by prep.py from the VM r3 CSV and shat_all.jsonl).
- Days <= 2027-04-04 keep the original panel rows. Where both sources have them they agree (median |ΔS| 0, y identical).
- Days > 2027-04-04 take y, da, n = q_us, S_pre = S and z = jz from base.parquet.
- shape14: original values for old days; new days recomputed on the joined live spread series.
- dtype and is_hol use the same holiday calendar as build.py.
- Only complete days are kept.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build  # noqa: E402

ROOT = HERE.parents[1]
SRC = Path(os.environ.get("AB_FRESH_BASE", "/tmp/sf_r3x/fresh/h/base.parquet"))
CUT = "2027-04-04"


def main() -> None:
    P = pd.read_parquet(ROOT / "data/adaptive_buckets/panel.parquet")
    B = pd.read_parquet(SRC)
    B = B[B.day > CUT]
    N = pd.DataFrame(dict(day=B.day.astype(str), h=B.h.astype(int), era="r3", cap=180.0, y=B.y, da=B.da,
                          n=B.q_us.fillna(0.0), S_pre=B.S, S_log=B.s_post, z=B.jz, strategy="vm", tilt_src="fresh"))
    N = build.complete(N)
    X = pd.concat([P.drop(columns=["dtype", "is_hol", "dow"]), N], ignore_index=True)
    # Old days keep their original shape14, which build.py computed on every settled hour, incomplete days included.
    # New days get shape14 recomputed on the live spread series (old live y + new y), which reproduces the live formula.
    g = X[X.era != "hist"][["day", "h", "y"]]
    sh = build.shape14(g).set_index(["day", "h"]).shape14
    new = X.day > CUT
    X.loc[new, "shape14"] = [sh.get((d, h)) for d, h in zip(X.day[new], X.h[new])]
    dtp = {d: build.day_type(d) for d in X.day.unique()}
    X["dtype"] = X.day.map(lambda d: dtp[d][0]).astype("int8")
    X["is_hol"] = X.day.map(lambda d: dtp[d][1])
    X["dow"] = pd.to_datetime(X.day).dt.day_of_week.astype("int8")
    X = X.sort_values(["day", "h"]).reset_index(drop=True)
    new = X.day > CUT
    print(f"new days: shape14 NaN share {X.shape14[new].isna().mean():.3f}, z NaN days {X[new].groupby('day').z.first().isna().sum()}")
    X.to_parquet(ROOT / "data/adaptive_buckets/panel_fresh.parquet", index=False)
    for e, g in X.groupby("era", sort=False):
        print(f"{e:4s} {g.day.min()}..{g.day.max()} days {g.day.nunique()}")


if __name__ == "__main__":
    main()
