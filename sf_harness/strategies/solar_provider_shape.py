"""Test provider 4's incremental solar timing while preserving daily energy."""

from dataclasses import replace
from datetime import date
from functools import cache
import hashlib
import json
import os
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from bot import _v2_core, solar_geometry, strategy_v2, strategy_v2rd
from bot.features import PROVIDERS
from sf_harness.core import harness_home
from sf_harness.market_index import connect
from sf_harness.problems.live_market import PRICE, SETTLEMENT, Gate
from sf_harness.problems.thermal_live_replay import ThermalLiveReplay
from sf_harness.strategies.live_bots import BotOrders

START = date(2026, 2, 10)
TRAIN_START = date(2025, 8, 1)
TRAIN_STOP = date(2026, 2, 8)
CORRECTION = "_provider4_solar_shape_eur"
ORACLE_CORRECTION = "oracle_shape_correction_eur"
ACTUAL = "realised_solar_shape_mw"
DIRECTION = "provider4_shape_direction_mw"


def normalize_shape(values, daylight, total):
    cropped = np.where(daylight, np.maximum(values, 0.0), 0.0)
    energy = cropped.sum()
    return cropped * (total / energy) if energy > 0 else None


def native_and_provider(context):
    """Compute the same full-feed solar head used by the native structural predictor."""
    brief = context.brief
    if not brief.get("_forecasts") or "_notices" not in brief:
        return None
    hours = pd.DatetimeIndex(pd.to_datetime(brief["products"], utc=True))
    try:
        day = strategy_v2.day_frame(brief, context.spreads)
    except (KeyError, TypeError, ValueError):
        # These gates cannot reach the native full-feed structural path.
        return None
    if (day is None or not hours.equals(pd.DatetimeIndex(day["delivery_utc"]))
            or not all(col in day and day[col].notna().all() for col in _v2_core.EXTRA_COLS)):
        return None
    cutoff = min(strategy_v2._gate(brief).value, int(_v2_core.training_arrays()["t"].max()) + 1)
    model = _v2_core.fitted(cutoff, True, strategy_v2.LAM)
    providers = day[[f"solar_{p}" for p in PROVIDERS]].to_numpy(float)
    daylight = (providers > 0).any(axis=1)
    native = solar_geometry.v2_forecast_mw(day, model)
    if not np.isfinite(native).all() or not np.isfinite(providers).all():
        return None
    native = np.where(daylight, np.maximum(native, 0.0), 0.0)
    # The projection defines a physical comparator. Only its zero-sum timing
    # delta reaches the native book. Its baseline level and profile stay in place.
    provider = normalize_shape(providers[:, -1], daylight, native.sum())
    if provider is None or native.sum() <= 0:
        return None
    return hours, daylight, native, provider - native, solar_geometry.price_per_gw(model) / 1000


def released_solar(payload, products):
    values = {}
    hour = pd.Timedelta(hours=1)
    for row in json.loads(payload).get("realised_fundamentals", ()):
        start = pd.Timestamp(row["delivery_start"])
        end = pd.Timestamp(row["delivery_end"])
        value = row.get("solar_mw")
        if row.get("realised_available") and end == start + hour and value is not None and np.isfinite(value):
            values[start] = float(value)
    if any(t not in values for t in products):
        return None
    return np.array([values[t] for t in products])


