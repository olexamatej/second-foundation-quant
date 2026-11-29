"""Correct production's thermal forecast using mature availability and outage revisions."""

from bisect import bisect_right
from collections import deque
from copy import deepcopy
from dataclasses import dataclass

import numpy as np
import pandas as pd


_DAY = pd.Timedelta(days=1)
_MATURITY = 2 * _DAY
_HOURS = 24
_CALIBRATION_WIDTH = 9  # Eight predictors and the production forecast error.
_NOTICE_COLUMNS = ("nuclear_outage_mw", "coal_outage_mw", "gas_outage_mw", "other_outage_mw")


@dataclass
class _Delivery:
    day: pd.Timestamp
    rows: np.ndarray
    prior: np.ndarray
    predictors: np.ndarray | None


@dataclass
class _MatureDay:
    actual: np.ndarray
    error: np.ndarray
    announced: np.ndarray
    notices: np.ndarray

    def predictors(
        self,
        hours: np.ndarray,
        prior: np.ndarray,
        announced: np.ndarray,
        notices: np.ndarray,
    ) -> np.ndarray:
        daily_error = np.median(self.error)
        has_announcement = np.isfinite(self.announced)
        last_gap = self.actual[has_announcement] - self.announced[has_announcement]
        notice_gap = np.median(last_gap) if last_gap.size else np.nan
        # Let the current announcement carry the known changes in fleet capacity.
        notice_anchor = announced + notice_gap - prior
        total_revision = announced - self.announced[hours]
        unit_revisions = notices - self.notices[hours]
        predictors = np.column_stack(
            (
                np.full(hours.size, daily_error),
                self.error[hours] - daily_error,
                notice_anchor,
                total_revision,
                unit_revisions,
            )
        )
        return np.where(np.isfinite(predictors), predictors, 0.0)


class _Calibration:
    """Fit a regularized linear correction with one unit of weight per day."""

    def __init__(self) -> None:
        self.days = 0
        self.total = np.zeros(_CALIBRATION_WIDTH)
        self.products = np.zeros((_CALIBRATION_WIDTH, _CALIBRATION_WIDTH))
        self.low = np.full(_CALIBRATION_WIDTH, np.inf)
        self.high = np.full(_CALIBRATION_WIDTH, -np.inf)

    def observe(self, predictors: np.ndarray, error: np.ndarray) -> None:
        sample = np.column_stack((predictors, error))
        self.days += 1
        self.total += sample.mean(axis=0)
        self.products += sample.T @ sample / sample.shape[0]
        self.low = np.minimum(self.low, sample.min(axis=0))
        self.high = np.maximum(self.high, sample.max(axis=0))

    def correction(self, predictors: np.ndarray) -> np.ndarray:
        if self.days < 2:
            return np.zeros(predictors.shape[0])

        mean = self.total / self.days
        second = self.products / self.days
        covariance = second - np.outer(mean, mean)
        variance = covariance.diagonal()
        active = np.flatnonzero(variance[:-1] > np.finfo(float).eps * second.diagonal()[:-1])
        if self.days <= active.size + 1:
            return np.zeros(predictors.shape[0])

        fitted = np.full(predictors.shape[0], mean[-1])
        if active.size and variance[-1] > 0:
            columns = np.append(active, _CALIBRATION_WIDTH - 1)
            scale = np.sqrt(variance[columns])
            correlation = covariance[np.ix_(columns, columns)] / np.outer(scale, scale)
            # Oracle-approximating shrinkage estimates how much to trust the
            # observed correlations, with an independent sample count in days.
            dimension = columns.size
            squared = np.mean(correlation**2)
            denominator = (self.days + 1) * (squared - 1 / dimension)
            shrinkage = min((squared + 1) / denominator, 1.0) if denominator > 0 else 1.0
            correlation *= 1 - shrinkage
            correlation.flat[:: dimension + 1] += shrinkage
            slopes = np.linalg.solve(correlation[:-1, :-1], correlation[:-1, -1])
            bounded = np.clip(predictors[:, active], self.low[active], self.high[active])
            fitted += ((bounded - mean[active]) / scale[:-1]) @ slopes * scale[-1]

        return np.clip(fitted, min(self.low[-1], 0.0), max(self.high[-1], 0.0))


