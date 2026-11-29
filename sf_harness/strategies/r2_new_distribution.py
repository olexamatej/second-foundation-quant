"""Price-contingent orders from the joint DA and settlement-spread distribution."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd
from sf_hackathon_client import Order


_ROUND_TWO_START = pd.Timestamp("2025-07-31", tz="UTC")
_RECENCY_HALF_LIFE_DAYS = 21
_IMPACT_PER_MW = 0.028
_LIMIT_QUANTILES = np.linspace(0.1, 0.9, 9)
_SIZE_FRACTIONS = (0.25, 0.5, 1.0)

Side = Literal["buy", "sell"]


@dataclass(frozen=True)
class _Candidate:
    side: Side
    price: float
    volume: float
    score: float


def _weighted_quantiles(
    values: np.ndarray, weights: np.ndarray, probabilities: np.ndarray
) -> np.ndarray:
    order = np.argsort(values)
    cutoffs = np.cumsum(weights[order])
    indices = np.searchsorted(cutoffs, probabilities * cutoffs[-1])
    return values[order[indices]]


def _candidates(
    side: Side,
    cap: float,
    floor: float,
    ceiling: float,
    da: np.ndarray,
    spread: np.ndarray,
    weights: np.ndarray,
    day_index: np.ndarray,
    day_weight: np.ndarray,
    reference_prices: np.ndarray,
    upside_cap: float,
) -> list[_Candidate]:
    if not np.isfinite(cap) or cap <= 0:
        return []
    sign = 1 if side == "buy" else -1
    marketable_price = ceiling if side == "buy" else floor
    trade_payoff = np.minimum(sign * spread, upside_cap)
    day_weight_correction = 1 - np.dot(day_weight, day_weight)
    candidates = []

    for fraction in _SIZE_FRACTIONS:
        volume = cap * fraction
        impact = _IMPACT_PER_MW * volume
        shifted_prices = np.round(reference_prices + sign * impact, 2)
        limits = np.unique(np.append(np.clip(shifted_prices, floor, ceiling), marketable_price))
        for limit in limits:
            filled = sign * (limit - da) >= impact
            filled_weight = weights[filled]
            if filled_weight.sum() < 0.1 or np.unique(day_index[filled]).size < 3:
                continue
            # A near-limit scenario may fill partially in the actual auction.
            # Count only fills that can absorb the full adverse price shift.
            day_payoff = np.bincount(
                day_index[filled],
                weights=filled_weight * (trade_payoff[filled] - impact),
                minlength=day_weight.size,
            )
            mean_payoff = day_payoff.sum()
            residual = day_payoff - mean_payoff * day_weight
            standard_error = np.sqrt(np.dot(residual, residual) / day_weight_correction)
            score = volume * (mean_payoff - 0.75 * standard_error)
            if score > 0:
                candidates.append(_Candidate(side, float(limit), volume, float(score)))

    return candidates


def _best_book(buys: list[_Candidate], sells: list[_Candidate]) -> tuple[_Candidate, ...]:
    best: tuple[_Candidate, ...] = ()
    score = 0.0
    for order in buys + sells:
        if order.score > score:
            best = (order,)
            score = order.score
    for buy in buys:
        for sell in sells:
            if buy.price < sell.price and buy.score + sell.score > score:
                best = (buy, sell)
                score = buy.score + sell.score
    return best


class Policy:
    """Re-estimate fill and payoff from the settled Round 2 tape each gate."""

    def decide(self, brief: dict, spreads: pd.DataFrame) -> list[Order]:
        gate = pd.to_datetime(brief["simulated_gate_at"], utc=True)
        delivery_day = pd.to_datetime(brief["delivery_day"], utc=True).normalize()
        if delivery_day < _ROUND_TWO_START or spreads.empty:
            return []

        limits = brief["order_constraints"]
        order_cap = limits.get("max_orders_per_side_per_product")
        if order_cap is not None and order_cap < 1:
            return []
        floor = float(limits["price_floor_eur_mwh"])
        ceiling = float(limits["price_cap_eur_mwh"])
        buy_cap = float(limits.get("max_buy_mw_per_product") or 0)
        sell_cap = float(limits.get("max_sell_mw_per_product") or 0)

        history = spreads.loc[:, ["delivery_utc", "da", "spread"]].copy()
        history["delivery_utc"] = pd.to_datetime(history["delivery_utc"], utc=True, errors="coerce")
        for column in ("da", "spread"):
            history[column] = pd.to_numeric(history[column], errors="coerce").astype(float)
        timestamp = history["delivery_utc"]
        available = (
            (timestamp >= _ROUND_TWO_START)
            & (timestamp + pd.Timedelta(hours=1) <= gate)
            & np.isfinite(history["da"])
            & np.isfinite(history["spread"])
        )
        history = history.loc[available].drop_duplicates("delivery_utc", keep="last")
        if history.empty:
            return []

        timestamp = history["delivery_utc"].dt
        historical_hours = timestamp.hour.to_numpy()
        historical_days = timestamp.normalize().to_numpy()
        recency_days = (gate - history["delivery_utc"]).dt.total_seconds().to_numpy() / 86400
        recency = np.exp2(-recency_days / _RECENCY_HALF_LIFE_DAYS)
        historical_weekend = timestamp.dayofweek.to_numpy() >= 5
        day_type_weight = np.where(historical_weekend == (delivery_day.dayofweek >= 5), 1, 0.35)
        date_weight = recency * day_type_weight
        history_da = history["da"].to_numpy()
        history_spread = history["spread"].to_numpy()

        orders = []
        products = dict.fromkeys(pd.to_datetime(brief["products"], utc=True))
        for product in products:
            if product.normalize() != delivery_day:
                continue
            hour_gap = np.abs(historical_hours - product.hour)
            hour_gap = np.minimum(hour_gap, 24 - hour_gap)
            nearby = hour_gap <= 2
            days, day_index = np.unique(historical_days[nearby], return_inverse=True)
            if days.size < 4:
                continue
            weights = date_weight[nearby] * np.exp2(-hour_gap[nearby].astype(float))
            weights /= weights.sum()
            day_weight = np.bincount(day_index, weights=weights)
            if np.dot(day_weight, day_weight) > 1 / 3:
                continue

            da = history_da[nearby]
            spread = history_spread[nearby]
            reference_prices = _weighted_quantiles(da, weights, _LIMIT_QUANTILES)
            # Limit favorable outliers so a rare windfall cannot price the order.
            upside_cap = float(_weighted_quantiles(np.abs(spread), weights, np.array([0.95]))[0])
            buys, sells = (
                _candidates(
                    side, cap, floor, ceiling, da, spread, weights,
                    day_index, day_weight, reference_prices, upside_cap,
                )
                for side, cap in (("buy", buy_cap), ("sell", sell_cap))
            )
            orders.extend(
                Order(product.to_pydatetime(), order.side, order.price, order.volume)
                for order in _best_book(buys, sells)
            )

        return orders
