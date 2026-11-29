"""Strategy v2: v1 features + the discovery structural spread, impact-aware sizing, limit-price ladder.

Model (bot/_v2_core.py, ridge, refit on finished rows delivered before this day's gate):
  * structural spread s_struct = c0 + Σ c_tech · ê_tech, where ê_tech predicts each technology's imbalance vs the
    DA view (DA_WEIGHTS blend of provider runs) from provider−DA gaps, DA-view levels, hour, and, when the
    forecasts/notices feeds are present, the last-run revision of the DA view and returning outages;
  * a final ridge on v1's features (provider deviations × tightness, headroom, hour, trailing spreads) + s_struct.
  MODEL="disc" uses bot/features.fit_struct_model / predict_spread (discovery) for Ŝ instead.
A second ridge predicts DA (D̂).

Book per product, side = sign(Ŝ). Our filled MW move the realised price against us by K_REAL per MW, so at a DA
clearing price p we want V(p) = (|Ŝ| − β·sgn·(p − D̂)) / (2·K_REAL) MW, capped at the limit. With n orders per side
that demand curve becomes n equal tranches of q/n, q = min(limit, |Ŝ|/(2·K_REAL)); tranche i (V_i = (i−½)·q/n) has
limit D̂ + sgn·(|Ŝ| − 2·K_REAL·V_i)/β. n = 1, β = 1 is v1's rule: one order of q at R̂ ∓ K_REAL·q.

Inputs, in order: brief['outlook'] (+ brief['_forecasts'] / brief['_notices'] feed rows for the extras), else the
day's gate_frame row from local history. Without inputs it falls back to v1 (then v0).
"""

from __future__ import annotations

from contextvars import ContextVar
from datetime import datetime
import os
from typing import Any

import numpy as np
import pandas as pd

from bot import _v1_core as v1
from bot import _v2_core as core

MODEL = os.environ.get("SF_V2_MODEL", "v2")  # "v2" | "disc"
USE_EXTRAS = os.environ.get("SF_V2_EXTRAS", "1") != "0"  # backtest switch for the no-feeds variant
LAM = 50.0
K_REAL = 0.0195  # EUR/MWh realised move per MW of our position (research/discovery.md)
BETA = float(os.environ.get("SF_V2_BETA", "1.0"))  # dE[spread]/dDA used to spread the ladder
MIN_TRANCHE_MW = 1.0
ladder_delivery: ContextVar[datetime | None] = ContextVar("ladder_delivery", default=None)


def _gate(brief: dict[str, Any]) -> pd.Timestamp:
    g = brief.get("simulated_gate_at")
    if g is not None:
        return pd.Timestamp(g).tz_convert("UTC")
    return pd.Timestamp(min(brief["products"])).tz_convert("UTC").floor("D") - pd.Timedelta(hours=12)


def day_frame(brief: dict[str, Any], spreads: pd.DataFrame) -> pd.DataFrame | None:
    """Gate-known columns for the brief's products (outlook, optional extras/runs, recent_*), or None."""
    products = [pd.Timestamp(p).tz_convert("UTC") for p in brief["products"]]
    o = v1.outlook_from_brief(brief)
    if o is not None and all(p in o.index for p in products):
        day = o.loc[products].copy()
        fc, nt = brief.get("_forecasts"), brief.get("_notices")
        if fc:
            from bot.features import gate_inputs

            X = gate_inputs(products, fc, nt or [])
            day = day.join(X[[c for c in X.columns if c not in day.columns]])
            ex = core.extras_from_feeds(products, day, fc, nt or [])
            day = day.join(ex[[c for c in ex.columns if c not in day.columns]])
    else:
        hist = core.history_frame()
        if not all(p in hist.index for p in products):
            return None
        day = hist.loc[products].copy()
    if not USE_EXTRAS:
        day = day.drop(columns=[c for c in core.EXTRA_COLS if c in day.columns])
    day.index.name = "delivery_utc"
    day = day.reset_index()
    day["delivery_utc"] = products
    rec = v1.recent_spreads(spreads if len(spreads) else v1.history_spreads(), pd.Series(products).dt.floor("D"))
    return day.drop(columns=[c for c in day.columns if c.startswith("recent_")]).merge(rec, on="delivery_utc")


def predict(brief: dict[str, Any], spreads: pd.DataFrame) -> pd.DataFrame | None:
    try:
        day = day_frame(brief, spreads)
    except (KeyError, ValueError, TypeError):  # malformed live inputs: fall back to v1
        return None
    if day is None:
        return None
    t_end = int(core.training_arrays()["t"].max()) + 1
    cutoff = min(int(_gate(brief).value), t_end)  # live days after the archive share one fit
    extras = all(c in day.columns and day[c].notna().all() for c in core.EXTRA_COLS)
    try:
        model = core.fitted(cutoff, extras, LAM)
        s_hat, d_hat = core.predict(model, day)
        if MODEL == "disc":
            s_hat = core.predict_disc(core.fitted_disc(cutoff), day)
    except (KeyError, ValueError):
        return None
    return pd.DataFrame({"delivery_utc": day["delivery_utc"], "s_hat": s_hat, "d_hat": d_hat})


def ladder(s_hat: float, d_hat: float, cap_mw: float, n: int, lo: float, hi: float) -> list[tuple[str, float, float]]:
    """(side, limit price, MW) tranches for one product."""
    if not (np.isfinite(s_hat) and np.isfinite(d_hat)) or s_hat == 0 or cap_mw <= 0:
        return []
    sgn = 1.0 if s_hat > 0 else -1.0
    q = min(cap_mw, abs(s_hat) / (2 * K_REAL))
    m = max(1, min(n, int(q // MIN_TRANCHE_MW)))
    vol = np.floor(q / m * 1000) / 1000
    if vol <= 0:
        return []
    side = "buy" if sgn > 0 else "sell"
    out = []
    for i in range(1, m + 1):
        p = d_hat + sgn * (abs(s_hat) - 2 * K_REAL * (i - 0.5) * q / m) / BETA
        out.append((side, round(float(min(hi, max(lo, p))), 2), float(vol)))
    return out


def ladder_for_product(product: datetime, s_hat: float, d_hat: float, cap_mw: float,
                       n: int, lo: float, hi: float) -> list[tuple[str, float, float]]:
    """Expose the product to the active ladder while keeping its six-argument call contract."""
    token = ladder_delivery.set(product)
    try:
        return ladder(s_hat, d_hat, cap_mw, n, lo, hi)
    finally:
        ladder_delivery.reset(token)


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    pred = predict(brief, spreads)
    if pred is None:
        from bot import strategy_v1

        return strategy_v1.decide(brief, spreads)
    lim = brief["order_constraints"]
    lo, hi = lim["price_floor_eur_mwh"], lim["price_cap_eur_mwh"]
    n = int(lim.get("max_orders_per_side_per_product") or 1)
    orders = []
    for product, r in zip(brief["products"], pred.itertuples(index=False)):
        side = "buy" if r.s_hat > 0 else "sell"
        cap = float(lim.get(f"max_{side}_mw_per_product") or 0.0)
        for sd, price, vol in ladder_for_product(product, r.s_hat, r.d_hat, cap, n, lo, hi):
            orders.append({"delivery_utc": product, "side": sd, "price_eur_mwh": price, "volume_mw": vol})
    return orders
