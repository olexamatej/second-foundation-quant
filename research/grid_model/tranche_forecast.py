"""Forecast each tranche reallocation's extra fill and settlement PnL."""

from collections.abc import Sequence

import numpy as np
import pandas as pd

from research.grid_model.execution import _VOLUME_TICKS
from research.grid_model.marginal_value import ACTION_NAMES
from research.grid_model.price_sizing import _HOURS, _frozen_history
from research.grid_model.tranche_reallocation import reallocation_books


_DAY = pd.Timedelta(days=1)
_IMPACT = 0.02
_TIE_TOLERANCE = 1e-9


def _scenario_fills(
    native: np.ndarray, constraints: np.ndarray, auction_prices: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Return signed native fill and the signed extra fill for each action."""
    sides = native[:, :, 0]
    changes = []
    for book, (buy_cap, sell_cap, minimum_mw) in zip(native, constraints, strict=True):
        alternatives = reallocation_books(book, buy_cap=buy_cap, sell_cap=sell_cap, minimum_mw=minimum_mw)
        changes.append(alternatives[1:, :, 2] - book[:, 2])

    # Reallocation preserves prices and sides, so a quote's crossing applies
    # to both its old and new quantity. Integer half-lots cancel exactly.
    native_lots = np.rint(native[:, :, 2] * sides * _VOLUME_TICKS).astype(np.int64)
    signed_lots = np.rint(np.asarray(changes) * sides[:, None, :] * _VOLUME_TICKS).astype(np.int64)
    distance = sides[:, None, :] * (native[:, None, :, 1] - auction_prices[:, :, None])
    twice_filled_fraction = 2 * (distance > _TIE_TOLERANCE) + (np.abs(distance) <= _TIE_TOLERANCE)
    native_half_lots = np.einsum("hso,ho->hs", twice_filled_fraction, native_lots)
    half_lots = np.einsum("hso,hao->hsa", twice_filled_fraction, signed_lots)
    return native_half_lots / (2 * _VOLUME_TICKS), half_lots / (2 * _VOLUME_TICKS)


def predict_components(
    frame: pd.DataFrame, fields: Sequence[str], *, mode: str = "joint",
) -> tuple[np.ndarray, np.ndarray]:
    """Return expected signed extra MWh and incremental EUR, in ACTION_NAMES order.

    Each product uses equally weighted, same-UTC-hour DA and settlement
    residuals paired by delivery day. Only complete 180 MW days ending at or
    before the current gate and dated D-2 or earlier contribute scenarios.

    The independent control factors the expected fill and spread. The
    historical_cross control crosses orders at historical DA, keeping the
    joint current spread forecast in each paired scenario.
    """
    if mode not in ("joint", "independent", "historical_cross"):
        raise ValueError(f"Unknown tranche forecast mode {mode!r}.")
    if not isinstance(frame.index, pd.DatetimeIndex) or frame.index.tz is None:
        raise ValueError("Expected an hourly delivery index with a timezone.")
    index = frame.index.tz_convert("UTC")
    if index.hasnans or not index.is_unique or not index.equals(index.floor("h")):
        raise ValueError("Expected distinct UTC hourly product starts.")

    expected_fill = np.zeros((len(frame), len(ACTION_NAMES)))
    expected_pnl = np.zeros_like(expected_fill)
    if frame.empty:
        return expected_fill, expected_pnl

    sorted_frame = frame.set_axis(index).sort_index()
    history_days, residuals = _frozen_history(sorted_frame)
    if not len(history_days):
        return expected_fill, expected_pnl
    historical_auctions = None
    if mode == "historical_cross":
        complete = sorted_frame.index.normalize().isin(history_days)
        historical_auctions = sorted_frame.loc[complete, "da"].to_numpy(dtype=float).reshape(-1, _HOURS)

    native = frame[list(fields)].to_numpy(dtype=float, na_value=np.nan).reshape(len(frame), -1, 3)
    caps = frame[["buy_cap", "sell_cap", "minimum_order_volume_mw"]].to_numpy(dtype=float, na_value=np.nan)
    forecasts = frame[["da_hat", "settlement_hat"]].to_numpy(dtype=float, na_value=np.nan)
    gates = pd.DatetimeIndex(pd.to_datetime(frame["gate_utc"], utc=True, format="mixed"))
    days = index.normalize()
    hours = index.hour.to_numpy()
    ready = (
        (gates < days) & np.isfinite(forecasts).all(axis=1) & np.isfinite(caps).all(axis=1)
        & (caps >= 0).all(axis=1) & np.isfinite(native).all(axis=(1, 2)) & (native[:, :, 2] > 0).any(axis=1)
    )

    for day, positions in frame.groupby(days, sort=False).indices.items():
        positions = positions[ready[positions]]
        for gate in gates[positions].unique():
            last_mature = min(day - 2 * _DAY, gate.normalize() - _DAY)
            scenario_count = history_days.searchsorted(last_mature, side="right")
            if scenario_count == 0:
                continue
            rows = positions[gates[positions] == gate]
            matched_hours = hours[rows]
            errors = residuals[:scenario_count, matched_hours, :].transpose(1, 0, 2)
            prices = forecasts[rows, None, :] + errors
            auction = prices[:, :, 0]
            if historical_auctions is not None:
                auction = historical_auctions[:scenario_count, matched_hours].T
            native_fill, fill_change = _scenario_fills(native[rows], caps[rows], auction)
            spread = prices[:, :, 1] - prices[:, :, 0]
            changed_fill = native_fill[:, :, None] + fill_change
            # The settlement price change applies to the whole changed position.
            impact = _IMPACT * (fill_change * changed_fill).mean(axis=1)
            mean_fill = fill_change.mean(axis=1)
            if mode == "independent":
                gross = mean_fill * spread.mean(axis=1, keepdims=True)
            else:
                gross = (fill_change * spread[:, :, None]).mean(axis=1)
            expected_fill[rows] = mean_fill
            expected_pnl[rows] = gross - impact
    return expected_fill, expected_pnl
