"""Walk-forward solar_adjustment (bot/solar_geometry.spread_adjustment) per product for the days in
runs/research/sizing/v2rb/rec_*.parquet, computed exactly as v2r.predict(physical_solar=True) does.

  nice -n 19 .venv/bin/python research/solar180/adj.py CHUNK NCHUNKS
"""
from __future__ import annotations

import json, os, sys, tempfile, time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ["SF_V2RD_DHAT"] = tempfile.mkstemp(suffix="_v2rd_dhat.jsonl")[1]
os.environ["SF_V2RB_SHAT"] = tempfile.mkstemp(suffix="_v2rb_shat.jsonl")[1]

from bot import backtest as bk, solar_geometry  # noqa: E402
from bot import _v2_core as core, strategy_v2 as v2  # noqa: E402

OUT = ROOT / "research" / "solar180" / "out"


def main():
    i, n = int(sys.argv[1]), int(sys.argv[2])
    rec = pd.concat([pd.read_parquet(f) for f in sorted((ROOT / "runs/research/sizing/v2rb").glob("rec_*.parquet"))])
    days = sorted(rec["day"].unique())
    order = sys.argv[3] if len(sys.argv) > 3 else "asc"
    days = days[::-1] if order == "desc" else days
    mine = set(days[i::n])
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    tz = json.loads((archive / "manifest.json").read_text()).get("market_tz", "UTC")
    prices = bk.load_prices(archive)
    t_end = int(core.training_arrays()["t"].max()) + 1
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"adj_{i}of{n}.csv"
    done = set(pd.read_csv(path)["day"]) if path.exists() else set()
    t0 = time.time()
    for k, d in enumerate(days):
        if d not in mine or d in done:
            continue
        day = prices[prices["delivery_day"] == d]
        gate = day["gate_utc"].iloc[0]
        kn = prices[(prices["end_utc"] <= gate) & prices["spread"].notna()]
        known = kn[["delivery_utc", "spread", "da"]].reset_index(drop=True)
        brief = bk.make_brief(day, tz, 60.0, -500.0, 4000.0, 10)
        df = v2.day_frame(brief, known)
        if df is None:
            continue
        cutoff = min(int(v2._gate(brief).value), t_end)
        extras = all(c in df.columns and df[c].notna().all() for c in core.EXTRA_COLS)
        adj = solar_geometry.spread_adjustment(df, cutoff, extras, v2.LAM)
        pd.DataFrame({"delivery_utc": pd.to_datetime(df["delivery_utc"], utc=True), "day": d, "adj": adj}).to_csv(
            path, mode="a", header=not path.exists(), index=False)
        print(d, f"{time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
