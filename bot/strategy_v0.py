"""Strategy v0: trade the sign of the recent mean spread per local hour, only where it is significant.

Swap the logic here while the bot runs: `bot/run.py` re-imports this file when it changes.
`decide` gets the brief and a DataFrame of known spreads (columns: delivery_utc [aware UTC], spread)
and returns orders as dicts {delivery_utc, side, price_eur_mwh, volume_mw}.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

LOOKBACK_DAYS = 60
T_MIN = 3.0  # |t| needed to trade an hour (≈ Bonferroni over 24 hours; 2.0 trades noise)
VOLUME_SHARE = 1.0  # share of the per-product side limit
MAX_MW = 20.0  # price-taker size cap: v0 is only a fallback, never take 60/180 MW at cap/floor price


def hourly_signal(spreads: pd.DataFrame, tz: str, lookback_days: int = LOOKBACK_DAYS) -> pd.DataFrame:
    """Mean spread, t-stat and count per local hour over the last `lookback_days` of known spreads."""
    s = spreads.dropna(subset=["spread"])
    if s.empty:
        return pd.DataFrame(columns=["mean", "t", "n"])
    s = s[s["delivery_utc"] >= s["delivery_utc"].max() - pd.Timedelta(days=lookback_days)]
    hour = s["delivery_utc"].dt.tz_convert(tz).dt.hour
    g = s.groupby(hour)["spread"]
    out = pd.DataFrame({"mean": g.mean(), "sd": g.std(ddof=1), "n": g.count()})
    out["t"] = out["mean"] / (out["sd"] / np.sqrt(out["n"])).replace(0, np.nan)
    return out


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    tz = brief["market_timezone"]
    lim = brief["order_constraints"]
    sig = hourly_signal(spreads, tz)
    orders = []
    for product in brief["products"]:
        h = pd.Timestamp(product).tz_convert(tz).hour
        if h not in sig.index or not np.isfinite(sig.at[h, "t"]) or abs(sig.at[h, "t"]) < T_MIN:
            continue
        side = "buy" if sig.at[h, "mean"] > 0 else "sell"
        cap = lim.get(f"max_{side}_mw_per_product") or 0.0
        # Price taker: buy at the cap, sell at the floor, so the order always clears at the DA price.
        price = lim["price_cap_eur_mwh"] if side == "buy" else lim["price_floor_eur_mwh"]
        vol = round(min(VOLUME_SHARE * float(cap), MAX_MW), 3)
        if vol > 0:
            orders.append({"delivery_utc": product, "side": side, "price_eur_mwh": price, "volume_mw": vol})
    return orders
