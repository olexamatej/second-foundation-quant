"""Keep the v2 order and quote the other side when clearing surprises create an edge."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd
from scipy.special import ndtr

from bot import _v2_core as v2, strategy_v2
from bot._v1_core import ridge_predict
from bot.impact import REALISED_K_IMBALANCE
from sf_harness.strategies.market_base import MarketV2

_DEVIATIONS = np.array([0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0])
_VOLUME_FRACTIONS = np.array([0.125, 0.25, 0.5, 0.75, 1.0])
# Fixed execution prior in EUR/MWh per MW. Keep it independent of the scored curves.
_DA_PRICE_IMPACT_PER_MW = 0.01


@lru_cache(maxsize=48)
def _hourly_residuals(cutoff_ns: int, extras: bool) -> tuple[np.ndarray, np.ndarray]:
    """Estimate clearing error dispersion and spread sensitivity on settled hours."""
    archive = v2.training_arrays()
    usable = archive["t"] < cutoff_ns
    model = v2.fitted(cutoff_ns, extras, strategy_v2.LAM)
    imbalance_cols = [archive["I_names"].index(col) for col in model["I_names"]]
    imbalance = archive["I"][usable][:, imbalance_cols]
    base_features = archive["F"][usable]
    structural = model["c"][0] + sum(
        weight * ridge_predict(fit, imbalance)
        for weight, fit in zip(model["c"][1:], model["imb"])
    )
    clearing_error = archive["d"][usable] - ridge_predict(model["da"], base_features)
    spread_error = archive["s"][usable] - ridge_predict(
        model["final"], np.column_stack([base_features, structural])
    )
    hour = (archive["t"][usable] // pd.Timedelta(hours=1).value) % 24

    clearing_error = clearing_error.clip(*np.quantile(clearing_error, [0.01, 0.99]))
    spread_error = spread_error.clip(*np.quantile(spread_error, [0.01, 0.99]))
    clearing_error -= clearing_error.mean()
    spread_error -= spread_error.mean()
    squares = clearing_error**2
    cross = clearing_error * spread_error
    prior_count = 96
    variance_sum = np.bincount(hour, weights=squares, minlength=24) + prior_count * squares.mean()
    covariance_sum = np.bincount(hour, weights=cross, minlength=24) + prior_count * cross.mean()
    dispersion = np.sqrt(variance_sum / (np.bincount(hour, minlength=24) + prior_count))
    slope = np.divide(-covariance_sum, variance_sum, out=np.zeros(24), where=variance_sum > 0)
    return dispersion, np.clip(slope, 0.0, 1.0)


class TwoSidedStrategy(MarketV2):
    name = "swarm_two_sided"
    DEFAULTS = {"enabled": False}

    def make_book(self, train, day, spread, da):
        primary = super().make_book(train, day, spread, da)
        if len(train) < 90 * 24:
            return primary

        gate = pd.Timestamp(day["gate_utc"].iloc[0])
        monday = gate.floor("D") - pd.Timedelta(days=gate.dayofweek)
        cutoff = min(monday.value, pd.Timestamp(train["end_utc"].iloc[-1]).value)
        extras = all(col in day and day[col].notna().all() for col in v2.EXTRA_COLS)
        clearing_sd, spread_reversal = _hourly_residuals(cutoff, extras)
        primary_prices: dict = {}
        for order in primary:
            primary_prices.setdefault(order["delivery_utc"], []).append(order["price_eur_mwh"])

        limits = day.iloc[0]
        lo, hi = limits["price_floor_eur_mwh"], limits["price_cap_eur_mwh"]
        opposing = []
        for stamp, spread_hat, clearing_hat in zip(day["delivery_utc"], spread, da):
            side = "sell" if spread_hat > 0 else "buy"
            direction = -1 if side == "sell" else 1
            sigma = clearing_sd[stamp.hour]
            reversal = spread_reversal[stamp.hour]
            cap = limits[f"max_{side}_mw_per_product"]
            if sigma <= 0 or reversal <= 0 or cap <= 0:
                continue

            prices = clearing_hat - direction * _DEVIATIONS * sigma
            placed = primary_prices.get(stamp)
            if side == "buy":
                if placed:
                    prices = np.minimum(prices, min(placed) - 0.01)
                prices = np.floor(np.minimum(prices, hi) * 100) / 100
            else:
                if placed:
                    prices = np.maximum(prices, max(placed) + 0.01)
                prices = np.ceil(np.maximum(prices, lo) * 100) / 100

            volume = np.floor(cap * _VOLUME_FRACTIONS * 1000) / 1000
            impact = _DA_PRICE_IMPACT_PER_MW * volume
            z = (direction * (clearing_hat - prices[:, None]) + impact) / sigma
            fill_probability = ndtr(-z)
            tail_density = np.exp(-0.5 * z**2) / np.sqrt(2 * np.pi)
            # A EUR 2/MWh reserve covers estimation error in the weak conditional slope.
            available_edge = direction * spread_hat - impact - REALISED_K_IMBALANCE * volume - 2.0
            expected = volume * (available_edge * fill_probability + reversal * sigma * tail_density)
            expected[(prices < lo) | (prices > hi)] = 0.0
            price_idx, size_idx = np.unravel_index(np.argmax(expected), expected.shape)
            if expected[price_idx, size_idx] > 0:
                opposing.append({
                    "delivery_utc": stamp,
                    "side": side,
                    "price_eur_mwh": float(prices[price_idx]),
                    "volume_mw": float(volume[size_idx]),
                })
        return primary + opposing
