"""v3 core: v2 (bot/_v2_core.py) + calendar structure the simulator has but v2 only sees as one `weekend` dummy.

Diag B: the 06–08 UTC buy bias exists on weekdays only; weekends have their own shape (evening 15–18 UTC positive
in 2024) and Monday averages −4.9 EUR vs ~−1 on other days. The simulator has no holidays, so no holiday flag.

Added columns (deterministic from delivery_utc, so identical live and in backtest, no feeds needed):
  * CAL_FINAL ("we_h"): weekend × hour dummies (24) + day-of-week dummies Mon/Fri/Sat/Sun → final spread ridge
    and DA ridge;
  * CAL_IMB: the same block also enters the per-technology imbalance ridges (load shape differs on weekends).
Everything else (training rows, ridge, λ, walk-forward cutoff) is v2's, reused from _v2_core's caches.
"""

from __future__ import annotations

import os
from functools import lru_cache

import numpy as np
import pandas as pd

from bot import _v1_core as v1
from bot import _v2_core as core

CAL = os.environ.get("SF_V3_CAL", "full")  # "full" | "morning3" (weekday × 06/07/08) | "morning1" (one dummy)
CAL_FINAL = os.environ.get("SF_V3_CAL_FINAL", "1") != "0"
CAL_IMB = CAL == "full" and os.environ.get("SF_V3_CAL_IMB", "1") != "0"
CAL_DA = CAL == "full"
DOWS = (0, 4, 5, 6)  # Mon, Fri, Sat, Sun (Tue–Thu the base)
MORNING = (6, 7, 8)  # UTC hours of the weekday-only buy bias (Diag B)


def calendar(t: pd.Series | np.ndarray) -> pd.DataFrame:
    """Weekend × hour and selected day-of-week dummies for UTC delivery starts."""
    t = pd.to_datetime(pd.Series(np.asarray(t)), utc=True)
    h = t.dt.hour.to_numpy()
    dow = t.dt.day_of_week.to_numpy()
    we = dow >= 5
    if CAL == "morning1":
        return pd.DataFrame({"wd_morning": (~we & np.isin(h, MORNING)).astype(float)})
    if CAL == "morning3":
        return pd.DataFrame({f"wd_h{k}": (~we & (h == k)).astype(float) for k in MORNING})
    out = {f"we_h{k}": (we & (h == k)).astype(float) for k in range(24)}
    out |= {f"dow{d}": (dow == d).astype(float) for d in DOWS}
    return pd.DataFrame(out)


@lru_cache(maxsize=1)
def training_calendar() -> np.ndarray:
    return calendar(core.training_arrays()["t"]).to_numpy()


@lru_cache(maxsize=8)
def fitted(cutoff_ns: int, extras: bool, lam: float) -> dict:
    """As _v2_core.fitted, with the calendar block added to the imbalance and/or final/DA ridges."""
    a = core.training_arrays()
    C = training_calendar()
    tr = a["t"] < cutoff_ns
    cols = [i for i, n in enumerate(a["I_names"]) if extras or n not in core.EXTRA_COLS]
    I, E, F, Ct = a["I"][tr][:, cols], a["E"][tr], a["F"][tr], C[tr]
    if CAL_IMB:
        I = np.column_stack([I, Ct])
    Fs = np.column_stack([F, Ct]) if CAL_FINAL else F
    imb = [v1.ridge_fit(I, E[:, k], lam) for k in range(E.shape[1])]
    c, *_ = np.linalg.lstsq(np.column_stack([np.ones(len(E)), E]), a["s"][tr], rcond=None)
    s_struct = c[0] + sum(c[k + 1] * v1.ridge_predict(m, I) for k, m in enumerate(imb))
    final = v1.ridge_fit(np.column_stack([Fs, s_struct]), a["s"][tr], lam)
    da = v1.ridge_fit(np.column_stack([F, Ct]) if CAL_DA else F, a["d"][tr], lam)
    return {"imb": imb, "c": c, "final": final, "da": da, "F_names": a["F_names"],
            "I_names": [a["I_names"][i] for i in cols], "cal_imb": CAL_IMB, "cal_final": CAL_FINAL, "cal_da": CAL_DA}


def predict(model: dict, day: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """(s_hat, d_hat) per row of a day frame, as _v2_core.predict plus the calendar block."""
    I = core.imbalance_features(core.with_da_view(day), [c for c in core.EXTRA_COLS if c in model["I_names"]])
    I = I.reindex(columns=model["I_names"]).to_numpy()
    F = v1.features(day, v1.providers(day.columns)).reindex(columns=model["F_names"]).to_numpy()
    C = calendar(day["delivery_utc"]).to_numpy()
    if model["cal_imb"]:
        I = np.column_stack([I, C])
    Fs = np.column_stack([F, C]) if model["cal_final"] else F
    Fd = np.column_stack([F, C]) if model["cal_da"] else F
    if not (np.isfinite(I).all() and np.isfinite(Fs).all() and np.isfinite(Fd).all()):
        raise ValueError("v3 features incomplete")
    s_struct = model["c"][0] + sum(model["c"][k + 1] * v1.ridge_predict(m, I) for k, m in enumerate(model["imb"]))
    return v1.ridge_predict(model["final"], np.column_stack([Fs, s_struct])), v1.ridge_predict(model["da"], Fd)
