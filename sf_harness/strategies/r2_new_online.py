"""Round 2 auction bids from a rolling set of observable price scenarios."""

from __future__ import annotations

import numpy as np
import pandas as pd

from sf_hackathon_client import Order


_START_DAY = pd.Timestamp("2025-07-31", tz="UTC")
_DAY = pd.Timedelta(days=1)
_WINDOW_DAYS = 140
_MIN_HISTORY_DAYS = 10
_IMPACT_PER_MW = 0.028
_VOLUME_FRACTIONS = np.array([0.25, 0.50, 0.75, 1.0])
_PRICE_QUANTILES = np.linspace(0.05, 0.95, 25)
_REGIME_SCALE_FLOORS = np.array([10.0, 6.0, 2.0])


class Policy:
    def decide(self, brief, spreads: pd.DataFrame) -> list[Order]:
        gate = pd.to_datetime(brief["simulated_gate_at"], utc=True)
        delivery_day = pd.to_datetime(brief["delivery_day"], utc=True).normalize()
        last_day = min(gate.normalize(), delivery_day) - _DAY
        if delivery_day < _START_DAY or spreads.empty:
            return []

        limits = brief["order_constraints"]
        if limits["max_orders_per_side_per_product"] < 1:
            return []
        price_floor = float(limits["price_floor_eur_mwh"])
        price_cap = float(limits["price_cap_eur_mwh"])
        buy_cap = float(limits["max_buy_mw_per_product"])
        sell_cap = float(limits["max_sell_mw_per_product"])

        timestamps = pd.to_datetime(spreads["delivery_utc"], utc=True)
        days = timestamps.dt.normalize()
        window_start = max(_START_DAY, last_day - _DAY * (_WINDOW_DAYS + 20))
        in_window = days.between(window_start, last_day)
        history = spreads.loc[in_window, ["da", "spread"]].astype(float).copy()
        history["delivery_utc"] = timestamps.loc[in_window]
        history["day"] = days.loc[in_window]
        history = history[np.isfinite(history[["da", "spread"]]).all(axis=1)]
        history = history.drop_duplicates("delivery_utc", keep="last")

        groups = history.groupby("day", sort=True)
        profiles = groups.agg(da_level=("da", "median"), spread_level=("spread", "median"))
        profiles["da_range"] = groups["da"].quantile(0.8) - groups["da"].quantile(0.2)
        profiles = profiles.loc[groups.size() >= 20, ["da_level", "da_range", "spread_level"]]
        if len(profiles) < _MIN_HISTORY_DAYS:
            return []

        # At a noon gate, the latest whole delivery day is two dates behind
        # the auction's target. Build analog features with the same lag.
        calendar = pd.date_range(window_start, last_day, freq="D")
        regimes = profiles.reindex(calendar).ewm(halflife=2.5).mean()
        scenario_days = profiles.index[profiles.index > last_day - _DAY * _WINDOW_DAYS]
        reference = regimes.loc[last_day].to_numpy()
        past_regimes = regimes.reindex(scenario_days - 2 * _DAY).to_numpy()
        scales = (regimes.quantile(0.75) - regimes.quantile(0.25)).to_numpy()
        scales = np.maximum(scales, _REGIME_SCALE_FLOORS)
        distances = np.mean(((past_regimes - reference) / scales) ** 2, axis=1)
        regime_weights = 0.2 + 0.8 * np.exp(-0.5 * distances)
        regime_weights = np.nan_to_num(regime_weights, nan=0.5)

        age = (last_day - scenario_days).days.to_numpy()
        same_day_type = (scenario_days.dayofweek >= 5) == (delivery_day.dayofweek >= 5)
        day_weights = np.exp2(-age / 45.0) * regime_weights * np.where(same_day_type, 1.0, 0.45)

        history = history[history["day"].isin(scenario_days)]
        day_indices = scenario_days.get_indexer(history["day"])
        hours = history["delivery_utc"].dt.hour.to_numpy()
        prices = history["da"].to_numpy()
        realised_spreads = history["spread"].to_numpy()
        orders = []
        for product in brief["products"]:
            delivery = pd.to_datetime(product, utc=True)
            difference = np.abs(hours - delivery.hour)
            distance = np.minimum(difference, 24 - difference)
            eligible = distance <= 1
            if not eligible.any():
                continue

            eligible_days = day_indices[eligible]
            weights = day_weights[eligible_days] * np.where(distance[eligible] == 0, 1.0, 0.3)
            weights /= weights.sum()
            totals_by_day = np.bincount(eligible_days, weights=weights)
            effective_days = 1.0 / (totals_by_day @ totals_by_day)

            hour_prices = prices[eligible]
            hour_spreads = realised_spreads[eligible]
            spread_bound = max(12.0, 2.0 * np.quantile(np.abs(hour_spreads), 0.9))
            hour_spreads = np.clip(hour_spreads, -spread_bound, spread_bound)
            sort_order = np.argsort(hour_prices)
            hour_prices = hour_prices[sort_order]
            hour_spreads = hour_spreads[sort_order]
            weights = weights[sort_order]

            buy = _best_order(
                hour_prices, hour_spreads, weights, effective_days, buy_cap, price_floor, price_cap
            )
            # Negating the price and spread turns a sell into the same
            # calculation as a buy on the reversed price scenarios.
            sell = _best_order(
                -hour_prices[::-1],
                -hour_spreads[::-1],
                weights[::-1],
                effective_days,
                sell_cap,
                -price_cap,
                -price_floor,
            )
            if buy is not None and sell is not None and buy[1] >= -sell[1]:
                if buy[0] >= sell[0]:
                    sell = None
                else:
                    buy = None

            if buy is not None:
                _, price, volume = buy
                orders.append(Order(delivery.to_pydatetime(), "buy", price, volume))
            if sell is not None:
                _, price, volume = sell
                orders.append(Order(delivery.to_pydatetime(), "sell", -price, volume))

        return orders


