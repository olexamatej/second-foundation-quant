"""Record walk-forward per-hour Ŝ of a v4 base model (strategy_v4.predict: v2, v3 or v2r) + realised spread for v4's confidence table.

Each day's Ŝ comes from a model fitted on rows before that day's gate, so conf_table(asof=gate) over these rows is
out of sample. Same day loop and briefs as bot/_v2_backtest.py.
  uv run python research/_v4_record.py --base v2 --out runs/research/v4/pred_v2.parquet
  uv run python research/_v4_record.py --base v3 --out runs/research/v4/pred_v3.parquet
  uv run python research/_v4_record.py --base v2r --out runs/research/v4/pred_v2r.parquet
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bot import backtest as bk  # noqa: E402
from bot import strategy_v4 as v4  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2023-03-01")
    ap.add_argument("--base", default="v2", choices=v4.BASES)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    tz = json.loads((archive / "manifest.json").read_text()).get("market_tz", "UTC")
    prices = bk.load_prices(archive)
    start = pd.Timestamp(a.start, tz="UTC")
    rows, t0 = [], time.time()
    for _, day in prices.groupby("delivery_day", sort=True):
        if day["delivery_utc"].iloc[0] < start or day["realised"].isna().all():
            continue
        gate = day["gate_utc"].iloc[0]
        brief = bk.make_brief(day, tz, 180.0, -500.0, 4000.0, 1)
        pred = v4.predict(brief, bk.known_spreads(prices, gate), a.base)
        if pred is not None:
            rows.append(pred)
    out = pd.concat(rows, ignore_index=True)
    out["delivery_utc"] = pd.to_datetime(out["delivery_utc"], utc=True)
    out = out.merge(prices[["delivery_utc", "spread"]], on="delivery_utc")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(a.out)
    print(f"{len(out)} rows, {time.time() - t0:.0f}s → {a.out}")


if __name__ == "__main__":
    main()
