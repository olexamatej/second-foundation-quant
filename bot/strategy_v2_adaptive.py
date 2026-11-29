"""Adaptive walk-forward spread & DA model fixing Round 2 wrong-side hours.

Root causes identified on Round 2 (60 MW, 2025-07-31..2025-09-29):
1. Frozen 2023-2024 v2 weights while live 2025 provider accuracy inverted across all 3 techs:
   - Wind: f1 (best in 2024, 66.4% of DA_WEIGHTS) became worst; f3/f4 became best.
   - Solar: f3/f4 (best in 2024) became worst; f1 became best by 300-500 MW.
   - Load: f2 (worst in 2024) became best by 180-250 MW; f1 became worst.
2. Crowding of public lag & level signals at 60 MW (corr(our_pos, residual) = -0.72 daily):
   - recent_y12, recent_d7, v2rb drift_shift, and -wind_da became strongly anti-correlated
     with market residual (-0.44 to -0.47), wiping out positive fundamental edge.
3. Flat 7-day scalar D-hat shift misprices hourly DA curve shape; binary ladder saturation
   at |s_hat| = 2.34 EUR/MWh forces full 60 MW positions on noisy hours.

This module implements strictly gate-causal online recency-weighted ridge refitting on
recorded out-of-sample (X_gate, s_v2_oos, d_v2_oos) paired with settled spreads/DA strictly
ending by gate closure (delivery_utc + 1h <= gate). Every mechanic is gated by a boolean
flag; all flags off reproduces bot.strategy.decide identically.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from bot import _v1_core as v1
from bot import _v2_core as core
from bot import _v2r_core as core_r
from bot import strategy as live_strategy
from bot import strategy_v2 as v2
from bot import strategy_v2r as v2r
from bot import strategy_v2rb as v2rb
from bot import strategy_v2rd as v2rd
from bot import strategy_v2rs as v2rs
from bot import thermal_merit, wind_level
from bot.features import PROVIDERS, TECHS, da_blend

# Online strictly-causal buffer: delivery_utc (UTC Timestamp) -> dict of gate-known features + OOS base preds
_OBS: dict[pd.Timestamp, tuple[np.ndarray, np.ndarray, float, float]] = {}

# Feature layout constants
_N_HOURS = 24
# Base outlook features (46):
#   24 hour dummies + 1 weekend + 12 provider_vs_da + 12 provider_vs_da*tight
#   + 5 state (wind_cf, solar_cf, load_gw, margin_gw, margin2) + 1 returning_outage_gw = 55
# Plus lag features (3): recent_y12, recent_d7, recent_h14
# Plus OOS frozen v2 structural spread (1): s_v2_oos
# Total X_spread = 59 (or 56 without lags); X_da = 55 + 1 (d_v2_oos) = 56


def reset_state() -> None:
    """Clear in-memory online buffers (called at start of each harness evaluation)."""
    _OBS.clear()


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    """Plain entry point for live_bots / replay: all adaptive flags off == bot.strategy.decide."""
    return decide_adaptive(brief, spreads)


def _extract_features(
    day: pd.DataFrame,
    lag_y12: np.ndarray,
    s_v2: np.ndarray,
    d_v2: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Build strictly gate-known (X_full, X_da) matrices for one delivery day (24 rows)."""
    t = pd.to_datetime(day["delivery_utc"], utc=True)
    h = t.dt.hour.to_numpy()
    n = len(day)
    hours = np.column_stack([(h == k).astype(float) for k in range(_N_HOURS)])
    weekend = (t.dt.dayofweek >= 5).to_numpy(float)[:, None]

    blend = da_blend(day) if "solar_da" not in day.columns else day[["solar_da", "wind_da", "load_da"]]
    solar_da = blend["solar_da"].to_numpy(float)
    wind_da = blend["wind_da"].to_numpy(float)
    load_da = blend["load_da"].to_numpy(float)

    thermal = day["thermal_announced_mw"].to_numpy(float)
    rl = load_da - solar_da - wind_da
    margin = (thermal - rl) / 1000.0
    margin2 = np.clip(margin, -40.0, 40.0) ** 2 / 10.0
    tight = 1.0 / (1.0 + np.exp(np.clip((margin - 14.0) / 3.0, -30.0, 30.0)))

    solar_cap = np.maximum(day["solar_installed_mw"].to_numpy(float), 1.0)
    wind_cap = np.maximum(day["wind_installed_mw"].to_numpy(float), 1.0)
    solar_cf = solar_da / solar_cap
    wind_cf = wind_da / wind_cap
    load_gw = load_da / 1000.0
    ret_out = (
        day["returning_outage_mw"].to_numpy(float) / 1000.0
        if "returning_outage_mw" in day.columns
        else np.zeros(n, dtype=float)
    )
    ret_out = np.where(np.isfinite(ret_out), ret_out, 0.0)

    devs = []
    devs_t = []
    for tech in TECHS:
        da_col = blend[f"{tech}_da"].to_numpy(float)
        for p in PROVIDERS:
            d = (day[f"{tech}_{p}"].to_numpy(float) - da_col) / 1000.0
            d = np.where(np.isfinite(d), d, 0.0)
            devs.append(d)
            devs_t.append(d * tight)
    dev_mat = np.column_stack(devs + devs_t)  # 24 cols

    state = np.column_stack([wind_cf, solar_cf, load_gw, margin, margin2, ret_out])  # 6 cols
    core_x = np.column_stack([hours, weekend, dev_mat, state])  # 55 cols

    y12 = np.where(np.isfinite(lag_y12), lag_y12, 0.0)
    d7 = day["recent_d7"].to_numpy(float) if "recent_d7" in day.columns else np.zeros(n)
    h14 = day["recent_h14"].to_numpy(float) if "recent_h14" in day.columns else np.zeros(n)
    d7 = np.where(np.isfinite(d7), d7, 0.0)
    h14 = np.where(np.isfinite(h14), h14, 0.0)
    sv2 = np.where(np.isfinite(s_v2), s_v2, 0.0)
    dv2 = np.where(np.isfinite(d_v2), d_v2, 0.0)

    x_spread = np.column_stack([core_x, y12, d7, h14, sv2])  # 59 cols
    x_da = np.column_stack([core_x, dv2])  # 56 cols
    return x_spread, x_da


