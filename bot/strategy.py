"""Live strategy: v2rs (bot/strategy_v2rs.py: v2rb with half of each book 20 EUR more aggressive).
Rollback: cp runs/rehearsal/strategy_v2rb_swap.py bot/strategy.py (v2rb).

v2's fallback is v1, and v1's last resort calls bot.strategy.decide, which is this function. The guard sends that
re-entry to v0 instead of recursing back into v2rs.
"""

import importlib
from pathlib import Path
import sys
from typing import Any

import pandas as pd

from bot import fuel_live, strategy_v0, strategy_v2rb, strategy_v2rs, thermal_merit, wind_level

# The running process imported strategy_v2rs before H13 existed; reload it once so the hot-reloaded selector gets it.
# Safe between rounds: v2rs only holds constants and captures v2.ladder, which decide() always restores.
if not hasattr(strategy_v2rs, "WEAK_S"):
    strategy_v2rs = importlib.reload(strategy_v2rs)

FUEL_LIMITS = False
WIND_LEVEL = False
THERMAL_MERIT = True
# No orders for delivery hours 00-05 UTC, at any cap. On live 60 MW data to sim 02-10 the block lost in 5 of 7
# months (full book - night off: about -2k EUR/day, t -2.2..-2.4) and the loss scales with the cap; the 550-day
# history without a crowd says the opposite. Details: research/sf180_search/REPORT.md. Rollback: frozenset().
NIGHT_OFF_UTC = frozenset(range(6))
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
        + (f"-h{strategy_v2rs.WEAK_S:g}" if strategy_v2rs.WEAK_S > 0 else "")
        + ("-nonight" if NIGHT_OFF_UTC else ""))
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


def drop_hours(orders: list[dict[str, Any]], hours_utc: frozenset[int]) -> list[dict[str, Any]]:
    """Orders without the products whose delivery starts in one of the given UTC hours."""
    if not hours_utc:
        return orders
    return [o for o in orders if pd.Timestamp(o["delivery_utc"]).tz_convert("UTC").hour not in hours_utc]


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
        orders = drop_hours(strategy_v2rs.decide(brief, spreads, **kw), NIGHT_OFF_UTC)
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