def training_and_scored_releases(db, snapshot, split):
    game, rev = snapshot["game"], snapshot["revision"]
    first_round = snapshot["rounds"][0][0]
    cutoff, = db.execute(
        "SELECT first_seen_utc FROM briefs WHERE game_id=? AND history_revision=? AND round_id=?",
        (game, rev, first_round),
    ).fetchone()
    known = {}
    for row in db.execute(
        "SELECT delivery_day, source_round_id, available, complete, voided_by, payload_json FROM releases"
        " WHERE game_id=? AND history_revision=? AND delivery_day>=? AND delivery_day<? AND first_seen_utc<=?"
        " ORDER BY first_seen_utc, id",
        (game, rev, str(TRAIN_START), str(TRAIN_STOP), cutoff),
    ):
        known[row["delivery_day"]] = row
    opened = {}
    for row in db.execute(
        "SELECT delivery_day, round_id, payload_json FROM briefs"
        " WHERE game_id=? AND history_revision=? AND delivery_day>=? AND delivery_day<? AND first_seen_utc<=?",
        (game, rev, str(TRAIN_START), str(TRAIN_STOP), cutoff),
    ):
        captured = json.loads(row["payload_json"])
        if not captured.get("voided_by"):
            opened[(row["delivery_day"], row["round_id"])] = captured
    # load_replay's warm-up contexts come from the current official round. Use
    # the same opening round ID for each as-of training release.
    training = {}
    for context in split.train_df.gate:
        brief = context.brief
        day = str(brief["delivery_day"])
        row = known.get(day)
        if not row or not row["available"] or not row["complete"] or row["voided_by"] is not None:
            continue
        captured = opened.get((day, row["source_round_id"]))
        if (captured and captured["simulated_gate_at"] == brief["simulated_gate_at"]
                and captured.get("outlook") == brief.get("outlook")
                and tuple(pd.to_datetime(captured["products"], utc=True))
                == tuple(pd.to_datetime(brief["products"], utc=True))):
            training[day] = context, row["payload_json"]
    scored = []
    for rid, _, version in snapshot["rounds"]:
        row = db.execute(
            "SELECT payload_json FROM releases WHERE game_id=? AND history_revision=?"
            " AND source_round_id=? AND data_version=? AND available AND complete AND voided_by IS NULL"
            " ORDER BY id DESC LIMIT 1",
            (game, rev, rid, version),
        ).fetchone()
        scored.append(row[0] if row else None)
    return training, scored


def labels(physical, payload):
    if physical is None or payload is None:
        return None
    hours, daylight, native, _, _ = physical
    solar = released_solar(payload, hours)
    if solar is None:
        return None
    profile = normalize_shape(solar, daylight, native.sum())
    return None if profile is None else profile - native


@cache
def prepare_replay(path, snapshot_key):
    split, snapshot = _base_split(path)
    with connect(path) as db:
        db.execute("BEGIN")
        training, settled = training_and_scored_releases(db, snapshot, split)

    dot = norm = 0.0
    count = 0
    for context, payload in training.values():
        physical = native_and_provider(context)
        target = labels(physical, payload)
        if target is None:
            continue
        direction = physical[3]
        dot += float(direction @ target)
        norm += float(direction @ direction)
        count += 1
    if not count or norm <= 0:
        raise ValueError("No verified provider-4 training variation available at the cutoff")
    weight = float(np.clip(dot / norm, 0.0, 1.0))

    contexts = []
    features, targets, oracle = [], [], []
    for context, payload in zip(split.test_df.gate.iloc[::24], settled, strict=True):
        physical = native_and_provider(context)
        target = labels(physical, payload)
        direction = np.zeros(24) if physical is None else physical[3]
        conversion = 0.0 if physical is None else physical[4]
        contexts.append(Gate(dict(context.brief, **{CORRECTION: (weight * conversion * direction).tolist()}),
                             context.spreads))
        features.extend(direction)
        targets.extend(np.full(24, np.nan) if target is None else target)
        oracle.extend(np.full(24, np.nan) if target is None else conversion * target)
    frame = split.test_df.copy()
    frame.loc[frame.index[::24], "gate"] = pd.Series(contexts, index=frame.index[::24], dtype=object)
    frame[DIRECTION] = features
    frame[ACTUAL] = targets
    frame[ORACLE_CORRECTION] = oracle
    digest = hashlib.sha256()
    for context in [*split.train_df.gate, *contexts]:
        digest.update(json.dumps(context.brief, sort_keys=True, default=str).encode())
        digest.update(pd.util.hash_pandas_object(context.spreads, index=False).to_numpy().tobytes())
    digest.update(pd.util.hash_pandas_object(frame[[ACTUAL, ORACLE_CORRECTION]], index=False).to_numpy().tobytes())
    snapshot.pop("sqlite_sha256")
    snapshot.update(replay_gate_sha256=digest.hexdigest(), training_days=count, shape_weight=weight)
    return replace(split, test_df=frame, feature_cols=[*split.feature_cols, DIRECTION]), snapshot


