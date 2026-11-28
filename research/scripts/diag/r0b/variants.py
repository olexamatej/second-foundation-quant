import numpy as np, pandas as pd
from bot import strategy_v0 as v0
def _day(brief): return pd.Timestamp(brief["products"][0]).tz_convert("UTC")
def wkday_only(brief, spreads):
    return [] if _day(brief).dayofweek >= 5 else v0.decide(brief, spreads)
def same_class(brief, spreads):
    """Signal from days of the same class (Mon-Fri vs Sat-Sun) only; lookback 60 class-days ~ calendar."""
    wk = _day(brief).dayofweek >= 5
    s = spreads[(spreads["delivery_utc"].dt.dayofweek >= 5) == wk]
    lb = 60 if not wk else 150  # weekend sample is ~2/7 as dense
    orig = v0.LOOKBACK_DAYS
    tz = brief["market_timezone"]; lim = brief["order_constraints"]
    sig = v0.hourly_signal(s, tz, lb)
    out = []
    for p in brief["products"]:
        h = pd.Timestamp(p).tz_convert(tz).hour
        if h not in sig.index or not np.isfinite(sig.at[h, "t"]) or abs(sig.at[h, "t"]) < v0.T_MIN: continue
        side = "buy" if sig.at[h, "mean"] > 0 else "sell"
        out.append({"delivery_utc": p, "side": side, "price_eur_mwh": lim["price_cap_eur_mwh"] if side=="buy" else lim["price_floor_eur_mwh"], "volume_mw": float(lim[f"max_{side}_mw_per_product"])})
    return out
