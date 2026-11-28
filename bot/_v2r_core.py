"""v2r core: v2 plus lag-1 spread information, under the live availability mask.

At the gate for delivery day D (D−1 12:00 UTC) the released spreads reach D−1 11:00: hours 00–11 of D−1 are
known, D−1 12–23 is not. v1.recent_spreads only uses D−2 and older (shift 2). v2r adds one column:

  recent_y12   mean spread of D−1 hours 00–11 (never zero-filled)

(The audit, research/lag1_audit, found D−1 same-hour persistence adds ~nothing beyond it, and v2 already has
recent_d7/h14/h60.) The mask is applied here, not by the caller: D−1 hours ≥ 12 and day D are ignored even when
present, so the same function is leak-free on full history and on live spreads. If fewer than MIN_AM_HOURS of
D−1 00–11 are known (round-data read failed; history 2024-12-31 12–23 NaN), the value is NaN and the strategy
returns v2's book exactly.

Model: Ŝ_v2r = Ŝ_v2 + γ0 + γ1·recent_y12, γ fitted by OLS on v2's in-sample residual over the same training rows
(rows < gate). v2's fit is reused from _v2_core's cache, so only the 2-coefficient overlay is new; D̂ is v2's.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from bot import _v1_core as v1
from bot import _v2_core as core

LAG1_COLS = ("recent_y12",)
AM_HOURS = 12  # D−1 hours 0..11 are released by D's gate
MIN_AM_HOURS = 10


def lag1_features(spreads: pd.DataFrame, days: pd.Series) -> pd.DataFrame:
    """delivery_utc (24 h per requested day) + LAG1_COLS; NaN where D−1's morning is not known."""
    s = spreads.dropna(subset=["spread"]).copy()
    s["delivery_utc"] = pd.to_datetime(s["delivery_utc"], utc=True)
    s = s[s["delivery_utc"].dt.hour < AM_HOURS]
    s["d"] = s["delivery_utc"].dt.floor("D")
    g = s.groupby("d")["spread"].agg(["mean", "count"])
    want = pd.DatetimeIndex(sorted(pd.to_datetime(days, utc=True).unique()))
    prev = g.reindex(want - pd.Timedelta(days=1))
    y12 = np.where(prev["count"].fillna(0).to_numpy() >= MIN_AM_HOURS, prev["mean"].to_numpy(float), np.nan)
    hours = pd.to_timedelta(np.arange(24), unit="h")
    return pd.DataFrame({"delivery_utc": np.repeat(want, 24) + np.tile(hours, len(want)),
                         "recent_y12": np.repeat(y12, 24)})


# ---------- overlay fit (reuses _v2_core's cached v2 fit; only the lag-1 part is new) ----------

@lru_cache(maxsize=1)
def history_lag() -> np.ndarray:
    """LAG1_COLS aligned to _v2_core.training_arrays() rows (NaN where D−1's morning is missing)."""
    a = core.training_arrays()
    t = pd.DatetimeIndex(pd.to_datetime(a["t"], utc=True))
    h = core.history_frame()
    sp = pd.DataFrame({"delivery_utc": h.index, "spread": h["spread_eur_mwh"].to_numpy()})
    L = lag1_features(sp, pd.Series(t.floor("D"))).set_index("delivery_utc").reindex(t)
    return L[list(LAG1_COLS)].to_numpy(float)


@lru_cache(maxsize=8)
def fitted(cutoff_ns: int, extras: bool, lam: float) -> dict:
    """v2's model (_v2_core.fitted, shared cache) + OLS of its in-sample residual on [1, LAG1_COLS], rows < cutoff."""
    base = core.fitted(cutoff_ns, extras, lam)
    a, L = core.training_arrays(), history_lag()
    tr = (a["t"] < cutoff_ns) & np.isfinite(L).all(1)
    cols = [a["I_names"].index(n) for n in base["I_names"]]
    I = a["I"][tr][:, cols]
    s_struct = base["c"][0] + sum(base["c"][k + 1] * v1.ridge_predict(m, I) for k, m in enumerate(base["imb"]))
    s0 = v1.ridge_predict(base["final"], np.column_stack([a["F"][tr], s_struct]))
    X = np.column_stack([np.ones(tr.sum()), L[tr]])
    gamma, *_ = np.linalg.lstsq(X, a["s"][tr] - s0, rcond=None)
    return {"base": base, "gamma": gamma}


def overlay(model: dict, lag: np.ndarray) -> np.ndarray:
    """Ŝ correction per row from LAG1_COLS values (rows × len(LAG1_COLS))."""
    return model["gamma"][0] + lag @ model["gamma"][1:]
