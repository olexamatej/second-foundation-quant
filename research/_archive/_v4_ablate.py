"""v4 ablation on the gate engine (bot/_v2_backtest.run): one config × limit per call, per-day CSV + summary JSON line.

Config spec: comma list of base=<v2|v3|v2r>, weekday (= base=v3), conf, crowd, k=<float>, beta=<float> ("v2" = all off). The decide passed to the
engine is strategy_v4.decide with that config in the environment (the live entry point, v2 fallback included).
  uv run python research/_v4_ablate.py --cfg weekday,conf --limit-mw 60 --max-orders 10 --out runs/research/v4/abl
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bot import _v2_backtest as eng  # noqa: E402
from bot import backtest as bk  # noqa: E402
from bot import strategy_v2, strategy_v4  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402

ENV = {"base": "SF_V4_BASE", "weekday": "SF_V4_WEEKDAY", "conf": "SF_V4_CONF", "crowd": "SF_V4_CROWD", "k": "SF_V4_K", "beta": "SF_V4_BETA"}


def set_env(spec: str) -> None:
    for v in ENV.values():
        os.environ.pop(v, None)
    for part in filter(None, spec.split(",")):
        if part == "v2":
            continue
        key, _, val = part.partition("=")
        os.environ[ENV[key]] = val or "1"


def summary(name: str, limit: float, d: pd.DataFrame) -> dict:
    pnl = d["pnl"]
    cum = pnl.cumsum()
    out = {"cfg": name, "limit_mw": limit, "days": len(d)}
    for k, n in (("30d", 30), ("90d", 90), ("all", None)):
        out[f"pnl_{k}"] = round(float((pnl if n is None else pnl.tail(n)).sum()))
    out["sharpe_d"] = round(float(pnl.mean() / pnl.std() * np.sqrt(365)), 2) if pnl.std() > 0 else 0.0
    out["maxdd"] = round(float((cum - cum.cummax()).min()))
    out["maxdd_90d"] = round(float((pnl.tail(90).cumsum() - pnl.tail(90).cumsum().cummax()).min()))
    out["hrs"] = int(d["traded_hours"].sum())
    out["errors"] = int((d["error"] != "").sum())
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cfg", default="v2")
    ap.add_argument("--limit-mw", type=float, default=60.0)
    ap.add_argument("--max-orders", type=int, default=10)
    ap.add_argument("--start", default="2023-07-01")
    ap.add_argument("--out", type=Path, default=Path("runs/research/v4/abl"))
    a = ap.parse_args()
    set_env(a.cfg)
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    tz = json.loads((archive / "manifest.json").read_text()).get("market_tz", "UTC")
    prices, curves = bk.load_prices(archive), load_curves(archive)
    t0 = time.time()
    cfg, fallbacks = strategy_v4.config_from_env(), []

    def decide(brief, spreads):  # = strategy_v4.decide, but counts the days the v4 path fell back to v2
        if cfg.is_v2:
            return strategy_v4.decide(brief, spreads)
        try:
            return strategy_v4.decide_with(cfg, brief, spreads)
        except Exception as exc:  # noqa: BLE001
            fallbacks.append(f"{brief['delivery_day']}: {type(exc).__name__}: {exc}")
            return strategy_v2.decide(brief, spreads)

    d = eng.run(decide, prices, curves, tz, a.limit_mw, a.max_orders, pd.Timestamp(a.start, tz="UTC"))
    a.out.mkdir(parents=True, exist_ok=True)
    tag = f"{a.cfg.replace(',', '+').replace('=', '')}_{a.limit_mw:g}_{a.max_orders}"
    d.to_csv(a.out / f"{tag}.csv", index=False)
    s = summary(a.cfg, a.limit_mw, d) | {"max_orders": a.max_orders, "fallbacks": len(fallbacks),
                                         "fallback_first": fallbacks[:3], "secs": round(time.time() - t0)}
    with open(a.out / "summary.jsonl", "a") as f:
        f.write(json.dumps(s) + "\n")
    print(json.dumps(s))


if __name__ == "__main__":
    main()
