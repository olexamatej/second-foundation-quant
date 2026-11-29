"""Estimate the marginal value of changing one side of a submitted order book."""

from bisect import bisect_right

import numpy as np
import pandas as pd


ACTION_NAMES = ("increase_buy", "decrease_buy", "increase_sell", "decrease_sell")
FEATURE_SETS = ("book", "auction", "edge")
CONFIDENCE_MULTIPLIER = 1.96
_DAY = pd.Timedelta(days=1)
_HOURS = 24
_CAP_MW = 180.0


def _values(frame: pd.DataFrame, columns: list[str]) -> np.ndarray:
    return frame[columns].to_numpy(dtype=float, na_value=np.nan)


def _design(frame: pd.DataFrame, side: str, hours: np.ndarray, feature_set: str) -> np.ndarray:
    volume, cap, limit, width = _values(frame, [
        f"native_{side}_mw", f"{side}_cap", f"native_{side}_limit", f"native_{side}_width",
    ]).T
    sign = 1.0 if side == "buy" else -1.0
    share = np.divide(volume, cap, out=np.full(len(frame), np.nan), where=cap > 0)
    relative_width = width / (1.0 + np.abs(limit))
    two_sided = (_values(frame, ["native_buy_mw", "native_sell_mw"]) > 0).all(axis=1)
    phase = hours * (2.0 * np.pi / _HOURS)
    features = [
        np.ones(len(frame)), np.full(len(frame), sign), share, relative_width, np.sin(phase), np.cos(phase), two_sided,
    ]
    if feature_set != "book":
        da = _values(frame, ["da_hat"])[:, 0]
        features.append(sign * (limit - da))
        if feature_set == "edge":
            settlement = _values(frame, ["settlement_hat"])[:, 0]
            features.append(sign * (settlement - da))
    return np.column_stack(features)


def _fit(
    grams: np.ndarray, crosses: np.ndarray, gram: np.ndarray, cross: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Return coefficients and day-cluster covariance on the original feature scale."""
    count = gram[0, 0]
    center = gram[0, 1:] / count
    second = gram.diagonal()[1:] / count
    variance = second - center**2
    active = np.flatnonzero(variance > np.finfo(float).eps * second)
    width = 1 + active.size
    transform = np.zeros((len(gram), width))
    transform[0, 0] = 1.0
    pos = np.arange(1, width)
    scale = np.sqrt(variance[active])
    transform[0, 1:] = -center[active] / scale
    transform[active + 1, pos] = 1.0 / scale

    # The penalty has unit precision in standardized coordinates. Including
    # the intercept shrinks the predicted effect toward zero at small samples.
    precision = transform.T @ gram @ transform + np.eye(width)
    inverse = np.linalg.solve(precision, np.eye(width))
    coefficients = transform @ inverse @ transform.T @ cross

    # Use each delivery day as a cluster. Center the residual scores because
    # their sum includes the ridge penalty, then apply the cluster correction.
    scores = (crosses - grams @ coefficients) @ transform
    scores -= scores.mean(axis=0)
    influence = scores @ inverse @ transform.T
    clusters = len(grams)
    covariance = influence.T @ influence * (clusters / (clusters - 1))
    return coefficients, covariance


def predict_actions(frame: pd.DataFrame, *, feature_set: str) -> np.ndarray:
    """Return one action per input row, with 0 for hold and IDs 1–4 in ACTION_NAMES order.

    The book arm uses side, offered MW as a share of the cap, spread of the
    side's own limit prices relative to their weighted mean, UTC hour, and
    whether both sides have offers. Auction adds the signed limit distance
    from clean DA. Edge also adds the signed clean settlement-minus-DA forecast.
    The response for an available action is its incremental counterfactual PnL
    divided by the absolute change in offered MW.
    """
    if feature_set not in FEATURE_SETS:
        raise ValueError(f"Expected one of {', '.join(FEATURE_SETS)}")
    if not isinstance(frame.index, pd.DatetimeIndex):
        raise ValueError("Marginal value requires an hourly delivery DatetimeIndex.")
    index = pd.DatetimeIndex(pd.to_datetime(frame.index, utc=True))
    if index.hasnans or index.has_duplicates or not index.equals(index.floor("h")):
        raise ValueError("Marginal value requires distinct UTC hourly product starts.")
    gate = pd.DatetimeIndex(pd.to_datetime(frame["gate_utc"], utc=True, format="mixed"))
    caps = _values(frame, ["buy_cap", "sell_cap"])
    available = frame[[f"available_{action}" for action in ACTION_NAMES]].eq(True).to_numpy(
        dtype=bool, na_value=False,
    )
    changed = _values(frame, [f"changed_mw_{action}" for action in ACTION_NAMES])
    labels = frame.reindex(columns=[f"pnl_uplift_{action}" for action in ACTION_NAMES]).to_numpy(
        dtype=float, na_value=np.nan,
    )

    complete_days, complete_rows, queries = [], [], []
    for day, positions in frame.groupby(index.normalize(), sort=True).indices.items():
        gates = gate[positions]
        if gates.hasnans or gates.nunique() != 1 or gates[0] >= day:
            raise ValueError(f"Expected a single pre-delivery gate for {day.date()}.")
        latest_mature = min(day - 2 * _DAY, gates[0].normalize() - _DAY)
        queries.append((latest_mature, positions))
        if (positions.size == _HOURS and np.equal(caps[positions], _CAP_MW).all()
                and np.isfinite(labels[positions][available[positions]]).all()):
            complete_days.append(day)
            complete_rows.append(positions)

    selected = np.zeros(len(frame), dtype=int)
    best = np.zeros(len(frame))
    hours = index.hour.to_numpy()
    for arm, action in enumerate(ACTION_NAMES):
        side = action.rsplit("_", 1)[-1]
        design = _design(frame, side, hours, feature_set)
        quantity = changed[:, arm]
        known_at_gate = available[:, arm] & np.isfinite(design).all(axis=1) & np.isfinite(quantity) & (quantity > 0)
        training_days, grams, crosses = [], [], []
        for day, positions in zip(complete_days, complete_rows, strict=True):
            used = positions[known_at_gate[positions]]
            if used.size:
                x = design[used]
                y = labels[used, arm] / quantity[used]
                training_days.append(day)
                grams.append(x.T @ x)
                crosses.append(x.T @ y)
        if len(training_days) < 2:
            continue

        grams, crosses = np.stack(grams), np.stack(crosses)
        cumulative_grams = np.cumsum(grams, axis=0)
        cumulative_crosses = np.cumsum(crosses, axis=0)
        fits = {}
        for latest_mature, positions in queries:
            used = positions[known_at_gate[positions]]
            days = bisect_right(training_days, latest_mature)
            if days < 2 or not used.size:
                continue
            if days not in fits:
                fits[days] = _fit(
                    grams[:days], crosses[:days], cumulative_grams[days - 1], cumulative_crosses[days - 1],
                )
            coefficients, covariance = fits[days]
            x = design[used]
            value = (x @ coefficients) * quantity[used]
            variance = np.einsum("ij,jk,ik->i", x, covariance, x)
            error = np.sqrt(np.maximum(variance, 0.0)) * quantity[used]
            wins = (value > CONFIDENCE_MULTIPLIER * error) & (value > best[used])
            best[used[wins]] = value[wins]
            selected[used[wins]] = arm + 1
    return selected
