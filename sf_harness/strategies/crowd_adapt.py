"""Candidate strategy suite for Phase 2 (60 MW / 180 MW) crowd-impact regime.

Base reproduction: with all flags at defaults, produces orders identical to the
current live strategy (`strategy_v2rs` with `thermal=True, wind=False`).

Flags (one mechanic = one flag, in `DEFAULTS`):
- `passive_ladder` (bool, default False):
    Drop the `v2rs` +20 EUR/MWh aggressive split (`FRAC=0.5, OFF=20`), using
    the clean `v2rb` passive ladder.
- `crowd_cost` (float, default 0.0):
    Soft-threshold (shrink toward zero) `|s_hat|` by `crowd_cost` EUR/MWh inside
    the ladder (`|s_eff| = max(0, |s_hat| - crowd_cost)`), leaving `v2rb` drift
    telemetry untouched.
- `crowd_k_mult` (float, default 1.0):
    Multiply `v2.K_REAL` (0.0195) by `crowd_k_mult` for sizing and ladder
    spacing (`q = min(cap, |s_hat| / (2 * K_eff))`).
- `night_damp` (float, default 1.0):
    Scale `s_hat` during UTC hours `00-05` by `night_damp` (e.g. 0.5 or 0.0).
- `no_lag1` (bool, default False):
    Disable `_v2r_core.overlay` (D-1 lag-1 spread overlay).
- `agg_off` (float, default 20.0):
    Override `v2rs.OFF` (aggressive price shift in EUR/MWh; e.g. 8.0 or 10.0).
- `agg_frac` (float, default 0.5):
    Override `v2rs.FRAC` (aggressive share of `q`; e.g. 0.0 = passive, 0.25, 1.0).
- `seasonal_k` (int, default 0):
    Add the frozen calendar harmonic load prior from `strategy_v2rss` (`K=2`).
"""

from __future__ import annotations

from contextlib import ExitStack
from copy import deepcopy
from typing import Any
from unittest.mock import patch

import numpy as np
import pandas as pd

from bot import _v2r_core, _v2rb_core, strategy_v2, strategy_v2rb, strategy_v2rd, strategy_v2rs
from bot.run import clip