def _weighted_ridge_fit_predict(
    X_tr: np.ndarray,
    y_tr: np.ndarray,
    w: np.ndarray,
    X_te: np.ndarray,
    lam: float,
    dummy_cols: int = _N_HOURS,
) -> np.ndarray:
    """Recency-weighted ridge with unpenalized intercept + penalized standardized features.

    Weights are scaled to sum to effective sample size N_eff = (sum w)^2 / sum(w^2) so that
    `lam` has consistent regularization strength across half-lives.
    """
    w = np.asarray(w, dtype=float)
    w_sum = float(w.sum())
    w_sq = float(np.sum(w * w))
    if w_sum <= 0.0 or w_sq <= 0.0:
        return np.zeros(len(X_te), dtype=float)
    n_eff = (w_sum * w_sum) / w_sq
    wn = w * (n_eff / w_sum)  # sum(wn) == n_eff
    wn_norm = wn / n_eff

    # Weighted standardization for non-dummy columns; hour dummies kept centered with penalty
    mu = wn_norm @ X_tr
    var = wn_norm @ ((X_tr - mu) ** 2)
    sd = np.sqrt(np.maximum(var, 0.0))
    sd = np.where(sd > 1e-8, sd, 1.0)
    # Keep hour dummies at unit scale (mu=0, sd=1) so they shrink gently toward the intercept
    mu[:dummy_cols] = 0.0
    sd[:dummy_cols] = 1.0

    Z_tr = (X_tr - mu) / sd
    Z_te = (X_te - mu) / sd

    # Prepend unpenalized intercept column
    A_tr = np.column_stack([np.ones(len(Z_tr)), Z_tr])
    A_te = np.column_stack([np.ones(len(Z_te)), Z_te])

    sw = np.sqrt(wn)[:, None]
    Aw = A_tr * sw
    yw = y_tr * sw[:, 0]

    p = A_tr.shape[1]
    reg = np.full(p, lam, dtype=float)
    reg[0] = 1e-6  # unpenalized intercept
    # Hour dummies shrink more lightly than noisy interactions, or same lam scaled by 1/24
    reg[1 : 1 + dummy_cols] = lam * 0.25

    G = Aw.T @ Aw
    G[np.diag_indices(p)] += reg
    beta = np.linalg.solve(G, Aw.T @ yw)
    return A_te @ beta


