"""Update the opening load ensemble using released forecast errors and revisions."""

from pathlib import Path

import numpy as np
import pandas as pd

from bot.features import PROVIDERS, RUN_LEADS_H
from research.grid_model import panel


OPENING_COLUMNS = tuple(f"load_{provider}" for provider in PROVIDERS)
_REVISION_LEADS = ((9, 1), (17, 9))
REVISION_COLUMNS = tuple(f"load_revision_l{older}_to_l{newer}_mw" for older, newer in _REVISION_LEADS)
_DAY = pd.Timedelta(days=1)
_HALF_LIFE = pd.Timedelta(weeks=4)


def _delivery_days(frame: pd.DataFrame):
    """Yield UTC delivery days, source row positions, and their simulated gates."""
    if not isinstance(frame.index, pd.DatetimeIndex):
        raise ValueError("Demand forecasts require a DatetimeIndex of hourly deliveries.")
    delivery = pd.DatetimeIndex(pd.to_datetime(frame.index, utc=True))
    if delivery.hasnans or delivery.has_duplicates or not delivery.equals(delivery.floor("h")):
        raise ValueError("Demand forecasts require unique UTC hourly product starts.")
    gate = pd.DatetimeIndex(pd.to_datetime(frame["gate_utc"], utc=True, format="mixed"))
    groups = frame.groupby(delivery.normalize(), sort=True).indices
    for day, positions in groups.items():
        gates = gate[positions]
        if gates.hasnans or gates.nunique() != 1 or gates[0] >= day:
            raise ValueError(f"Expected one pre-delivery gate for {day.date()}.")
        yield day, positions, delivery[positions], gates[0]


def _mean_available(values: np.ndarray) -> np.ndarray:
    """Take each row's mean across the available providers."""
    finite = np.isfinite(values)
    count = finite.sum(axis=1)
    total = np.where(finite, values, 0.0).sum(axis=1)
    return np.divide(total, count, out=np.full(len(values), np.nan), where=count > 0)


def _load_revisions(path: Path, hours: pd.DatetimeIndex, day: pd.Timestamp, gate: pd.Timestamp):
    payload = panel._feed(path, day, "forecasts")
    rows = pd.DataFrame(
        payload["rows"], columns=["technology", "forecaster", "create_date_utc", "value_date_utc", "value_mw"]
    )
    rows = rows.loc[rows["technology"].eq("load") & rows["forecaster"].isin(PROVIDERS)].copy()
    issues = pd.to_datetime(rows["create_date_utc"], utc=True, format="mixed")
    products = pd.to_datetime(rows["value_date_utc"], utc=True, format="mixed")
    rows["issued"] = issues
    rows["product"] = products.dt.floor("h")
    rows["sample"] = products
    rows["value_mw"] = pd.to_numeric(rows["value_mw"], errors="coerce")
    # Identify the organizer's usual issue buckets separately from the actual
    # cutoff. An earlier gate cannot see a normal L1 issue after its closure.
    nominal_gate = day - pd.Timedelta(hours=12)
    rows["lead"] = ((nominal_gate - issues) / panel.HOUR).round()
    known = rows.loc[
        issues.le(gate) & rows["product"].isin(hours) & rows["lead"].isin(RUN_LEADS_H)
    ]
    if known.empty:
        return np.full((len(hours), len(REVISION_COLUMNS)), np.nan)

    # An issue is a full provider run. Keep a single issue within each bucket
    # and average the original sub-hour samples to the tradable hourly product.
    latest = known.groupby(["forecaster", "lead"])["issued"].transform("max")
    known = known.loc[known["issued"].eq(latest) & np.isfinite(known["value_mw"])]
    sample_keys = ["forecaster", "lead", "sample"]
    if known.groupby(sample_keys)["value_mw"].nunique().gt(1).any():
        raise ValueError(f"Conflicting load forecast samples for {day.date()}.")
    known = known.drop_duplicates(sample_keys)
    hourly = known.groupby(["product", "forecaster", "lead"])["value_mw"].mean()
    paired = []
    columns = pd.MultiIndex.from_product([PROVIDERS, RUN_LEADS_H])
    values = hourly.unstack(["forecaster", "lead"]).reindex(index=hours, columns=columns)
    for older, newer in _REVISION_LEADS:
        # Difference each matched provider before averaging. This prevents a
        # provider entering or leaving the feed from looking like a revision.
        delta = values.xs(newer, level=1, axis=1) - values.xs(older, level=1, axis=1)
        paired.append(_mean_available(delta.to_numpy()))
    return np.column_stack(paired)


def add_inputs(frame: pd.DataFrame, feeds: Path | str) -> pd.DataFrame:
    """Return a copy with gate-known paired load revisions from the original feed."""
    feeds = Path(feeds)
    revision = np.full((len(frame), len(REVISION_COLUMNS)), np.nan)
    for day, positions, hours, gate in _delivery_days(frame):
        if (feeds / f"{day.date()}-forecasts.json.gz").is_file():
            revision[positions] = _load_revisions(feeds, hours, day, gate)
    return frame.assign(**dict(zip(REVISION_COLUMNS, revision.T, strict=True)))


