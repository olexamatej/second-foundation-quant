"""Null distribution for the live residual~team-flow test: the same 24-hour regression on zero-team history days.

In history there are no teams, so 'taker_buy' = demand at the 1200 cap − load DA view is pure base-curve noise and
any slope of the discovery residual on it is spurious. Prints the per-day slope quantiles.

  uv run python research/_v3_placebo.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bot import backtest as bk  # noqa: E402
from bot.features import DA_WEIGHTS  # noqa: E402


def main() -> None:
    A = bk.newest_archive(bk.DEFAULT_HISTORY)
    p = pd.concat([pd.read_parquet(f) for f in sorted(A.glob("prices_hourly/*.parquet"))])
    p["t"] = pd.to_datetime(p["delivery_utc"], utc=True)
    view = {k: sum(w * p[f"{k}_forecaster_{i + 1}"] for i, w in enumerate(ws)) for k, ws in DA_WEIGHTS.items()}
    p["model"] = (-0.80 - 0.0195 * (p.solar_mw - view["solar"]) - 0.0191 * (p.wind_mw - view["wind"])
                  + 0.0211 * (p.demand_mw - view["load"]) - 0.0100 * (p.thermal_available_mw - p.thermal_announced_mw))
    p["resid"] = p["spread_eur_mwh"] - p["model"]
    c = pd.concat([pd.read_parquet(f) for f in sorted(A.glob("day_ahead_curves/*.parquet"))])
    c["t"] = pd.to_datetime(c["delivery_utc"], utc=True)
    dmax = c[c.price_eur_mwh >= 1200].groupby("t").cumulative_demand_mw.last()
    p = p.set_index("t").join(dmax.rename("dmax"))
    p["x"] = p["dmax"] - view["load"].to_numpy()
    p = p.dropna(subset=["resid", "x"])
    print(f"history resid std {p.resid.std():.2f}, x=dmax-load_view std {p.x.std():.1f}, "
          f"pooled slope {np.polyfit(p.x, p.resid, 1)[0]:+.4f}")
    sl = p.groupby(p.index.floor("D")).apply(lambda g: np.polyfit(g.x, g.resid, 1)[0] if len(g) > 5 else np.nan)
    sl = sl.dropna()
    q = sl.quantile([0.025, 0.05, 0.25, 0.5, 0.75, 0.95, 0.975])
    print("per-day 24h slope quantiles:", q.round(4).to_dict())
    print(f"P(slope <= -0.0796) = {(sl <= -0.0796).mean():.3f}  (n days {len(sl)})")


if __name__ == "__main__":
    main()