def _gather_causal_training(
    spreads: pd.DataFrame,
    gate: pd.Timestamp,
    max_age_days: float = 365.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Join recorded past OOS features with gate-legal settled spreads/DA (t + 1h <= gate)."""
    if not _OBS or spreads is None or len(spreads) == 0:
        empty = np.empty((0, 0), dtype=float)
        return empty, empty, np.empty(0), np.empty(0), np.empty(0)

    cols = ["delivery_utc", "spread"] + (["da"] if "da" in spreads.columns else [])
    sp = spreads[cols].dropna(subset=["spread"]).copy()
    if sp.empty:
        empty = np.empty((0, 0), dtype=float)
        return empty, empty, np.empty(0), np.empty(0), np.empty(0)

    t = pd.to_datetime(sp["delivery_utc"], utc=True)
    min_t = gate - pd.Timedelta(days=max_age_days)
    keep = (t + pd.Timedelta(hours=1) <= gate) & (t >= min_t)
    sp = sp.loc[keep].assign(ts=t[keep]).drop_duplicates("ts", keep="last")

    xs_list, xd_list, y_sp, y_da, ages = [], [], [], [], []
    has_da = "da" in sp.columns
    gate_ns = int(gate.value)
    day_ns = float(pd.Timedelta(days=1).value)

    for row in sp.itertuples(index=False):
        ts = row.ts
        rec = _OBS.get(ts)
        if rec is None:
            continue
        x_sp, x_da, _sv2, _dv2 = rec
        xs_list.append(x_sp)
        xd_list.append(x_da)
        y_sp.append(float(row.spread))
        y_da.append(float(row.da) if has_da and np.isfinite(row.da) else np.nan)
        ages.append(max(0.0, (gate_ns - int(ts.value)) / day_ns))

    if not xs_list:
        empty = np.empty((0, 0), dtype=float)
        return empty, empty, np.empty(0), np.empty(0), np.empty(0)

    return (
        np.vstack(xs_list),
        np.vstack(xd_list),
        np.asarray(y_sp, dtype=float),
        np.asarray(y_da, dtype=float),
        np.asarray(ages, dtype=float),
    )


def _soft_ladder(
    s_hat: float,
    d_hat: float,
    cap_mw: float,
    n: int,
    lo: float,
    hi: float,
    *,
    k_size: float,
    min_edge: float,
    off: float,
    frac: float,
) -> list[tuple[str, float, float]]:
    """Split ladder with configurable sizing slope k_size, min_edge deadzone, and aggression off."""
    if not (np.isfinite(s_hat) and np.isfinite(d_hat)) or cap_mw <= 0 or abs(s_hat) < min_edge:
        return []
    q = min(cap_mw, abs(s_hat) / (2.0 * k_size))
    if q < v2.MIN_TRANCHE_MW:
        return []
    if n < 2 or off == 0.0 or frac <= 0.0:
        return v2rs._tranches(s_hat, d_hat, q, n, lo, hi, 0.0)
    na = min(n, max(1, round(n * frac)))
    out = v2rs._tranches(s_hat, d_hat, q * frac, na, lo, hi, off)
    if na < n and frac < 1.0:
        out += v2rs._tranches(s_hat, d_hat, q * (1.0 - frac), n - na, lo, hi, 0.0)
    return out


def decide_adaptive(
    brief: dict[str, Any],
    spreads: pd.DataFrame,
    *,
    drop_wind_level: bool = False,
    online_spread: bool = False,
    online_no_lags: bool = False,
    online_pure_outlook: bool = False,
    online_fast_hl: bool = False,
    online_residual: bool = False,
    online_dhat: bool = False,
    no_drift_shift: bool = False,
    soft_sizing: bool = False,
    no_agg_shift: bool = False,
    hl_days: float = 45.0,
    lam: float = 300.0,
    min_obs_days: int = 30,
    k_size: float = 0.08,
    min_edge: float = 2.0,
) -> list[dict[str, Any]]:
    """Parameterized adaptive version of bot/strategy.py; all flags False == exact bot.strategy.decide."""
    any_flag = (
        drop_wind_level
        or online_spread
        or online_no_lags
        or online_pure_outlook
        or online_fast_hl
        or online_residual
        or online_dhat
        or no_drift_shift
        or soft_sizing
        or no_agg_shift
    )
    if not any_flag:
        return live_strategy.decide(brief, spreads)

    from bot import _v2rb_core

    gate = v2._gate(brief)
    if (not v2rd._DHAT and not _v2rb_core._live) or (_OBS and gate <= min(_OBS)):
        _OBS.clear()
    if not v2rd._loaded:
        v2rd.load()

    day = v2.day_frame(brief, spreads)
    if day is None:
        return live_strategy.decide(brief, spreads)

    # Use v2r when D-1 morning is available; seamlessly fall back to v2 when D-1 morning is masked.
    pred = v2r.predict(brief, spreads, physical_solar=v2rb.SOLAR)
    has_v2r = pred is not None
    if pred is None:
        p2 = v2.predict(brief, spreads)
        if p2 is None:
            return live_strategy.decide(brief, spreads)
        pred = p2.assign(s_v2=p2["s_hat"])

    # Keep v2rb & v2rd internal stores updated consistently
    drift_s = v2rb.drift_shift(brief, spreads, pred) if has_v2r else None
    if v2rb.K == 0.0:
        return v2rd.decide(brief, spreads)
    b_da, n_da = v2rd.bias(spreads, gate, v2rd._DHAT)
    v2rd.remember(pred, gate)
    if n_da < v2rd.MIN_HOURS or not np.isfinite(b_da) or abs(b_da) > v2rd.MAX_ABS_BIAS:
        b_da = 0.0

    # Compute base spread & d_hat (matching bot/strategy.py with drop_wind_level / no_drift_shift)
    s_base = pred["s_hat"].to_numpy(float).copy()
    if has_v2r and not no_drift_shift:
        s_base = s_base + (drift_s or 0.0)
    if has_v2r and v2rb.SOLAR and "solar_adjustment" in pred.columns:
        s_base = s_base + pred["solar_adjustment"].to_numpy(float)

    use_wind = (not drop_wind_level) and live_strategy._wind_active
    use_thermal = live_strategy._thermal_active
    if has_v2r and use_wind:
        try:
            s_base = s_base + wind_level.spread_adjustment(brief, spreads)
        except (KeyError, TypeError, ValueError, np.linalg.LinAlgError):
            pass
    if has_v2r and use_thermal:
        try:
            s_base = s_base + thermal_merit.spread_adjustment(brief, spreads)
        except (KeyError, TypeError, ValueError, np.linalg.LinAlgError):
            pass

    d_base = pred["d_hat"].to_numpy(float) + b_da

    # Extract strictly gate-known features for today
    sp_src = spreads if len(spreads) else v1.history_spreads()
    lag_df = core_r.lag1_features(sp_src, day["delivery_utc"].dt.floor("D"))
    lag_y12 = day[["delivery_utc"]].merge(lag_df, on="delivery_utc", how="left")["recent_y12"].to_numpy(float)
    s_v2 = pred["s_v2"].to_numpy(float)
    d_v2 = pred["d_hat"].to_numpy(float)
    X_sp_today, X_da_today = _extract_features(day, lag_y12, s_v2, d_v2)

    need_online = online_spread or online_no_lags or online_pure_outlook or online_residual or online_dhat
    s_final = s_base.copy()
    d_final = d_base.copy()

    if need_online:
        eff_hl = 21.0 if online_fast_hl else hl_days
        X_sp_tr, X_da_tr, y_sp_tr, y_da_tr, ages = _gather_causal_training(
            spreads, gate, max_age_days=max(180.0, eff_hl * 8.0)
        )
        min_h = min_obs_days * 24
        if len(y_sp_tr) >= min_h:
            w = 0.5 ** (ages / eff_hl)
            ramp = float(np.clip((len(y_sp_tr) - min_h) / max(1.0, float(min_h)), 0.0, 1.0))
            alpha = 0.5 + 0.5 * ramp

            if online_spread or online_no_lags or online_pure_outlook or online_residual:
                if online_pure_outlook:
                    # Pure gate-known outlook features (cols 0..54): no lags, no frozen s_v2
                    keep_cols = list(range(55))
                    Xtr_use = X_sp_tr[:, keep_cols]
                    Xte_use = X_sp_today[:, keep_cols]
                elif online_no_lags:
                    # Drop recent_y12 (55), recent_d7 (56), recent_h14 (57); keep 0..54 + s_v2 (58)
                    keep_cols = list(range(55)) + [58]
                    Xtr_use = X_sp_tr[:, keep_cols]
                    Xte_use = X_sp_today[:, keep_cols]
                else:
                    Xtr_use = X_sp_tr
                    Xte_use = X_sp_today

                if online_residual:
                    s_v2_tr = X_sp_tr[:, 58]
                    r_tr = y_sp_tr - s_v2_tr
                    feat_cols = list(range(55)) if (online_no_lags or online_pure_outlook) else list(range(58))
                    r_hat = _weighted_ridge_fit_predict(
                        X_sp_tr[:, feat_cols], r_tr, w, X_sp_today[:, feat_cols], lam=lam
                    )
                    s_online = s_v2 + r_hat
                else:
                    s_online = _weighted_ridge_fit_predict(Xtr_use, y_sp_tr, w, Xte_use, lam=lam)

                if use_thermal:
                    try:
                        s_online = s_online + thermal_merit.spread_adjustment(brief, spreads)
                    except (KeyError, TypeError, ValueError, np.linalg.LinAlgError):
                        pass

                if np.isfinite(s_online).all():
                    s_final = (1.0 - alpha) * s_base + alpha * s_online

            if online_dhat:
                ok_da = np.isfinite(y_da_tr)
                if ok_da.sum() >= min_h:
                    d_online = _weighted_ridge_fit_predict(
                        X_da_tr[ok_da], y_da_tr[ok_da], w[ok_da], X_da_today, lam=lam * 0.5
                    )
                    if np.isfinite(d_online).all():
                        d_final = (1.0 - alpha) * d_base + alpha * d_online

    # Record today's gate-known features AFTER predicting (strictly causal for future days > D)
    for ts, xsp, xda, sv, dv in zip(
        pd.to_datetime(day["delivery_utc"], utc=True), X_sp_today, X_da_today, s_v2, d_v2
    ):
        _OBS[ts] = (xsp, xda, float(sv), float(dv))

    # Prune very old entries from _OBS to keep memory bounded
    cutoff_prune = gate - pd.Timedelta(days=400)
    if len(_OBS) > 10500:
        for old_t in [k for k in _OBS if k < cutoff_prune]:
            del _OBS[old_t]

    # Build order book
    lim = brief["order_constraints"]
    lo, hi = float(lim["price_floor_eur_mwh"]), float(lim["price_cap_eur_mwh"])
    n_ord = int(lim.get("max_orders_per_side_per_product") or 1)
    off_use = 0.0 if no_agg_shift else v2rs.OFF
    frac_use = v2rs.FRAC
    ks_use = k_size if soft_sizing else v2.K_REAL
    me_use = min_edge if soft_sizing else 0.0

    orders: list[dict[str, Any]] = []
    for product, sh, dh in zip(brief["products"], s_final, d_final):
        side = "buy" if sh > 0 else "sell"
        cap = float(lim.get(f"max_{side}_mw_per_product") or 0.0)
        if soft_sizing or no_agg_shift:
            tranches = _soft_ladder(
                float(sh), float(dh), cap, n_ord, lo, hi,
                k_size=ks_use, min_edge=me_use, off=off_use, frac=frac_use,
            )
        else:
            tranches = v2rs.ladder(float(sh), float(dh), cap, n_ord, lo, hi)
        for sd, price, vol in tranches:
            orders.append({"delivery_utc": product, "side": sd, "price_eur_mwh": price, "volume_mw": vol})
    return orders
