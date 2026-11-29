"""Gate-v2 walk-forward (bot/_v2_backtest.run) with swapped impact constants, without touching live files.

K_REAL in bot.strategy_v2 (sizing) and REALISED_K_IMBALANCE in bot._v2_backtest (simulated world) are module
globals read at call time, so this process overrides them in memory only.

  SF_V2_EXTRAS=0 uv run python research/_v3_impact_bt.py --limit-mw 180 --max-orders 10 \
      --k-strategy 0.0195 --k-world 0.0195 --out runs/research/v3_impact/x.csv
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bot import _v2_backtest as eng  # noqa: E402
from bot import backtest as bk  # noqa: E402
from bot import strategy_v2  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit-mw", type=float, required=True)
    ap.add_argument("--max-orders", type=int, default=10)
    ap.add_argument("--k-strategy", type=float, required=True)
    ap.add_argument("--k-world", type=float, required=True)
    ap.add_argument("--start", default="2023-07-01")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    strategy_v2.K_REAL = a.k_strategy
    eng.REALISED_K_IMBALANCE = a.k_world
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    tz = json.loads((archive / "manifest.json").read_text()).get("market_tz", "UTC")
    prices, curves = bk.load_prices(archive), load_curves(archive)
    t0 = time.time()
    d = eng.run(strategy_v2.decide, prices, curves, tz, a.limit_mw, a.max_orders, pd.Timestamp(a.start, tz="UTC"))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    d.to_csv(a.out, index=False)
    s = eng.summarize(f"v2 K={a.k_strategy} world={a.k_world} {a.limit_mw:g}MW n={a.max_orders}", d)
    print(json.dumps(s | {"secs": round(time.time() - t0)}))


if __name__ == "__main__":
    main()