def _best_order(prices, spreads, weights, effective_days, volume_cap, price_floor, price_cap):
    if volume_cap <= 0:
        return None

    cumulative_weight = np.r_[0.0, np.cumsum(weights)]
    cumulative_spread = np.r_[0.0, np.cumsum(weights * spreads)]
    cumulative_square = np.r_[0.0, np.cumsum(weights * spreads**2)]
    quantile_indices = np.searchsorted(cumulative_weight[1:], _PRICE_QUANTILES)
    price_grid = prices[quantile_indices]

    volumes = volume_cap * _VOLUME_FRACTIONS
    impact = _IMPACT_PER_MW * volumes[:, None]
    grid_limits = np.ceil((price_grid + impact) * 10_000) / 10_000
    cap_limits = np.full((len(volumes), 1), price_cap)
    quotes = np.clip(np.concatenate([grid_limits, cap_limits], axis=1), price_floor, price_cap)
    # The candidate's limit must still be respected after its impact.
    counts = np.searchsorted(prices, quotes - impact + 1e-9, side="right")
    fill_probability = cumulative_weight[counts]
    filled_spread = cumulative_spread[counts]
    mean = filled_spread - impact * fill_probability
    second_moment = (
        cumulative_square[counts] - 2.0 * impact * filled_spread + impact**2 * fill_probability
    )
    standard_error = np.sqrt(np.maximum(0.0, second_moment - mean**2) / effective_days)
    scores = volumes[:, None] * (mean - 0.65 * standard_error - 0.10 * fill_probability)
    scores[fill_probability < max(0.06, 4.0 / effective_days)] = -np.inf
    row, column = np.unravel_index(np.argmax(scores), scores.shape)
    if scores[row, column] <= 0:
        return None
    return float(scores[row, column]), float(quotes[row, column]), float(volumes[row])
