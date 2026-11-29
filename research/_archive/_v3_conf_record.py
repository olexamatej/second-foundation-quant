"""Record v2's walk-forward per-hour predictions (s_hat, d_hat) + outcomes + regime columns to parquet.

Same day loop/briefs as bot/_v2_backtest.py (decide → predict only). One process per feeds variant, because
strategy_v2 reads SF_V2_EXTRAS at import:
  uv run python research/_v3_conf_record.py --out runs/research/v3_conf/pred_feeds.parquet
  SF_V2_EXTRAS=0 uv run python research/_v3_conf_record.py --out runs/research/v3_conf/pred_nofeeds.parquet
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
from bot import strategy_v2 as v2  # noqa: E402
from bot import _v2_core as core  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2023-03-01")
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
        pred = v2.predict(brief, bk.known_spreads(prices, gate))
        if pred is None:
            continue
        pred = pred.assign(gate_utc=gate)
        rows.append(pred)
    out = pd.concat(rows, ignore_index=True)
    out["delivery_utc"] = pd.to_datetime(out["delivery_utc"], utc=True)
    out = out.merge(prices[["delivery_utc", "delivery_day", "da", "realised", "spread"]], on="delivery_utc")
    h = core.history_frame()
    reg = pd.DataFrame(index=h.index)
    for tech, (act, view) in core.TARGETS.items():
        if view in h.columns and act in h.columns:
            reg[f"imb_{tech}"] = h[act] - h[view]
    hd = core.with_da_view(h)
    for tech in ("solar", "wind", "load"):
        reg[f"imb_{tech}"] = hd[core.TARGETS[tech][0]] - hd[f"{tech}_da"]
        reg[f"{tech}_da"] = hd[f"{tech}_da"]
    for c in ("returning_outage_mw", "thermal_announced_mw", "thermal_available_mw"):
        if c in h.columns:
            reg[c] = h[c]
    reg.index = pd.to_datetime(reg.index, utc=True)
    out = out.merge(reg, left_on="delivery_utc", right_index=True, how="left")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(a.out)
    print(f"{len(out)} rows, {out['delivery_day'].nunique()} days, {time.time() - t0:.0f}s → {a.out}")


if __name__ == "__main__":
    main()
