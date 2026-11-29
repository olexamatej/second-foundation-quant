"""Wind ramp-timing overlay on the live reference, behind one flag.

ramp=False (default) is the live reference `bot.strategy.decide` untouched ([IDENTICAL]).
ramp=True adds, to the spread forecast only, c_wind-mapped second-stage wind MW correction
    spread += price_per_gw * gamma * ramp_ridge(x_ramp)
where x_ramp = gate-known within-day ramp of the DA-blend wind view (GW/h), its absolute value, and the across-provider
dispersion of the four providers' own ramps (GW/h). The ridge is fitted on the residual of the base v2 wind imbalance
ridge (E_wind - base prediction) over finished archive rows before the monthly cutoff. The spread mapping
(c_wind, final ridge, drift, thermal overlay, ladder, limits, night-off) stays frozen. Own file, no shared code touched.
Hour 0 of a delivery day has no earlier hour in the brief, so its ramp features are 0 in training and in use.
"""

from __future__ import annotations

import sys
from collections import Counter
from functools import lru_cache
from unittest.mock import patch

import numpy as np
import pandas as pd

from bot import _v1_core as v1, _v2_core as v2, strategy, strategy_v2, wind_level
from bot.features import PROVIDERS, da_blend
from sf_harness.strategies.live_bots import BotOrders

WIND = tuple(v2.TARGETS).index("wind")
GAMMA = 1.0
LAM = 50.0


def ramp_features(df: pd.DataFrame) -> np.ndarray:
    """(n, 3) GW/h: DA-blend wind ramp, its absolute value, std of the providers' ramps. Rows sorted by delivery_utc."""
    t = pd.to_datetime(df["delivery_utc"], utc=True)
    day = t.dt.floor("D").to_numpy()
    blend = da_blend(df)["wind_da"].reset_index(drop=True) / 1000.0
    keys = pd.Series(day)
    ramp = blend.groupby(keys).diff().fillna(0.0).to_numpy()
    per = np.column_stack([
        (df[f"wind_{p}"].reset_index(drop=True) / 1000.0).groupby(keys).diff().fillna(0.0).to_numpy()
        for p in PROVIDERS
    ])
    return np.column_stack([ramp, np.abs(ramp), per.std(axis=1)])


@lru_cache(maxsize=16)
def _ramp_model(cutoff_ns: int, extras: bool):
    a = v2.training_arrays()
    times = pd.DatetimeIndex(pd.to_datetime(a["t"], utc=True))
    tr = a["t"] < cutoff_ns
    base = v2.fitted(cutoff_ns, extras, 50.0)
    cols = [a["I_names"].index(n) for n in base["I_names"]]
    resid = a["E"][:, WIND] - v1.ridge_predict(base["imb"][WIND], a["I"][:, cols])
    hist = v2.history_frame().reindex(times)
    X = ramp_features(hist.reset_index(drop=True).assign(delivery_utc=times))
    ok = tr & np.isfinite(X).all(1) & np.isfinite(resid)
    return v1.ridge_fit(X[ok], resid[ok], LAM)


STATS: Counter = Counter()  # why the overlay was zero, logged to stderr (diagnostic only, no effect on orders)


def ramp_spread_adjustment(brief, spreads):
    """Counts the outcome of each call, then delegates; exceptions are recorded and re-raised unchanged."""
    try:
        out = _ramp_spread_adjustment(brief, spreads)
    except Exception as error:
        STATS[f"raised:{type(error).__name__}:{str(error)[:60]}"] += 1
        raise
    STATS["zero" if np.isscalar(out) else "applied"] += 1
    if not np.isscalar(out):
        STATS["abs_shift_sum_cents"] += int(100 * float(np.abs(out).sum()))
    return out


def _ramp_spread_adjustment(brief, spreads):
    """Per-product spread shift (EUR/MWh) from the ramp-timing wind correction; 0.0 if inputs are unavailable."""
    day = strategy_v2.day_frame(brief, spreads)
    if day is None:
        STATS["zero:day_frame_none"] += 1
        return 0.0
    t_end = int(v2.training_arrays()["t"].max()) + 1
    gate = strategy_v2._gate(brief)
    cutoff = min(int(gate.normalize().replace(day=1).value), t_end)  # monthly quantisation, strictly earlier
    extras = all(c in day.columns and day[c].notna().all() for c in v2.EXTRA_COLS)
    X = ramp_features(day.reset_index(drop=True))
    if not np.isfinite(X).all():
        STATS["zero:nonfinite_ramp_features"] += 1
        return 0.0
    ramp_gw = v1.ridge_predict(_ramp_model(cutoff, extras), X)
    model = v2.fitted(min(int(gate.value), t_end), extras, strategy_v2.LAM)
    coefficients, _, scale = model["final"]
    price_per_gw = float(coefficients[-1] / scale[-1] * model["c"][WIND + 1])
    return GAMMA * ramp_gw * price_per_gw


_slot: list = [None, None, None]  # last (brief, spreads, frame); compared by identity, so never stale across briefs
_orig_day_frame = strategy_v2.day_frame


def _memo_day_frame(brief, spreads):
    """Reuse the frame v2.predict just built for this very brief/spreads (the overlay would rebuild it)."""
    if _slot[0] is brief and _slot[1] is spreads:
        return _slot[2]
    frame = _orig_day_frame(brief, spreads)
    _slot[:] = [brief, spreads, frame]
    return frame


class WindRamp(BotOrders):
    DEFAULTS = {"ramp": False}

    def __init__(self):
        super().__init__("active")
        self.name = "wind_ramp"

    def fit_predict(self, split, params):
        if not params["ramp"]:
            return super().fit_predict(split, params)
        # The reference never calls wind_level (WIND_LEVEL off); route its wind slot to the ramp overlay.
        with (
            patch.object(strategy, "_wind_active", True),
            patch.object(strategy_v2, "day_frame", _memo_day_frame),
            patch.object(wind_level, "spread_adjustment", ramp_spread_adjustment),
        ):
            STATS.clear()
            try:
                return super().fit_predict(split, params)
            finally:
                print(f"WIND_RAMP_STATS {dict(STATS)}", file=sys.stderr, flush=True)


STRATEGY = WindRamp()
