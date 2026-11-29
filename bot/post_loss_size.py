"""Conservative order sizing after a large, gate-known D−2 loss."""
from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, time, timedelta, timezone
from math import floor, fsum, isfinite
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from sf_hackathon_client import Order

LOSS_THRESHOLD_EUR = -34951.016939045505
SIZE_FACTOR = 0.75
VOLUME_TICKS = 1000


def _utc(value: Any) -> datetime:
    stamp = datetime.fromisoformat(str(value))
    if stamp.utcoffset() is None:
        raise ValueError("Expected a timestamp with a timezone")
    return stamp.astimezone(timezone.utc)


def previous_loss(data: dict[str, Any], brief: dict[str, Any]) -> float | None:
    """Return a threshold breach from the active game's gate-time result snapshot."""
    try:
        limits = brief["order_constraints"]
        if any(float(limits[f"max_{side}_mw_per_product"]) != 180 for side in ("buy", "sell")):
            return None
        delivery = date.fromisoformat(str(brief["delivery_day"]))
        source_day = delivery - timedelta(days=2)
        start = datetime.combine(source_day, time.min, timezone.utc)
        end = start + timedelta(days=1)
        gate = _utc(brief["simulated_gate_at"])
        if not end <= _utc(data["as_of_simulated_at"]) <= gate:
            return None
        releases = [row for row in data["days"] if str(row["delivery_day"]) == source_day.isoformat()]
        if len(releases) != 1:
            return None
        release = releases[0]
        if not (release["available"] and release["complete"] and release["source_round_id"]) or release.get("voided_by"):
            return None
        if release.get("published_utc") and _utc(release["published_utc"]) > gate:
            return None

        pnl_by_hour = {}
        for row in data["own_results"]:
            hour = _utc(row["delivery_start"])
            if not start <= hour < end:
                continue
            if (hour in pnl_by_hour or not row["pnl_available"] or _utc(row["delivery_end"]) > end
                    or (row.get("published_utc") and _utc(row["published_utc"]) > gate)):
                return None
            pnl = float(row["pnl_eur"])
            if not isfinite(pnl):
                return None
            pnl_by_hour[hour] = pnl
        if pnl_by_hour:
            pnl = fsum(pnl_by_hour.values())
            if pnl <= LOSS_THRESHOLD_EUR:
                return pnl
    except (KeyError, TypeError, ValueError, OverflowError):
        # A missing, partial, or malformed snapshot leaves the original book in place.
        return None
    return None


def resize(orders: tuple[Order, ...], limits: dict[str, Any], loss: float | None) -> tuple[Order, ...]:
    """Scale an already clipped book while keeping order prices and sides."""
    if loss is None:
        return orders
    minimum = float(limits.get("min_order_volume_mw") or 1 / VOLUME_TICKS)
    resized = []
    for order in orders:
        volume = floor(order.volume_mw * SIZE_FACTOR * VOLUME_TICKS + 1e-8) / VOLUME_TICKS
        if volume > 0 and volume >= minimum:
            resized.append(replace(order, volume_mw=volume))
    return tuple(resized)
