"""Load-only calendar correction: day-type offset on the predicted load imbalance, behind one flag.

The live selector (bot.strategy) is untouched. During fit_predict, `thermal_merit.spread_adjustment` (the additive
Ŝ hook that strategy_v2rb calls) is wrapped so it also returns c_load · Δe_load per product (EUR/MWh):

  r      = (demand − load_da) − ridge_load(gate features)      GW, on training rows before the day's gate cutoff
  Δe[d,h] = n/(n+SHRINK) · mean(r | local day type d ∈ {Sat, Sun}, local hour h)
  adj    = scale · c_load · Δe[d(product), h(product)]          c_load = fitted OLS coefficient (EUR/MWh per GW)

Only the load term moves; D̂, the ladder, caps, thermal and drift shift are the checked-in ones. Sizes and limits
change only through Ŝ. Offsets are walk-forward (cutoff = min(gate, last archive row)), so live days use the
archive-fitted offsets frozen. Holidays are not modelled (no calendar source in the tree).

Params: mode (full | bias = daily level only | ramp = shape only), holidays (DE national holidays act as Sundays),
weekday (also fit Mon–Fri offsets), load_cal (False = exact reference, must print [IDENTICAL]); scale; placebo_shift_h (rolls the hour axis of
the offsets by that many hours: same magnitudes and turnover, wrong alignment).
"""

from __future__ import annotations

from functools import lru_cache
from unittest.mock import patch

import numpy as np
import pandas as pd

from bot import _v2_core as core
from bot import _v1_core as v1
from bot import strategy_v2 as v2
from bot import thermal_merit
from sf_harness.strategies.live_bots import BotOrders

SHRINK = 10.0
TZ = "Europe/Prague"
LOAD_K = 2  # index of "load" in core.TARGETS (solar, wind, load, thermal); coefficient c[LOAD_K + 1]
STATS = {"calls": 0, "nonzero_hours": 0, "failed": 0, "max_abs_adj": 0.0, "max_abs_dE_mw": 0.0, "c_load": 0.0, "sat_mean_dE_mw": 0.0, "sun_mean_dE_mw": 0.0}


def _easter(y: int) -> pd.Timestamp:
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * l) // 433
    month, day = divmod(h + l - 7 * m + 114, 31)
    return pd.Timestamp(year=y, month=month, day=day + 1)


@lru_cache(maxsize=None)
def _holidays(y: int) -> frozenset:
    """DE national holidays (local dates): fixed dates plus Easter-based ones."""
    e = _easter(y)
    days = [pd.Timestamp(y, 1, 1), pd.Timestamp(y, 5, 1), pd.Timestamp(y, 10, 3), pd.Timestamp(y, 12, 25), pd.Timestamp(y, 12, 26)]
    days += [e - pd.Timedelta(days=2), e + pd.Timedelta(days=1), e + pd.Timedelta(days=39), e + pd.Timedelta(days=50)]
    return frozenset(d.date() for d in days)


def _daytype(local: pd.DatetimeIndex, holi: bool = False) -> np.ndarray:
    out = np.where(local.dayofweek == 6, 2, np.where(local.dayofweek == 5, 1, 0))
    if holi:
        is_h = np.array([d in _holidays(d.year) for d in local.date])
        out = np.where(is_h & (out == 0), 2, out)  # a weekday holiday behaves like a Sunday
    return out


@lru_cache(maxsize=16)
def offsets(cutoff_ns: int, extras: bool, mode: str = "full", holi: bool = False, wk: bool = False) -> tuple[np.ndarray, float]:
    """(Δe[3 day types, 24 local hours] in GW, c_load) from rows before the cutoff."""
    model = core.fitted(cutoff_ns, extras, v2.LAM)
    a = core.training_arrays()
    tr = a["t"] < cutoff_ns
    idx = [a["I_names"].index(n) for n in model["I_names"]]
    resid = a["E"][tr][:, LOAD_K] - v1.ridge_predict(model["imb"][LOAD_K], a["I"][tr][:, idx])
    local = pd.DatetimeIndex(pd.to_datetime(a["t"][tr], utc=True)).tz_convert(TZ)
    d, h = _daytype(local, holi), local.hour.to_numpy()
    out = np.zeros((3, 24))
    for k in ((0, 1, 2) if wk else (1, 2)):  # Sat, Sun (+ weekdays if wk); otherwise weekdays stay 0
        for hh in range(24):
            m = (d == k) & (h == hh)
            n = int(m.sum())
            if n:
                out[k, hh] = n / (n + SHRINK) * float(resid[m].mean())
    if mode == "bias":  # daily level only: flat across hours
        out = np.repeat(out.mean(axis=1, keepdims=True), 24, axis=1)
    elif mode == "ramp":  # within-day shape only: daily mean removed
        out = out - out.mean(axis=1, keepdims=True)
    STATS["max_abs_dE_mw"] = max(STATS["max_abs_dE_mw"], float(np.abs(out).max()) * 1000)
    STATS["c_load"] = float(model["c"][LOAD_K + 1])
    STATS["sat_mean_dE_mw"], STATS["sun_mean_dE_mw"] = float(out[1].mean()) * 1000, float(out[2].mean()) * 1000
    return out, float(model["c"][LOAD_K + 1])


def adjustment(brief, spreads, scale: float, shift_h: int, mode: str, holi: bool, wk: bool) -> np.ndarray:
    products = pd.DatetimeIndex(pd.to_datetime(list(brief["products"]), utc=True))
    zeros = np.zeros(len(products))
    day = v2.day_frame(brief, spreads)
    if day is None or scale == 0.0:
        return zeros
    extras = all(c in day.columns and day[c].notna().all() for c in core.EXTRA_COLS)
    cutoff = min(int(v2._gate(brief).value), int(core.training_arrays()["t"].max()) + 1)
    table, c_load = offsets(cutoff, extras, mode, holi, wk)
    local = products.tz_convert(TZ)
    hours = (local.hour.to_numpy() - shift_h) % 24  # placebo: look up the offset of another hour
    adj = scale * c_load * table[_daytype(local, holi), hours]
    return adj if np.isfinite(adj).all() else zeros


class LoadCal(BotOrders):
    DEFAULTS = {"load_cal": False, "scale": 1.0, "placebo_shift_h": 0, "mode": "full", "holidays": False, "weekday": False}

    def __init__(self):
        super().__init__("active")
        self.name = "load_cal"

    def fit_predict(self, split, params):
        if not params["load_cal"]:
            return super().fit_predict(split, params)
        base = thermal_merit.spread_adjustment
        scale, shift = float(params["scale"]), int(params["placebo_shift_h"])
        mode, holi, wk = str(params["mode"]), bool(params["holidays"]), bool(params["weekday"])

        def wrapped(brief, spreads, **kw):
            out = base(brief, spreads, **kw)
            try:
                add = adjustment(brief, spreads, scale, shift, mode, holi, wk)
            except (KeyError, TypeError, ValueError, np.linalg.LinAlgError):
                STATS["failed"] += 1
                return out
            STATS["calls"] += 1
            STATS["nonzero_hours"] += int(np.count_nonzero(add))
            STATS["max_abs_adj"] = max(STATS["max_abs_adj"], float(np.abs(add).max()))
            return out + add

        with patch.object(thermal_merit, "spread_adjustment", wrapped):
            actions = super().fit_predict(split, params)
        print(f"load_cal stats: {STATS}", flush=True)
        return actions


STRATEGY = LoadCal()
