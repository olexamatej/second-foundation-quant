"""Gate-time nuclear returning-outage merit-order adjustment.

`v2`'s structural model collapses all thermal shortfalls through one flat slope
(`c_thermal ≈ −10.5 EUR/MWh/GW`) and one aggregate `returning_outage_mw`.
Nuclear units (`NUC`, ~1.5 GW baseload at 0–20 EUR/MWh) always clear in-merit and
average +20.8 h of post-gate outage extensions, so returning nuclear outages carry
nearly double the flat thermal spread impact.

We estimate the residual nuclear slope strictly walk-forward (`t < cutoff`) against
the denoised thermal+residual spread on training rows:

    y_clean = (spread − c_0 − c_solar·E_solar − c_wind·E_wind − c_load·E_load)
              − c_therm_eff · ê_thermal_v2

Training on `y_clean` removes solar/wind/load surprise noise from the regression.
At prediction time only the slope is applied (`adj = scale · beta_nuc · ret_NUC_gw`),
so hours with `ret_NUC == 0` receive an exact `0.0` adjustment.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd

from bot import _v1_core as v1
from bot import _v2_core as v2c
from bot import strategy_v2 as v2
from bot.features import load_category, notices_as_of

LAM = 20.0  # ridge penalty on GW^2 units
THERMAL = tuple(v2c.TARGETS).index("thermal")
NUC_PREFIX = "NUC"


def returning_nuc_gw(notices: pd.DataFrame, hours: pd.DatetimeIndex, cutoff: pd.Timestamp) -> np.ndarray:
    """GW of nuclear (`NUC*`) outages known at `cutoff` announced to end in `(cutoff, h+1h]`."""
    if notices.empty or len(hours) == 0:
        return np.zeros(len(hours), dtype=float)
    cur = notices_as_of(notices, cutoff)
    cur = cur[(cur["end_utc"] > cutoff) & cur["unit_id"].astype(str).str.startswith(NUC_PREFIX)]
    if cur.empty:
        return np.zeros(len(hours), dtype=float)
    h0 = hours.values.astype("datetime64[ns]")
    h1 = h0 + np.timedelta64(1, "h")
    out = np.zeros(len(hours), dtype=float)
    for s, e, mw in zip(cur["start_utc"].values, cur["end_utc"].values, cur["unavailable_mw"].values):
        s_ns = s.astype("datetime64[ns]")
        e_ns = e.astype("datetime64[ns]")
        out += float(mw) * ((s_ns <= h0) & (e_ns <= h1))
    return out / 1000.0


@lru_cache(maxsize=1)
def archive_nuc_series() -> pd.Series:
    """Gate-legal `returning_nuc_gw` over the archive history, indexed by `delivery_utc`."""
    archive = v2c._archive()
    hf = v2c.history_frame()
    nt = load_category(archive, "thermal_notices")
    days = hf.index.floor("D")
    chunks = []
    for d in days.unique():
        hours = hf.index[days == d]
        vals = returning_nuc_gw(nt, hours, d - pd.Timedelta(hours=12))
        chunks.append(pd.Series(vals, index=hours))
    return pd.concat(chunks).reindex(hf.index).fillna(0.0)


@lru_cache(maxsize=16)
def fitted_slope(cutoff_ns: int, extras: bool) -> float:
    """Walk-forward nuclear residual slope (EUR/MWh per GW returning) fitted on rows `< cutoff_ns`."""
    a = v2c.training_arrays()
    tr = (a["t"] < cutoff_ns) & np.isfinite(a["s"])
    if tr.sum() < 500:
        return 0.0
    base = v2c.fitted(cutoff_ns, extras, v2.LAM)
    c = base["c"]
    cols = [a["I_names"].index(n) for n in base["I_names"]]
    I_tr = a["I"][tr][:, cols]
    beta_f, _, sd_f = base["final"]
    w_struct = float(beta_f[-1] / sd_f[-1])
    c_th_eff = w_struct * float(c[THERMAL + 1])
    e_th_tr = v1.ridge_predict(base["imb"][THERMAL], I_tr)
    # Denoised thermal+residual realised spread minus v2's existing thermal contribution.
    y_clean = (a["s"][tr] - (c[0] + a["E"][tr, :3] @ c[1:4])) - c_th_eff * e_th_tr
    t_tr = pd.DatetimeIndex(pd.to_datetime(a["t"][tr], utc=True))
    x = archive_nuc_series().reindex(t_tr).to_numpy(float)
    ok = np.isfinite(x) & np.isfinite(y_clean)
    if ok.sum() < 500 or float(np.sum(x[ok] ** 2)) <= 0.0:
        return 0.0
    A = np.column_stack([np.ones(ok.sum()), x[ok]])
    reg = np.array([[0.0, 0.0], [0.0, LAM]])
    b = np.linalg.solve(A.T @ A + reg, A.T @ y_clean[ok])
    return float(b[1])


def _notices_frame(notice_rows: list[dict[str, Any]]) -> pd.DataFrame:
    if not notice_rows:
        return pd.DataFrame(columns=["event_id", "unit_id", "version", "published_utc", "start_utc", "end_utc", "unavailable_mw"])
    df = pd.DataFrame(notice_rows).copy()
    for col in ("published_utc", "start_utc", "end_utc"):
        df[col] = pd.to_datetime(df[col], utc=True)
    return df


def spread_adjustment(brief: dict[str, Any], spreads: pd.DataFrame, *, scale: float = 1.0) -> np.ndarray:
    """Additive per-product spread adjustment (EUR/MWh), aligned to `brief['products']`.

    Exact 0.0 on hours with no returning nuclear outages or when notice data is unavailable.
    """
    products = pd.DatetimeIndex(pd.to_datetime(list(brief["products"]), utc=True))
    zeros = np.zeros(len(products), dtype=float)
    if scale == 0.0 or len(products) == 0:
        return zeros
    gate = v2._gate(brief)
    cutoff = min(int(gate.value), int(v2c.training_arrays()["t"].max()) + 1)

    if "_notices" in brief:
        nt = _notices_frame(brief.get("_notices") or [])
        nuc_gw = returning_nuc_gw(nt, products, gate)
        # Match the extras branch v2 used for this brief.
        extras = bool(brief.get("_forecasts")) and v2.USE_EXTRAS
    else:
        arch = archive_nuc_series()
        if not products.isin(arch.index).all():
            return zeros
        nuc_gw = arch.reindex(products).to_numpy(float)
        extras = v2.USE_EXTRAS

    if not np.any(nuc_gw > 0.0):
        return zeros
    slope = fitted_slope(cutoff, extras)
    adj = scale * slope * nuc_gw
    return adj if np.isfinite(adj).all() else zeros


def warm() -> None:
    archive_nuc_series()
    cutoff = int(v2c.training_arrays()["t"].max()) + 1
    for extras in (True, False):
        fitted_slope(cutoff, extras)
