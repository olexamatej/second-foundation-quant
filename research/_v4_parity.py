"""Parity: strategy_v4 with every switch off vs strategy_v2.decide on the gate engine's briefs (bot/_v2_backtest.py).

Checks both entry points: decide() with SF_V4_* unset (the live path) and decide_with(Config()) (the v4 book code
with v2's values), book for book after bot.run.clip, every day from --start.
  uv run python research/_v4_parity.py --limit-mw 60 --max-orders 10
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bot import backtest as bk  # noqa: E402
from bot import strategy_v2, strategy_v4  # noqa: E402
from bot.run import clip  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit-mw", type=float, default=60.0)
    ap.add_argument("--max-orders", type=int, default=10)
    ap.add_argument("--start", default="2023-07-01")
    a = ap.parse_args()
    for k in [k for k in os.environ if k.startswith("SF_V4_")]:
        del os.environ[k]
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    tz = json.loads((archive / "manifest.json").read_text()).get("market_tz", "UTC")
    prices = bk.load_prices(archive)
    start = pd.Timestamp(a.start, tz="UTC")
    days = diff_live = diff_book = orders = 0
    t0 = time.time()
    for _, day in prices.groupby("delivery_day", sort=True):
        if day["delivery_utc"].iloc[0] < start or day["realised"].isna().all():
            continue
        gate = day["gate_utc"].iloc[0]
        brief = bk.make_brief(day, tz, a.limit_mw, -500.0, 4000.0, a.max_orders)
        sp = bk.known_spreads(prices, gate)
        c = (brief["order_constraints"], set(brief["products"]))
        ref = clip(strategy_v2.decide(brief, sp), *c)
        live = clip(strategy_v4.decide(brief, sp), *c)
        own = clip(strategy_v4.decide_with(strategy_v4.Config(), brief, sp), *c)
        days += 1
        orders += len(ref)
        diff_live += live != ref
        diff_book += own != ref
    print(f"limit {a.limit_mw:g} MW, {a.max_orders} orders/side, {days} days, {orders} v2 orders, "
          f"days differing: decide() {diff_live}, decide_with(Config()) {diff_book}, {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
