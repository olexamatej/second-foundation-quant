"""Strategy v1: predict each hour's spread (realised − DA) from gate-time information and trade it with a
protective limit price.

Model (bot/_v1_core.py, ridge, refit on all rows with delivery before this day's gate):
  * provider forecast deviations from the provider mean (solar, wind, load), alone and × system tightness:
    the market clears on roughly the provider blend, so 'which provider is right' moves the realised price;
  * thermal headroom (announced thermal − forecast residual load), its square, capacity factors;
  * hour-of-day dummies, weekend flag;
  * trailing realised spreads (same hour 14 d / 60 d, all hours 7 d), from days ≤ D−2 only.
A second ridge predicts the DA price; R̂ = DÂ + Ŝ.

Book: one order per hour, side = sign(Ŝ). Our filled MW are a system imbalance that moves the realised
price against us by K_REAL per MW (research/discovery.md), so PnL ≈ v·(|Ŝ| − K_REAL·v), maximal at
  v = min(limit, |Ŝ| / (2·K_REAL)),
  buy  at R̂ − K_REAL·v − MARGIN  (fills only if DA leaves the impact-adjusted edge on our side)
  sell at R̂ + K_REAL·v + MARGIN
Walk-forward on 2023-07..2024-12 with re-cleared DA curves (our impact included): see bot/_v1_backtest.py.

Inputs: brief['outlook'] if it carries the provider columns, otherwise the delivery day's rows from local
data/history outlook_hourly. If neither is available it falls back to v0 (bot/strategy.py) logic.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from bot import _v1_core as core

LAM = 50.0  # ridge penalty on standardised features
MARGIN = 0.0  # extra EUR/MWh beyond our own impact (0/2/5 within noise in the walk-forward)
K_REAL = 0.0195  # EUR/MWh realised move per MW of our position


def _gate(brief: dict[str, Any]) -> pd.Timestamp:
    g = brief.get("simulated_gate_at")
    if g is not None:
        return pd.Timestamp(g).tz_convert("UTC")
    return pd.Timestamp(min(brief["products"])).tz_convert("UTC").floor("D") - pd.Timedelta(hours=12)


def _outlook(brief: dict[str, Any], products: list[pd.Timestamp]) -> pd.DataFrame | None:
    o = core.outlook_from_brief(brief)
    if o is None:
        hist = core.history_outlook()
        if not all(p in hist.index for p in products):
            return None
        o = hist
    if not all(p in o.index for p in products):
        return None
    return o.loc[products]


def predict(brief: dict[str, Any], spreads: pd.DataFrame) -> pd.DataFrame | None:
    """Per product: s_hat (spread), d_hat (DA), r_hat (realised). None when inputs are missing."""
    products = [pd.Timestamp(p).tz_convert("UTC") for p in brief["products"]]
    o = _outlook(brief, products)
    if o is None:
        return None
    df = o.reset_index().rename(columns={"index": "delivery_utc"})
    df["delivery_utc"] = products
    rec = core.recent_spreads(spreads if len(spreads) else core.history_spreads(),
                              pd.Series(products).dt.floor("D"))
    df = df.merge(rec, on="delivery_utc", how="left").fillna({c: 0.0 for c in rec.columns if c != "delivery_utc"})
    gate = _gate(brief)
    ms, md, names = core.fitted(int(gate.value), LAM)
    F = core.features(df, core.providers(df.columns)).reindex(columns=names)
    if F.isna().any().any():
        return None
    X = F.to_numpy()
    s_hat, d_hat = core.ridge_predict(ms, X), core.ridge_predict(md, X)
    return pd.DataFrame({"delivery_utc": products, "s_hat": s_hat, "d_hat": d_hat, "r_hat": d_hat + s_hat})


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    pred = predict(brief, spreads)
    if pred is None:
        from bot import strategy as v0  # last resort: v0's hourly-mean rule

        return v0.decide(brief, spreads) if v0.decide is not decide else []
    lim = brief["order_constraints"]
    lo, hi = lim["price_floor_eur_mwh"], lim["price_cap_eur_mwh"]
    orders = []
    for product, r in zip(brief["products"], pred.itertuples(index=False)):
        if not np.isfinite(r.s_hat) or r.s_hat == 0:
            continue
        side = "buy" if r.s_hat > 0 else "sell"
        vol = round(min(float(lim.get(f"max_{side}_mw_per_product") or 0.0), abs(r.s_hat) / (2 * K_REAL)), 3)
        adj = K_REAL * vol + MARGIN
        price = r.r_hat - adj if side == "buy" else r.r_hat + adj
        if vol > 0:
            orders.append({"delivery_utc": product, "side": side,
                           "price_eur_mwh": round(float(min(hi, max(lo, price))), 2), "volume_mw": vol})
    return orders