def _base_split(path):
    from sf_harness.problems.thermal_live_replay import STOP, live_split

    split, snapshot = live_split(path, START, STOP, True)
    return split, dict(snapshot)


class SolarProviderShapeReplay(ThermalLiveReplay):
    def __init__(self):
        super().__init__("solar_provider_shape_live", START)

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("Solar timing replay is dev-only")
        path = Path(os.environ.get("SF_MARKET_DB", harness_home() / "data/market_index/live.sqlite3")).resolve()
        split, self.snapshot = prepare_replay(path, path.stat().st_mtime_ns)
        return split

    def score(self, split, orders):
        result = super().score(split, orders)
        frame = split.test_df
        target = frame[ACTUAL].to_numpy()
        known = np.isfinite(target)
        if not known.any():
            raise ValueError("No scored solar shapes match the pinned settlements")
        weight = self.snapshot["shape_weight"]
        direction = frame[DIRECTION].to_numpy()
        spread = (frame[SETTLEMENT] - frame[PRICE]).to_numpy()
        perfect = np.where(spread > 0, spread * frame.buy_cap, -spread * frame.sell_cap)
        pnl = np.array(result.hourly_results["pnl_eur"]).reshape(-1, 24)
        return replace(result, extra_metrics=dict(result.extra_metrics,
            oracle_PnL=float(perfect.sum()), shape_training_days=float(self.snapshot["training_days"]),
            shape_scored_days=float(known[::24].sum()), provider4_shape_weight=weight,
            physical_native_RMSE_MW=float(np.sqrt(np.mean(target[known] ** 2))),
            physical_provider4_RMSE_MW=float(np.sqrt(np.mean((target[known] - weight * direction[known]) ** 2))),
            daylight_PnL=float(pnl[:, 6:20].sum()),
        ))


class SolarProviderShape(BotOrders):
    DEFAULTS = {"provider4_shape": False}
    name = "solar_provider4_shape"

    def __init__(self):
        super().__init__("active")
        self.name = type(self).name

    def fit_predict(self, split, params):
        if not params["provider4_shape"]:
            return super().fit_predict(split, params)
        book = strategy_v2rd.book

        def adjusted_book(brief, prediction, shift):
            delta = brief.get(CORRECTION)
            if delta is None or len(delta) != len(prediction):
                return book(brief, prediction, shift)
            products = pd.to_datetime(brief["products"], utc=True)
            by_hour = pd.Series(delta, index=products)
            adjustment = prediction["delivery_utc"].map(by_hour)
            if adjustment.isna().any():
                return book(brief, prediction, shift)
            return book(brief, prediction.assign(s_hat=prediction.s_hat + adjustment), shift)

        with patch.object(strategy_v2rd, "book", adjusted_book):
            return super().fit_predict(split, params)


class SolarProviderShapeOracle(SolarProviderShape):
    name = "solar_provider4_shape_oracle"
    ORACLE = True

    def fit_predict(self, split, params):
        blocks = split.test_df.copy()
        first = blocks.index[::24]
        truth = blocks[ORACLE_CORRECTION].to_numpy().reshape(-1, 24)
        contexts = [Gate(dict(c.brief, **{CORRECTION: delta.tolist()}), c.spreads)
                    for c, delta in zip(blocks.loc[first, "gate"], truth, strict=True)]
        blocks.loc[first, "gate"] = pd.Series(contexts, index=first, dtype=object)
        return super().fit_predict(replace(split, test_df=blocks), {"provider4_shape": True})


STRATEGY = SolarProviderShape()
ORACLE = SolarProviderShapeOracle()
