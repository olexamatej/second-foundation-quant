"""Strategy v2rss: v2rs (bot/strategy_v2rs.py) + a seasonal prior for the load-forecast error. NOT live; see
research/season_prior/REPORT.md (verdict HOLD: 550-day gate t ≈ 0.25–0.5, the live-replay gain is mostly two flip days).

The load providers lag the annual consumption cycle (note sf-seasonal-summer). The prior is a frozen calendar curve:

    prior(t) = c_L · Σ_{k≤K} (a_k sin(kω·doy) + b_k cos(kω·doy)),   ω = 2π/365.25,

with (a, b) from OLS of daily-mean load imbalance (actual − DA view, GW) on [1, harmonics] over the whole archive and
c_L = spread EUR/GW of load imbalance from the structural lstsq (as bot/_v2_core.fitted's c). The intercept is
dropped (v2's ridge carries the mean).

Ŝ_v2r becomes Ŝ_v2r + prior everywhere inside one v2rs.decide call, including v2rb's drift residual, so the drift
does not fight the prior. Three module attributes are swapped for the call and restored after it:
  strategy_v2r.predict   s_hat + prior
  _v2rb_core.record      records s_hat − prior (runs/live/v2rb_shat.jsonl keeps raw Ŝ_v2r: rollback stays clean)
  _v2rb_core.store       raw store + prior
SF_V2RSS_K=0 (or any exception while building the prior) returns strategy_v2rs.decide unchanged.
"""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd

from bot import _v2_core as core
from bot import _v2rb_core as core_b
from bot import strategy_v2r as v2r
from bot import strategy_v2rs as v2rs

K = int(os.environ.get("SF_V2RSS_K", "2"))
SCALE = float(os.environ.get("SF_V2RSS_SCALE", "1.0"))
W = 2 * np.pi / 365.25


def _harm(t: pd.DatetimeIndex, k: int) -> np.ndarray:
    x = W * (t.dayofyear - 1).to_numpy(float)
    return np.column_stack([f(j * x) for j in range(1, k + 1) for f in (np.sin, np.cos)])


@lru_cache(maxsize=4)
def coefficients(k: int) -> tuple[float, tuple[float, ...]]:
    """(c_L, harmonic coefficients) on the archive's finished rows."""
    a = core.training_arrays()
    E = a["E"]
    c, *_ = np.linalg.lstsq(np.column_stack([np.ones(len(E)), E]), a["s"], rcond=None)
    t = pd.DatetimeIndex(pd.to_datetime(a["t"], utc=True))
    g = pd.Series(E[:, list(core.TARGETS).index("load")], index=t).groupby(t.floor("D")).mean()
    X = np.column_stack([np.ones(len(g)), _harm(pd.DatetimeIndex(g.index), k)])
    beta, *_ = np.linalg.lstsq(X, g.to_numpy(), rcond=None)
    return float(c[1 + list(core.TARGETS).index("load")]), tuple(float(b) for b in beta[1:])


def prior(t) -> np.ndarray:
    """Seasonal Ŝ prior (EUR/MWh) per delivery hour; one value per UTC calendar day."""
    t = pd.DatetimeIndex(pd.to_datetime(pd.Series(t), utc=True))
    if K <= 0 or len(t) == 0:
        return np.zeros(len(t))
    cl, beta = coefficients(K)
    return SCALE * cl * (_harm(t.floor("D"), K) @ np.asarray(beta))


def warm() -> None:
    v2rs.warm()
    if K > 0:
        coefficients(K)


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    if K <= 0:
        return v2rs.decide(brief, spreads)
    orig = (v2r.predict, core_b.record, core_b.store)
    try:
        coefficients(K)
        o_predict, o_record, o_store = orig

        def predict(*a, **kw):
            p = o_predict(*a, **kw)
            return None if p is None else p.assign(s_hat=p["s_hat"].to_numpy(float) + prior(p["delivery_utc"]))

        def record(delivery_utc, s_hat):
            return o_record(delivery_utc, np.asarray(s_hat, float) - prior(delivery_utc))

        def store():
            s = o_store()
            return s + prior(s.index) if len(s) else s
    except Exception:
        return v2rs.decide(brief, spreads)
    v2r.predict, core_b.record, core_b.store = predict, record, store
    try:
        return v2rs.decide(brief, spreads)
    finally:
        v2r.predict, core_b.record, core_b.store = orig
