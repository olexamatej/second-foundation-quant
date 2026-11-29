"""Counterfactual hourly auction clearing from published live curves and order receipts."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from bot.impact import clear


_PRICE_TICKS = 10_000
_VOLUME_TICKS = 1_000
_FILL_TOLERANCE_MW = 1 / _VOLUME_TICKS

Curve = tuple[np.ndarray, np.ndarray, np.ndarray]
Orders = Sequence[Mapping]


@dataclass(frozen=True)
class _Book:
    levels: np.ndarray
    lots: np.ndarray
    buys: np.ndarray


def _ticks(values: np.ndarray, scale: int) -> np.ndarray:
    numbers = np.asarray(values, dtype=float)
    if numbers.ndim != 1 or not np.isfinite(numbers).all():
        raise ValueError("auction values must be finite one-dimensional arrays")
    return np.rint(numbers * scale).astype(np.int64)


def _book(orders: Orders) -> _Book:
    sides = [order["side"] for order in orders]
    if any(side not in ("buy", "sell") for side in sides):
        raise ValueError("auction order side must be buy or sell")
    quantity = [float(order["volume_mw"]) for order in orders]
    if any(volume < 0 for volume in quantity):
        raise ValueError("auction order volume cannot be negative")
    return _Book(
        _ticks([order["price_eur_mwh"] for order in orders], _PRICE_TICKS),
        _ticks(quantity, _VOLUME_TICKS),
        np.asarray(sides, dtype=str) == "buy",
    )


def _rebuild_curve(curve: Curve, old: _Book, new: _Book) -> tuple[Curve, int]:
    reported_price, reported_supply, reported_demand = curve
    price = _ticks(reported_price, _PRICE_TICKS)
    supply = _ticks(reported_supply, _VOLUME_TICKS)
    demand = _ticks(reported_demand, _VOLUME_TICKS)
    if not len(price) or len(price) != len(supply) or len(price) != len(demand):
        raise ValueError("published auction curves have inconsistent lengths")
    if (np.diff(price) < 0).any():
        raise ValueError("published auction price levels must be ordered")
    offers = np.diff(supply, prepend=0)
    bids = -np.diff(demand, append=0)
    if (offers < 0).any() or (bids < 0).any():
        raise ValueError("published auction quantities must be cumulative and monotone")

    old_active = old.lots > 0
    new_active = new.lots > 0
    if not np.isin(old.levels[old_active], price).all():
        raise ValueError("incumbent submitted limit is absent from the published curve")
    levels = np.union1d(price, new.levels[new_active])
    # Demand at an inserted limit inherits the next higher original level,
    # and supply inherits the lower one. Representing curves as step sizes
    # gives those values automatically after cumulative summation.
    original_index = np.searchsorted(levels, price)
    old_index = np.searchsorted(levels, old.levels[old_active])
    new_index = np.searchsorted(levels, new.levels[new_active])
    sell_steps = np.zeros(len(levels), dtype=np.int64)
    buy_steps = np.zeros_like(sell_steps)
    np.add.at(sell_steps, original_index, offers)
    np.add.at(buy_steps, original_index, bids)
    order_steps = ((sell_steps, ~old.buys, ~new.buys), (buy_steps, old.buys, new.buys))
    removal_shortfall = 0
    for steps, old_side, new_side in order_steps:
        np.add.at(steps, old_index[old_side[old_active]], -old.lots[old_side & old_active])
        # A step is the difference between two independently rounded
        # cumulatives. Its inferred quantity may be off by one kW.
        if (steps < -1).any():
            raise ValueError("incumbent submitted MW exceeds the published step")
        removal_shortfall += int(-np.minimum(steps, 0).sum())
        np.maximum(steps, 0, out=steps)
        np.add.at(steps, new_index[new_side[new_active]], new.lots[new_side & new_active])

    # An incumbent-only level disappears with its order. Preserving it as a
    # zero step could change the predecessor price on a buyer-step crossing.
    keep = np.zeros(len(levels), dtype=bool)
    keep[original_index] = True
    keep[old_index] = False
    keep[new_index] = True
    keep |= (sell_steps > 0) | (buy_steps > 0)
    return (
        levels[keep],
        np.cumsum(sell_steps[keep]),
        np.cumsum(buy_steps[keep][::-1])[::-1],
    ), removal_shortfall


def _clear_book(curve: Curve, old: _Book, new: _Book) -> tuple[float, np.ndarray, int]:
    (price, supply, demand), removal_shortfall = _rebuild_curve(curve, old, new)
    clearing_tick, quantity = clear(price, supply, demand)
    fills = np.zeros(len(new.lots), dtype=float)
    if not np.isfinite(clearing_tick):
        return float("nan"), fills, removal_shortfall

    i = int(np.searchsorted(price, clearing_tick))
    earlier_supply = supply[i - 1] if i > 0 else 0
    later_demand = demand[i + 1] if i + 1 < len(demand) else 0
    for on_side, better, prior, at_level in (
        (new.buys, new.levels > clearing_tick, later_demand, demand[i]),
        (~new.buys, new.levels < clearing_tick, earlier_supply, supply[i]),
    ):
        fills[on_side & better] = new.lots[on_side & better]
        marginal = on_side & (new.levels == clearing_tick)
        if at_level > prior:
            fraction = np.clip((quantity - prior) / (at_level - prior), 0.0, 1.0)
            fills[marginal] = new.lots[marginal] * fraction
    return clearing_tick / _PRICE_TICKS, fills / _VOLUME_TICKS, removal_shortfall


def reclear_hour(curve: Curve, old_orders: Orders, new_orders: Orders) -> tuple[float, float]:
    """Replace one team's incumbent orders and return the new DA and signed filled MW."""
    new = _book(new_orders)
    clearing_price, fills, _ = _clear_book(curve, _book(old_orders), new)
    return clearing_price, float(np.sum(np.where(new.buys, fills, -fills)))


def validate_hour(curve: Curve, old_orders: Orders, published_da: float) -> dict:
    """Remove and reinsert the incumbent book and check its published auction and fills."""
    old = _book(old_orders)
    clearing_price, fills, removal_shortfall = _clear_book(curve, old, old)
    signs = np.where(old.buys, 1, -1)
    expected = np.full(len(old_orders), np.nan)
    energy_ok = True
    for i, order in enumerate(old_orders):
        filled_mw = order.get("filled_mw")
        energy_mwh = order.get("energy_mwh")
        if filled_mw is not None:
            expected[i] = abs(float(filled_mw))
        elif energy_mwh is not None:
            expected[i] = abs(float(energy_mwh))
        if energy_mwh is not None:
            energy_ok &= bool(np.isclose(
                fills[i], abs(float(energy_mwh)), atol=_FILL_TOLERANCE_MW, rtol=0,
            ))
    fills_ok = energy_ok and bool(np.allclose(fills, expected, atol=_FILL_TOLERANCE_MW, rtol=0))
    price_ok = bool(np.isclose(clearing_price, published_da, atol=0.5 / _PRICE_TICKS + 1e-9, rtol=0))
    return {
        "price_ok": price_ok,
        "fills_ok": fills_ok,
        "computed_da": clearing_price,
        "computed_net_mw": float(np.sum(signs * fills)),
        "receipt_net_mw": float(np.sum(signs * expected)),
        "computed_fills_mw": fills,
        "receipt_fills_mw": expected,
        "removal_shortfall_mw": removal_shortfall / _VOLUME_TICKS,
    }
