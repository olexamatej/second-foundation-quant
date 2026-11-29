"""Learn conditional settlement prices from Round 2 opening outlooks."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sf_hackathon_client import Order

ROUND_START = pd.Timestamp("2025-07-31", tz="UTC")
HISTORY_WINDOW = pd.Timedelta(days=60)
HALF_LIFE_DAYS = 18.0
MIN_TRAINING_HOURS = 36


def _provider_stats(outlook: pd.DataFrame, family: str) -> tuple[pd.Series, pd.Series]:
    providers = [
        col for col in outlook if col.startswith(f"{family}_forecaster_")
    ]
    forecasts = outlook[providers].apply(pd.to_numeric, errors="coerce")
    forecasts = forecasts.replace([np.inf, -np.inf], np.nan) / 1000.0
    return forecasts.median(axis=1), forecasts.std(axis=1, ddof=0)


def _opening_features(brief: dict, products: pd.DatetimeIndex) -> pd.DataFrame:
    outlook = pd.DataFrame(brief.get("outlook", []))
    if outlook.empty or "delivery_utc" not in outlook:
        return pd.DataFrame()
    outlook["delivery_utc"] = pd.to_datetime(outlook["delivery_utc"], utc=True)
    outlook = outlook.drop_duplicates("delivery_utc", keep="last")
    outlook = outlook.set_index("delivery_utc").reindex(products)

    load, load_disagreement = _provider_stats(outlook, "load")
    wind, wind_disagreement = _provider_stats(outlook, "wind")
    solar, solar_disagreement = _provider_stats(outlook, "solar")
    thermal = pd.to_numeric(
        outlook.get("thermal_announced_mw", np.nan), errors="coerce"
    ) / 1000.0
    net_load = load - wind - solar
    ramp = net_load.diff()
    ramp = pd.concat([ramp, ramp.shift(-1)], axis=1).mean(axis=1).fillna(0.0)
    phase = products.hour.to_numpy() * np.pi / 12.0
    features = pd.DataFrame(
        {
            "net_load": net_load,
            "headroom": thermal - net_load,
            "wind": wind,
            "solar": solar,
            "ramp": ramp,
            "load_disagreement": load_disagreement,
            "renewable_disagreement": np.hypot(wind_disagreement, solar_disagreement),
            "hour_sin": np.sin(phase),
            "hour_cos": np.cos(phase),
            "half_day_sin": np.sin(2.0 * phase),
            "half_day_cos": np.cos(2.0 * phase),
        },
        index=products,
    )
    return features.replace([np.inf, -np.inf], np.nan).dropna(
        subset=["net_load", "wind", "solar"]
    )


def _merge_rows(cache: pd.DataFrame, rows: pd.DataFrame, start: pd.Timestamp) -> pd.DataFrame:
    if not rows.empty:
        cache = rows if cache.empty else pd.concat([cache, rows])
        cache = cache.loc[~cache.index.duplicated(keep="last")]
    if cache.empty:
        return cache
    return cache.loc[cache.index >= start]


def _released_labels(
    spreads: pd.DataFrame, start: pd.Timestamp, gate: pd.Timestamp
) -> pd.DataFrame:
    if spreads.empty:
        return pd.DataFrame()
    delivery = pd.DatetimeIndex(pd.to_datetime(spreads["delivery_utc"], utc=True))
    released = (delivery >= start) & (delivery + pd.Timedelta(hours=1) <= gate)
    visible = spreads.loc[released, ["da", "spread"]].apply(pd.to_numeric, errors="coerce")
    visible.index = delivery[released]
    labels = visible.assign(settlement=visible["da"] + visible["spread"])
    return labels[["da", "settlement"]].replace([np.inf, -np.inf], np.nan).dropna()


def _design(features: pd.DataFrame, low: float, high: float) -> np.ndarray:
    net_load = features["net_load"].to_numpy(dtype=float)
    return np.column_stack(
        (
            features.to_numpy(dtype=float, na_value=np.nan),
            np.maximum(low - net_load, 0.0),
            np.maximum(net_load - high, 0.0),
        )
    )


def _forecast(
    history: pd.DataFrame, current: pd.DataFrame, gate: pd.Timestamp
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    # Piecewise linear response for surplus and scarcity, with knots learned at this gate.
    low, high = history["net_load"].quantile([0.25, 0.75])
    train = _design(history[current.columns], low, high)
    today = _design(current, low, high)
    ages = (gate - history.index).total_seconds().to_numpy() / 86400.0
    weights = np.exp2(-ages / HALF_LIFE_DAYS)
    weights /= weights.sum()
    sample_size = 1.0 / (weights @ weights)

    # Ignore missing entries when estimating the mean, then impute that mean.
    observed = np.isfinite(train)
    seen_weight = weights @ observed
    center = (weights @ np.where(observed, train, 0.0)) / np.maximum(seen_weight, 1e-12)
    train = np.where(observed, train - center, 0.0)
    today = np.where(np.isfinite(today), today - center, 0.0)
    scale = np.maximum(0.10, np.sqrt(weights @ np.square(train)))
    train = np.clip(train / scale, -6.0, 6.0)
    today = np.clip(today / scale, -6.0, 6.0)

    targets = history[["da", "settlement"]].to_numpy(dtype=float)
    baseline = weights @ targets
    penalty = 0.025 + 12.0 / sample_size
    weighted_train = train.T * weights
    gram = weighted_train @ train + penalty * np.eye(train.shape[1])
    coefficients = np.linalg.solve(gram, weighted_train @ (targets - baseline))
    expected_da, expected_settlement = (baseline + today @ coefficients).T
    da_error, settlement_error = (targets - baseline - train @ coefficients).T

    # A DA surprise carries information about settlement. Bound individual DA
    # shocks in the slope fit and shrink the response on short histories.
    da_scale = max(1.0, float(weights @ np.abs(da_error)))
    robust_weights = weights / np.maximum(1.0, np.abs(da_error) / (3.0 * da_scale))
    variance = robust_weights @ np.square(da_error)
    covariance = robust_weights @ (da_error * settlement_error)
    prior_variance = 24.0 * da_scale**2 / sample_size
    response = np.clip((covariance + 0.60 * prior_variance) / (variance + prior_variance), 0.0, 0.90)

    error = weights @ np.abs(settlement_error - response * da_error)
    leverage = np.sum(today * np.linalg.solve(gram, today.T).T, axis=1)
    reserve = 1.0 + error * (0.15 + 0.4 * np.sqrt((1.0 + leverage) / sample_size))

    # At clearing price p, expected spread is
    # E[settlement] + response * (p - E[DA]) - p.
    breakeven = (expected_settlement - response * expected_da) / (1.0 - response)
    price_buffer = reserve / (1.0 - response)
    warmup = min(1.0, float(np.sqrt(sample_size / 120.0)))
    support = np.minimum(1.0, np.sqrt((1.0 + train.shape[1]) / (1.0 + leverage)))
    return breakeven - price_buffer, breakeven + price_buffer, warmup * support


class Policy:
    """Quote the two sides of the estimated settlement break-even price."""

    def __init__(self) -> None:
        self._openings = pd.DataFrame()

    def decide(self, brief: dict, spreads: pd.DataFrame) -> list[Order]:
        gate = pd.to_datetime(brief["simulated_gate_at"], utc=True)
        products = pd.DatetimeIndex(pd.to_datetime(brief["products"], utc=True))
        products = products[products >= ROUND_START].unique().sort_values()
        if products.empty:
            return []

        start = max(ROUND_START, gate - HISTORY_WINDOW)
        current = _opening_features(brief, products)
        self._openings = _merge_rows(self._openings, current, start)
        labels = _released_labels(spreads, start, gate)
        if current.empty or len(labels) < MIN_TRAINING_HOURS:
            return []

        history = self._openings.join(labels, how="inner")
        history = history.loc[history.index + pd.Timedelta(hours=1) <= gate]
        if len(history) < MIN_TRAINING_HOURS or history.index.normalize().nunique() < 2:
            return []

        limits = brief["order_constraints"]
        if limits["max_orders_per_side_per_product"] < 1:
            return []
        floor = float(limits["price_floor_eur_mwh"])
        cap = float(limits["price_cap_eur_mwh"])
        max_buy = float(limits["max_buy_mw_per_product"])
        max_sell = float(limits["max_sell_mw_per_product"])

        buy_prices, sell_prices, sizes = _forecast(history, current, gate)
        orders = []
        for product, buy, sell, size in zip(current.index, buy_prices, sell_prices, sizes):
            delivery = product.to_pydatetime()
            if max_buy > 0.0 and buy >= floor:
                orders.append(Order(delivery, "buy", min(buy, cap), max_buy * size))
            if max_sell > 0.0 and sell <= cap:
                orders.append(Order(delivery, "sell", max(sell, floor), max_sell * size))
        return orders