def _float_array(series: pd.Series) -> np.ndarray:
    return pd.to_numeric(series, errors="coerce").to_numpy(dtype=float, na_value=np.nan)


def forecast(frame: pd.DataFrame) -> np.ndarray:
    """Forecast thermal availability in MW in input row order.

    The index gives hourly delivery timestamps. Naive timestamps represent UTC.
    Forecast and notice columns are published by the relevant delivery gate.
    Production is the initial forecast, with the announcement as its fallback.
    If both are missing, use the latest mature daily median, or zero at startup.
    A day contributes outcomes if it is D−2 or earlier, has ended by ``gate_utc``,
    and contains 24 hourly outcomes.
    """
    if not len(frame):
        return np.empty(0, dtype=float)
    index = frame.index
    if not isinstance(index, pd.DatetimeIndex):
        raise TypeError("thermal forecast requires a delivery DatetimeIndex")
    index = index.tz_localize("UTC") if index.tz is None else index.tz_convert("UTC")
    if index.hasnans or index.has_duplicates or not index.equals(index.floor("h")):
        raise ValueError("delivery timestamps must be distinct UTC hours")

    hours = index.hour.to_numpy()
    deliveries = pd.Series(np.arange(len(frame)), index=index).groupby(index.normalize())
    gate_index = pd.DatetimeIndex(pd.to_datetime(frame["gate_utc"], utc=True, format="mixed"))
    production = _float_array(frame["production_thermal_mw"])
    announced = _float_array(frame["thermal_announced_mw"])
    notices = np.column_stack([_float_array(frame[column]) for column in _NOTICE_COLUMNS])
    notices[:, -1] -= notices[:, 1] + notices[:, 2]  # The published other total includes coal and gas.
    outcome = frame.get("thermal_available_mw")
    output = np.empty(len(frame), dtype=float)
    cumulative = _Calibration()
    pending: deque[_Delivery] = deque()
    mature_dates: list[pd.Timestamp] = []
    mature_days: list[_MatureDay] = []
    calibrations: list[_Calibration] = []

    for day, delivery in deliveries:
        rows = delivery.to_numpy()
        rows = rows[np.argsort(hours[rows])]
        gates = gate_index[rows]
        if gates.hasnans or gates.nunique() != 1 or gates[0] >= day:
            raise ValueError(f"Expected one pre-delivery gate for {day.date()}.")
        latest_ended = gates[0].normalize() - _DAY
        eligible_through = min(day - _MATURITY, latest_ended)
        while pending and pending[0].day <= eligible_through:
            old = pending.popleft()
            if outcome is None or old.rows.size != _HOURS:
                continue
            actual = _float_array(outcome.iloc[old.rows])
            if not np.isfinite(actual).all():
                continue
            error = actual - old.prior
            if old.predictors is not None:
                cumulative.observe(old.predictors, error)
            mature_dates.append(old.day)
            mature_days.append(_MatureDay(actual, error, announced[old.rows], notices[old.rows]))
            calibrations.append(deepcopy(cumulative))

        # An early gate may need an older calibration than the preceding delivery did.
        mature_position = bisect_right(mature_dates, eligible_through) - 1
        latest = mature_days[mature_position] if mature_position >= 0 else None
        prior = np.where(np.isfinite(production[rows]), production[rows], announced[rows])
        fallback = np.median(latest.actual) if latest is not None else 0.0
        prior = np.maximum(np.where(np.isfinite(prior), prior, fallback), 0.0)
        predictors = None
        if latest is None:
            output[rows] = prior
        else:
            predictors = latest.predictors(hours[rows], prior, announced[rows], notices[rows])
            output[rows] = np.maximum(prior + calibrations[mature_position].correction(predictors), 0.0)
        pending.append(_Delivery(day, rows, prior, predictors))

    return output
