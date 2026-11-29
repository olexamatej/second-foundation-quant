"""Calibrate the clean spread on complete, mature 180 MW delivery days."""

from bisect import bisect_right

import numpy as np
import pandas as pd

from sf_harness.strategies.grid_fit import TARGET_HATS


_DAY = pd.Timedelta(days=1)
_HOURS = 24
_CAP_MW = 180.0
_MIN_TRAIN_DAYS = 4


def forecast(frame: pd.DataFrame, *, include_fossil: bool = False) -> np.ndarray:
    """Predict realized settlement minus DA in input row order.

    The design is an intercept, clean spread, and clean DA relative to its UTC
    delivery-day average. The optional ablation also uses the deviation of
    clean cleared fossil MW from its own UTC day average. Only complete
    180 MW days with finite realized prices enter the fit, and only finite
    design rows contribute. The open day can omit realized price columns.
    Use the raw clean spread until four mature days give a full-rank fit.
    """
    if not isinstance(frame.index, pd.DatetimeIndex):
        raise ValueError("Spread calibration requires a DatetimeIndex of delivery hours.")
    index = pd.DatetimeIndex(pd.to_datetime(frame.index, utc=True))
    if index.hasnans or index.has_duplicates or not index.equals(index.floor("h")):
        raise ValueError("Spread calibration requires distinct UTC hourly product starts.")

    gate = pd.DatetimeIndex(pd.to_datetime(frame["gate_utc"], utc=True, format="mixed"))
    clean_da = frame["da_hat"].to_numpy(dtype=float, na_value=np.nan)
    clean_spread = frame["settlement_hat"].to_numpy(dtype=float, na_value=np.nan) - clean_da
    centered_fields = [clean_da]
    if include_fossil:
        centered_fields.append(frame[TARGET_HATS["fossil_cleared_mw"]].to_numpy(dtype=float, na_value=np.nan))
    caps = frame[["buy_cap", "sell_cap"]].to_numpy(dtype=float, na_value=np.nan)
    prices = frame.reindex(columns=["da", "settlement"]).to_numpy(dtype=float, na_value=np.nan)
    realized_spread = prices[:, 1] - prices[:, 0]

    width = 2 + len(centered_fields)
    design = np.full((len(frame), width), np.nan)
    design[:, 0] = 1.0
    design[:, 1] = clean_spread
    training_days, training_rows, queries = [], [], []
    for day, positions in frame.groupby(index.normalize(), sort=True).indices.items():
        gates = gate[positions]
        if gates.hasnans or gates.nunique() != 1 or gates[0] >= day:
            raise ValueError(f"Expected a single pre-delivery gate for {day.date()}.")
        for column, field in enumerate(centered_fields, start=2):
            rows_with_field = positions[np.isfinite(field[positions])]
            if rows_with_field.size:
                values = field[rows_with_field]
                design[rows_with_field, column] = values - values.mean()
        usable = positions[np.isfinite(design[positions]).all(axis=1)]
        latest_mature = min(day - 2 * _DAY, gates[0].normalize() - _DAY)
        queries.append((latest_mature, usable))

        complete = positions.size == _HOURS and np.isfinite(realized_spread[positions]).all()
        if complete and usable.size and np.equal(caps[positions], _CAP_MW).all():
            training_days.append(day)
            training_rows.append(usable)

    output = clean_spread.copy()
    if len(training_days) < _MIN_TRAIN_DAYS:
        return output
    positions = np.concatenate(training_rows)
    training_design, training_target = design[positions], realized_spread[positions]
    ends = np.cumsum([rows.size for rows in training_rows])
    fits = {}
    for latest_mature, usable in queries:
        days = bisect_right(training_days, latest_mature)
        if days < _MIN_TRAIN_DAYS or not usable.size:
            continue
        if days not in fits:
            end = ends[days - 1]
            coefficients, _, rank, _ = np.linalg.lstsq(training_design[:end], training_target[:end], rcond=None)
            fits[days] = coefficients if rank == width else None
        if fits[days] is not None:
            output[usable] = design[usable] @ fits[days]
    return output