def _design(provider_delta: np.ndarray, revision: np.ndarray) -> np.ndarray:
    # A revision can move the whole day or change its within-day shape.
    available = np.isfinite(revision)
    level = np.divide(
        np.where(available, revision, 0.0).sum(axis=0),
        available.sum(axis=0),
        out=np.zeros(revision.shape[1]),
        where=available.any(axis=0),
    )
    return np.column_stack((
        provider_delta,
        np.where(available, level, 0.0),
        np.where(available, revision - level, 0.0),
    ))


def _fit(
    grams: np.ndarray, crosses: np.ndarray, ages: np.ndarray, feature_count: int
) -> np.ndarray:
    """Fit a recent-weighted correction and shrink it by its day-cluster noise."""
    if len(ages) <= 1:
        return np.zeros(feature_count)

    weights = np.exp2(-(ages - ages.min()))
    weights /= weights.sum()
    gram = np.einsum("d,dij->ij", weights, grams)
    cross = weights @ crosses
    rank = np.linalg.matrix_rank(gram, hermitian=True)
    effective_days = 1.0 / (weights @ weights)
    if rank == 0 or effective_days <= rank:
        return np.zeros(feature_count)

    # The provider contrasts sum to zero when all four providers are present.
    # A pseudoinverse estimates their identifiable combined contribution.
    inverse_gram = np.linalg.pinv(gram, hermitian=True)
    slopes = inverse_gram @ cross
    fitted_energy = slopes @ cross
    if fitted_energy <= 0:
        return np.zeros(feature_count)

    # The weighted residual scores estimate coefficient variance using delivery
    # days as clusters. Contract that variance with the design covariance to get
    # correction variance in squared MW, then remove it from fitted energy.
    scores = weights[:, None] * (crosses - grams @ slopes)
    variance = np.einsum("di,ij,dj->", scores, inverse_gram, scores)
    variance *= effective_days / (effective_days - rank)
    shrinkage = float(np.clip(1.0 - variance / fitted_energy, 0.0, 1.0))
    return shrinkage * slopes


def forecast(frame: pd.DataFrame) -> np.ndarray:
    """Return opening demand predictions in input order.

    Supply the original opening provider columns and gate_utc for every day.
    Revision columns are optional. Historical demand_mw is used only for whole
    days ending by the current gate and at least two calendar days behind the
    delivery day. When present, demand_release_utc must also precede the gate.
    The open delivery day can omit demand_mw and demand_release_utc entirely.
    """
    providers = frame.loc[:, list(OPENING_COLUMNS)].to_numpy(dtype=float, na_value=np.nan)
    anchor = _mean_available(providers)
    provider_delta = np.where(np.isfinite(providers), providers - anchor[:, None], 0.0)
    revision = frame.reindex(columns=REVISION_COLUMNS).to_numpy(dtype=float, na_value=np.nan)
    actual = frame.reindex(columns=["demand_mw"]).to_numpy(dtype=float, na_value=np.nan)[:, 0]
    release = None
    if "demand_release_utc" in frame:
        release = pd.DatetimeIndex(pd.to_datetime(frame["demand_release_utc"], utc=True, format="mixed"))

    days = list(_delivery_days(frame))
    feature_count = len(OPENING_COLUMNS) + 2 * len(REVISION_COLUMNS)
    design = np.zeros((len(frame), feature_count))
    training_days, ready_at, grams, crosses = [], [], [], []
    for day, positions, hours, _ in days:
        design[positions] = features = _design(provider_delta[positions], revision[positions])
        if not hours.sort_values().equals(pd.date_range(day, periods=24, freq="h")):
            continue
        if not (np.isfinite(actual[positions]) & np.isfinite(anchor[positions])).all():
            continue
        release_time = day + _DAY
        if release is not None:
            if release[positions].hasnans:
                continue
            release_time = max(release_time, release[positions].max())
        training_days.append(day)
        ready_at.append(release_time)
        grams.append(features.T @ features)
        crosses.append(features.T @ (actual[positions] - anchor[positions]))

    prediction = anchor.copy()
    if not training_days:
        return prediction

    dates = pd.DatetimeIndex(training_days)
    release_times = pd.DatetimeIndex(ready_at)
    grams, crosses = np.stack(grams), np.stack(crosses)
    for day, positions, _, gate in days:
        known = (dates <= day - 2 * _DAY) & (release_times <= gate)
        ages = np.asarray((day - dates[known]) / _HALF_LIFE)
        slopes = _fit(grams[known], crosses[known], ages, feature_count)
        prediction[positions] += design[positions] @ slopes
    return prediction