def _tranches_k(
    s: float, d: float, q: float, n: int, lo: float, hi: float, off: float, k_eff: float
) -> list[tuple[str, float, float]]:
    if q <= 0 or n < 1:
        return []
    sgn = 1.0 if s > 0 else -1.0
    m = max(1, min(n, int(q // strategy_v2.MIN_TRANCHE_MW)))
    vol = np.floor(q / m * 1000) / 1000
    if vol <= 0:
        return []
    side = "buy" if sgn > 0 else "sell"
    out = []
    for i in range(1, m + 1):
        p = d + sgn * (abs(s) - 2 * k_eff * (i - 0.5) * q / m + off) / strategy_v2.BETA
        out.append((side, round(float(min(hi, max(lo, p))), 2), float(vol)))
    return out


def _make_ladder(
    *,
    passive_ladder: bool,
    crowd_cost: float,
    crowd_k_mult: float,
    agg_off: float,
    agg_frac: float,
    weak_s: float = 0.0,
    weak_off: float = 10.0,
):
    """Build a drop-in replacement for `strategy_v2.ladder(s_hat, d_hat, cap_mw, n, lo, hi)`."""

    def custom_ladder(
        s_hat: float, d_hat: float, cap_mw: float, n: int, lo: float, hi: float
    ) -> list[tuple[str, float, float]]:
        if not (np.isfinite(s_hat) and np.isfinite(d_hat)) or s_hat == 0 or cap_mw <= 0:
            return []
        s_eff = float(s_hat)
        if crowd_cost > 0.0:
            mag = abs(s_eff) - crowd_cost
            if mag <= 0.0:
                return []
            s_eff = float(np.sign(s_eff)) * mag
        k_eff = strategy_v2.K_REAL * crowd_k_mult
        q = min(cap_mw, abs(s_eff) / (2 * k_eff))
        if passive_ladder or n < 2 or agg_off == 0.0 or agg_frac <= 0.0 or strategy_v2.BETA != 1.0:
            return _tranches_k(s_eff, d_hat, q, n, lo, hi, 0.0, k_eff)
        na = min(n, max(1, round(n * agg_frac)))
        off = weak_off if (weak_s > 0.0 and abs(s_eff) < weak_s) else agg_off
        out = _tranches_k(s_eff, d_hat, q * agg_frac, na, lo, hi, off, k_eff)
        if na < n and agg_frac < 1.0:
            out += _tranches_k(s_eff, d_hat, q * (1.0 - agg_frac), n - na, lo, hi, 0.0, k_eff)
        return out

    return custom_ladder


def decide_with_params(
    brief: dict[str, Any], spreads: pd.DataFrame, params: dict[str, Any]
) -> list[dict[str, Any]]:
    passive_ladder = bool(params.get("passive_ladder", False))
    crowd_cost = float(params.get("crowd_cost", 0.0))
    crowd_k_mult = float(params.get("crowd_k_mult", 1.0))
    night_damp = float(params.get("night_damp", 1.0))
    no_lag1 = bool(params.get("no_lag1", False))
    agg_off = float(params.get("agg_off", strategy_v2rs.OFF))
    agg_frac = float(params.get("agg_frac", strategy_v2rs.FRAC))
    weak_s = float(params.get("weak_s", 0.0))
    weak_off = float(params.get("weak_off", 10.0))
    seasonal_k = int(params.get("seasonal_k", 0))
    thermal = bool(params.get("thermal", True))
    wind = bool(params.get("wind", False))

    custom_ladder = _make_ladder(
        passive_ladder=passive_ladder,
        crowd_cost=crowd_cost,
        crowd_k_mult=crowd_k_mult,
        agg_off=agg_off,
        agg_frac=agg_frac,
        weak_s=weak_s,
        weak_off=weak_off,
    )

    patches = [patch.object(strategy_v2, "ladder", custom_ladder)]

    if no_lag1:
        def zero_overlay(model, lag):
            return np.zeros(len(lag), dtype=float)
        patches.append(patch.object(_v2r_core, "overlay", zero_overlay))

    if seasonal_k > 0:
        from bot import strategy_v2r as v2r
        from bot import strategy_v2rss as v2rss

        orig_predict = v2r.predict
        orig_record = _v2rb_core.record
        orig_store = _v2rb_core.store
        cl, beta = v2rss.coefficients(seasonal_k)

        def _prior(t):
            idx = pd.DatetimeIndex(pd.to_datetime(pd.Series(t), utc=True))
            if len(idx) == 0:
                return np.zeros(0)
            return cl * (v2rss._harm(idx.floor("D"), seasonal_k) @ np.asarray(beta))

        def s_predict(*a, **kw):
            p = orig_predict(*a, **kw)
            return None if p is None else p.assign(s_hat=p["s_hat"].to_numpy(float) + _prior(p["delivery_utc"]))

        def s_record(delivery_utc, s_hat):
            return orig_record(delivery_utc, np.asarray(s_hat, float) - _prior(delivery_utc))

        def s_store():
            s = orig_store()
            return s + _prior(s.index) if len(s) else s

        patches.append(patch.object(v2r, "predict", s_predict))
        patches.append(patch.object(_v2rb_core, "record", s_record))
        patches.append(patch.object(_v2rb_core, "store", s_store))

    with ExitStack() as stack:
        for p in patches:
            stack.enter_context(p)
        orders = strategy_v2rb.decide(brief, spreads, wind=wind, thermal=thermal)
    if night_damp == 0.0:
        orders = [
            o for o in orders
            if not (0 <= pd.Timestamp(o["delivery_utc"]).tz_convert("UTC").hour <= 5)
        ]
    elif night_damp != 1.0:
        # Scale volume on night orders as a clean post-book proxy when 0 < night_damp < 1
        out = []
        for o in orders:
            hr = pd.Timestamp(o["delivery_utc"]).tz_convert("UTC").hour
            if 0 <= hr <= 5:
                vol = round(float(o["volume_mw"]) * night_damp, 3)
                if vol >= strategy_v2.MIN_TRANCHE_MW:
                    o = {**o, "volume_mw": vol}
                    out.append(o)
            else:
                out.append(o)
        orders = out
    return orders


class CrowdAdaptStrategy:
    name = "crowd_adapt_v2rs"
    DEFAULTS = {
        "passive_ladder": False,
        "crowd_cost": 0.0,
        "crowd_k_mult": 1.0,
        "night_damp": 1.0,
        "no_lag1": False,
        "agg_off": 20.0,
        "agg_frac": 0.5,
        "weak_s": 0.0,
        "weak_off": 10.0,
        "seasonal_k": 0,
        "thermal": True,
        "wind": False,
    }

    def fit_predict(self, split, params):
        cfg = {**self.DEFAULTS, **(params or {})}
        frame = split.test_df
        blocks = list(frame["gate"].iloc[::24])
        slots = 2 * max(g.brief["order_constraints"].get("max_orders_per_side_per_product") or 1 for g in blocks)
        actions = np.zeros((len(frame), slots, 3))
        strategy_v2rd._DHAT.clear()
        strategy_v2rd._loaded = False
        _v2rb_core._live.clear()
        empty_seed = pd.Series(dtype=float, index=pd.DatetimeIndex([], tz="UTC"))
        with (
            patch.object(strategy_v2rd, "dhat_file", return_value=None),
            patch.object(_v2rb_core, "_seed", return_value=empty_seed),
            patch.object(_v2rb_core, "live_file", return_value=None, create=True),
        ):
            for gate in split.train_df["gate"]:
                decide_with_params(deepcopy(gate.brief), gate.spreads.copy(), cfg)
            for day, gate in enumerate(blocks):
                brief = deepcopy(gate.brief)
                products = {hour: day * 24 + index for index, hour in enumerate(brief["products"])}
                orders = clip(
                    decide_with_params(brief, gate.spreads.copy(), cfg),
                    brief["order_constraints"],
                    set(products),
                )
                used: dict[int, int] = {}
                for order in orders:
                    row = products[order.delivery_utc]
                    slot = used.get(row, 0)
                    actions[row, slot] = (1 if order.side == "buy" else -1, order.price_eur_mwh, order.volume_mw)
                    used[row] = slot + 1
        return actions


strategy = CrowdAdaptStrategy()
