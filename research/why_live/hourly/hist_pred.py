"""Stage 1 of the hourly-correction history gate: dump per-gate Ŝ_v2r, D̂ per delivery hour (same day loop, briefs and
known_spreads(gate) as research/drift_fix/hist_bt.py). Clearing/variants happen in hist_eval.py.

  nice -n 19 .venv/bin/python research/why_live/hourly/hist_pred.py --start 2023-07-01 --end 2024-04-01 --out research/why_live/hourly/out/p_a.parquet
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from bot import backtest as bk  # noqa: E402
from bot import strategy_v2r as v2r  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2023-07-01")
    ap.add_argument("--end", default="2025-01-01")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    tz = json.loads((archive / "manifest.json").read_text()).get("market_tz", "UTC")
    prices = bk.load_prices(archive)
    start, end = pd.Timestamp(a.start, tz="UTC"), pd.Timestamp(a.end, tz="UTC")
    rows, t0 = [], time.time()
    for day_str, day in prices.groupby("delivery_day", sort=True):
        if not start <= day["delivery_utc"].iloc[0] < end or day["realised"].isna().all():
            continue
        known = bk.known_spreads(prices, day["gate_utc"].iloc[0])
        brief = bk.make_brief(day, tz, 20.0, -500.0, 4000.0, 1)
        try:
            pr = v2r.predict(brief, known)
        except Exception:
            pr = None
        if pr is None:
            continue
        by_t = day.set_index("delivery_utc")
        for t, s0, dh in zip(pd.to_datetime(pr["delivery_utc"], utc=True), pr["s_hat"], pr["d_hat"]):
            r = by_t.loc[t]
            rows.append({"day": day_str, "t": t, "s0": float(s0), "d_hat": float(dh), "spread": r["spread"],
                         "da": r["da"], "realised": r["realised"]})
    out = pd.DataFrame(rows)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(a.out)
    print(f"{out['day'].nunique()} days, {time.time() - t0:.0f}s -> {a.out}")


if __name__ == "__main__":
    main()
