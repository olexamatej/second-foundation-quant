"""Live strategy: v2rs (bot/strategy_v2rs.py: v2rb with half of each book 20 EUR more aggressive).
Rollback: cp runs/rehearsal/strategy_v2rb_swap.py bot/strategy.py (v2rb).

v2's fallback is v1, and v1's last resort calls bot.strategy.decide, which is this function. The guard sends that
re-entry to v0 instead of recursing back into v2rs.
"""

import json
from pathlib import Path
import sys
from typing import Any
from unittest.mock import patch

import numpy as np
import pandas as pd

from bot import fuel_live, strategy_v0, strategy_v2rb, strategy_v2rs, thermal_merit, wind_level

from bot import _v2_core, _v2r_core, _v2rb_core, strategy_v2

FUEL_LIMITS = False
LAG1_ENABLED = False
WIND_LEVEL = False
THERMAL_MERIT = True
# The old process can reload this selector while its imported modules await restart.
_wind_active = WIND_LEVEL and hasattr(strategy_v2rb, "wind_level") and strategy_v2rb.K != 0.0
_thermal_active = THERMAL_MERIT and hasattr(strategy_v2rb, "thermal_merit") and strategy_v2rb.K != 0.0
# -kguard: strategy_v2rb honours SF_V2RB_K=0 as a kill switch again (85af36f, research/drift_fix/parity.py),
# so a round logged under this name had a working brake on the drift shift and the solar term.
# Derived from the flags themselves, so a log row can never claim an overlay the book did not get.
NAME = (("v2rs-fuel-trailing" if FUEL_LIMITS else "v2rs") + "-kguard"
        + ("" if strategy_v2rb.SOLAR else "-nosolar")
        + ("-wind-level" if _wind_active else "")
        + ("-thermal-nuc" if _thermal_active else "")
        + ("" if LAG1_ENABLED else "-nolag1"))
_active = False


# Only the single market writer publishes forecast telemetry.
_runner = getattr(sys.modules.get("__main__"), "__file__", None)
_live_writer = bool(_runner and Path(_runner).resolve() == Path(__file__).with_name("run.py").resolve())


def _record_day_ahead_forecast(brief: dict[str, Any], spreads: pd.DataFrame) -> None:
    if not _live_writer:
        return
    try:
        from bot.nuclear_forecast_shadow import enqueue

        enqueue(brief, spreads)
    except Exception as error:
        print(f"nuclear price forecast queue: {type(error).__name__}", flush=True)


def _lag1_free_history(history: pd.Series, spreads: pd.DataFrame,
                       day: pd.Timestamp, native_overlay) -> pd.Series:
    """Rebuild the lag-free view of the recent drift store without rewriting its telemetry."""
    if history.empty or spreads.empty or "spread" not in spreads:
        return history
    legacy = history.loc[(history.index >= day - pd.Timedelta(days=121)) & (history.index < day - pd.Timedelta(days=1))]
    if legacy.empty:
        return history

    # The bot log records whether the per-round feed fetch supplied forecasts.
    feed_days = {}
    log = Path(__file__).resolve().parents[1] / "runs/live/bot.jsonl"
    try:
        for line in log.read_text().splitlines():
            try:
                row = json.loads(line)
                if row.get("day"):
                    feed_days[row["day"]] = str(row.get("feeds", "")).split("/")[0] not in ("", "0")
            except (ValueError, AttributeError):
                continue
    except OSError:
        pass

    days = legacy.index.normalize()
    morning = _v2r_core.lag1_features(spreads, pd.Series(days)).set_index("delivery_utc")
    y12 = morning["recent_y12"].reindex(legacy.index).to_numpy()
    has_feeds = np.fromiter((feed_days.get(t.date().isoformat(), False) for t in days), dtype=bool)
    cutoff = int(_v2_core.training_arrays()["t"].max()) + 1
    adjusted = history.copy()
    for extras in (False, True):
        include = (has_feeds == extras) & np.isfinite(y12)
        if include.any():
            model = _v2r_core.fitted(cutoff, extras, strategy_v2.LAM)
            adjusted.loc[legacy.index[include]] -= native_overlay(model, y12[include, None])
    return adjusted


def _decide_without_lag1(brief, spreads, options):
    """Disable the spread contribution and preserve the original drift telemetry for rollback."""
    day = pd.to_datetime(min(brief["products"]), utc=True).normalize()
    original_overlay = _v2r_core.overlay
    original_record = _v2rb_core.record
    original_store = _v2rb_core.store
    contribution = None

    def zero_overlay(model, lag):
        nonlocal contribution
        contribution = original_overlay(model, lag)
        return np.zeros_like(contribution)

    def record_original(delivery_utc, spread):
        original_record(delivery_utc, spread if contribution is None else spread + contribution)

    def lag_free_store():
        return _lag1_free_history(original_store(), spreads, day, original_overlay)

    with (
        patch.object(_v2r_core, "overlay", zero_overlay),
        patch.object(_v2rb_core, "record", record_original),
        patch.object(_v2rb_core, "store", lag_free_store),
    ):
        return strategy_v2rs.decide(brief, spreads, **options)



def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    global _active
    if _active:
        return strategy_v0.decide(brief, spreads)
    _active = True
    try:
        kw: dict[str, bool] = {}
        if _wind_active:
            kw["wind"] = True
        if _thermal_active:
            kw["thermal"] = True
        if LAG1_ENABLED:
            orders = strategy_v2rs.decide(brief, spreads, **kw)
        else:
            orders = _decide_without_lag1(brief, spreads, kw)
        _record_day_ahead_forecast(brief, spreads)
        return orders
    finally:
        _active = False


def warm() -> str:
    """Warm the active strategy's caches (called by run.warm_model). Returns its name for the log."""
    strategy_v2rs.warm()
    if FUEL_LIMITS:
        fuel_live.warm()
    if _wind_active:
        wind_level.warm()
    if _thermal_active:
        thermal_merit.warm()
    return NAME
