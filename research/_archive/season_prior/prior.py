"""Seasonal prior for the load-forecast error (sf-seasonal-summer): pure functions, gate-legal by construction.

The load providers lag the annual consumption cycle (dL = actual − DA view: +200..+630 MW Oct–Jan, −280..−580 MW
Feb–May, ~+100 MW Jun), r(2023, 2024) = 0.974. v2's load-imbalance ridge has no calendar feature, so this part of
dL is not in Ŝ. The prior is

    Δŝ(D, h) = c_L · Σ_k (a_k sin(kω·doy) + b_k cos(kω·doy)),   ω = 2π/365.25, doy shifted by `phase` days,

with (a, b) from OLS of daily-mean dL on [1, harmonics] over days ≤ D−2 (D−1 is not fully settled at the gate),
c_L = spread EUR per GW of load imbalance from the structural lstsq on the same rows (bot/_v2_core.fitted's c).
The intercept is dropped: v2's ridge already carries the mean dL. Fewer than MIN_DAYS fitted days → 0 (in the
2023 walk-forward the first season is unknown, so the prior is off until 2024-01).

Optional hour shape (`hourly=True`): the same harmonics × 24 hour dummies (per-hour a_k, b_k), mean-free per hour.
DA shape (`da_shape`): OLS of (DA − D̂ − v2rd bias) on hour dummies × [sin, cos] over recorded days ≤ D−2, same
MIN_DAYS rule, applied to D̂ (limits only).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

W = 2 * np.pi / 365.25
MIN_DAYS = 365


def doy(t: pd.DatetimeIndex) -> np.ndarray:
    return (t.dayofyear - 1 + t.hour / 24.0).to_numpy(float)


def harmonics(d: np.ndarray, K: int, phase: float = 0.0) -> np.ndarray:
    """rows × 2K: sin/cos(k·ω·(doy + phase)), k = 1..K."""
    x = W * (np.asarray(d, float) + phase)
    return np.column_stack([f(k * x) for k in range(1, K + 1) for f in (np.sin, np.cos)])


def fit_daily(days: pd.DatetimeIndex, y: np.ndarray, K: int, phase: float = 0.0) -> np.ndarray:
    """OLS of daily y on [1, harmonics]; returns the 2K harmonic coefficients (intercept dropped)."""
    X = np.column_stack([np.ones(len(days)), harmonics(doy(days), K, phase)])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    return beta[1:]


def fit_hourly(t: pd.DatetimeIndex, y: np.ndarray, K: int, phase: float = 0.0) -> np.ndarray:
    """Per-hour OLS of hourly y on [1, harmonics]: 24 × 2K coefficients."""
    H = harmonics(doy(t.floor("D")), K, phase)
    out = np.zeros((24, 2 * K))
    for h in range(24):
        m = t.hour == h
        X = np.column_stack([np.ones(m.sum()), H[m]])
        beta, *_ = np.linalg.lstsq(X, y[m], rcond=None)
        out[h] = beta[1:]
    return out


def apply_daily(coef: np.ndarray, t: pd.DatetimeIndex, phase: float = 0.0) -> np.ndarray:
    K = len(coef) // 2
    return harmonics(doy(t.floor("D")), K, phase) @ coef


def apply_hourly(coef: np.ndarray, t: pd.DatetimeIndex, phase: float = 0.0) -> np.ndarray:
    K = coef.shape[1] // 2
    H = harmonics(doy(t.floor("D")), K, phase)
    return np.einsum("ij,ij->i", H, coef[t.hour])


def load_prior(hist: pd.DataFrame, t: pd.DatetimeIndex, day: pd.Timestamp, c_load: float, K: int,
               phase: float = 0.0, hourly: bool = False) -> np.ndarray:
    """Δŝ (EUR/MWh) for delivery hours t of `day` from hist (delivery_utc index, e_load GW) rows of days ≤ day−2."""
    h = hist[hist.index < day - pd.Timedelta(days=1)]
    h = h[np.isfinite(h["e_load"].to_numpy())]
    days = h.index.floor("D")
    if days.nunique() < MIN_DAYS:
        return np.zeros(len(t))
    if hourly:
        return c_load * apply_hourly(fit_hourly(h.index, h["e_load"].to_numpy(), K, phase), t, phase)
    g = h["e_load"].groupby(days).mean()
    return c_load * apply_daily(fit_daily(pd.DatetimeIndex(g.index), g.to_numpy(), K, phase), t, phase)
