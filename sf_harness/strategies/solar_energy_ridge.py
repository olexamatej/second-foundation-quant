"""Predict total delivery-day solar errors directly from opening forecast runs."""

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
from sf_harness.problems.thermal_live_replay import STOP, ThermalLiveReplay, live_split
from sf_harness.strategies.live_bots import BotOrders
from sf_harness.strategies.solar_provider_shape import (
    START,
    _base_split,
    released_solar,
    training_and_scored_releases,
)

CORRECTION = "_solar_daily_energy_adjustment"
ORACLE = "realised_solar_daily_adjustment"
NATIVE = "native_solar_mwh"
PREDICTED = "predicted_solar_mwh"
REALIZED = "realised_solar_mwh"
BIAS = "bias_solar_mwh"
FEATURES = ["native_capacity_factor", *(f"{p}_daily_level" for p in PROVIDERS),
            *(f"{p}_daily_revision" for p in PROVIDERS)]
PENALTIES = (0.05, 0.20, 0.80)
FRESH_START = date(2026, 4, 25)
FRESH_STOP = date(2026, 6, 25)
EXTENDED_STOP = date(2026, 11, 4)


def opening_energy(context):
    brief = context.brief
    if not brief.get("_forecasts") or "_notices" not in brief:
        return None
    try:
        day = strategy_v2.day_frame(brief, context.spreads)
    except (KeyError, TypeError, ValueError):
        return None
    hours = pd.DatetimeIndex(pd.to_datetime(brief["products"], utc=True))
    if (day is None or not hours.equals(pd.DatetimeIndex(day["delivery_utc"]))
            or not all(col in day and day[col].notna().all() for col in _v2_core.EXTRA_COLS)):
        return None
    provider_cols = [f"solar_{p}" for p in PROVIDERS]
    latest = day[provider_cols].to_numpy(float)
    earlier = day[[f"{name}_l9" for name in provider_cols]].to_numpy(float)
    capacity = day["solar_installed_mw"].to_numpy(float)
    if not all(np.isfinite(a).all() for a in (latest, earlier, capacity)) or (capacity <= 0).any():
        return None
    cutoff = min(strategy_v2._gate(brief).value, int(_v2_core.training_arrays()["t"].max()) + 1)
    model = _v2_core.fitted(cutoff, True, strategy_v2.LAM)
    daylight = (latest > 0).any(axis=1)
    native = solar_geometry.v2_forecast_mw(day, model)
    if not np.isfinite(native).all():
        return None
    native = np.where(daylight, np.clip(native, 0.0, capacity), 0.0)
    energy = native.sum()
    if not energy > 0:
        return None
    scale = np.concatenate(([energy / capacity.sum()], latest.sum(axis=0) / energy - 1,
                            (latest - earlier).sum(axis=0) / energy))
    return hours, native, scale, solar_geometry.price_per_gw(model) / 1000


def daily_label(info, payload):
    if info is None or payload is None:
        return np.nan
    reading = released_solar(payload, info[0])
    return float(reading.sum()) if reading is not None else np.nan


def weighted_ridge(features, relative_error, energy, penalty):
    weights = np.square(energy) / np.mean(np.square(energy))
    center = np.average(features, axis=0, weights=weights)
    scale = np.sqrt(np.average(np.square(features - center), axis=0, weights=weights))
    scale = np.where(scale > 0, scale, 1.0)
    x = (features - center) / scale
    intercept = np.average(relative_error, weights=weights)
    beta = np.linalg.solve(x.T @ (weights[:, None] * x) + penalty * len(x) * np.eye(x.shape[1]),
                           x.T @ (weights * (relative_error - intercept)))
    return center, scale, float(intercept), beta


def predict_relative(model, features):
    center, scale, intercept, beta = model
    return np.maximum(-1.0, intercept + (features - center) / scale @ beta)


def train_energy_head(examples):
    features, energy, actual = map(np.asarray, zip(*examples, strict=True))
    relative_error = actual / energy - 1.0
    # Four chronological validation blocks, with the first half available for fitting.
    cuts = np.linspace(len(examples) // 2, len(examples), 5, dtype=int)
    loss = []
    for penalty in PENALTIES:
        errors = []
        for start, stop in zip(cuts[:-1], cuts[1:], strict=True):
            model = weighted_ridge(features[:start], relative_error[:start], energy[:start], penalty)
            prediction = energy[start:stop] * (1.0 + predict_relative(model, features[start:stop]))
            errors.extend(np.square(actual[start:stop] - prediction))
        loss.append(np.mean(errors))
    selected = PENALTIES[int(np.argmin(loss))]
    return weighted_ridge(features, relative_error, energy, selected), selected


@cache
def frozen_fit(path, version):
    split, snapshot = _base_split(path)
    with connect(path) as db:
        db.execute("BEGIN")
        training, settled = training_and_scored_releases(db, snapshot, split)
    examples = []
    for day in sorted(training):
        context, payload = training[day]
        info = opening_energy(context)
        target = daily_label(info, payload)
        if np.isfinite(target):
            examples.append((info[2], info[1].sum(), target))
    if len(examples) < 50:
        raise ValueError("Fewer than 50 complete matched solar training days")
    model, penalty = train_energy_head(examples)
    digest = hashlib.sha256()
    for value in model:
        digest.update(np.round(np.asarray(value, dtype=np.float64), 12).tobytes())
    return split, snapshot, settled, model, penalty, len(examples), digest.hexdigest()[:12]


def verify_opening_vintage(context):
    # Prevent later backfilled provider values from silently replacing the opening snapshot.
    from bot.features import gate_inputs, TECHS
    from bot._v1_core import outlook_from_brief

    brief = context.brief
    forecasts = brief.get("_forecasts")
    if not forecasts:
        return False
    products = pd.DatetimeIndex(pd.to_datetime(brief["products"], utc=True))
    actual = outlook_from_brief(brief)
    if actual is None or not products.isin(actual.index).all():
        return False
    inputs = gate_inputs(products, forecasts, brief.get("_notices", []))
    columns = [f"{tech}_{provider}" for tech in TECHS for provider in PROVIDERS]
    latest = inputs.reindex(index=products, columns=[f"{name}_l1" for name in columns])
    opening = actual.reindex(index=products, columns=columns)
    return bool(np.allclose(latest.to_numpy(), opening.to_numpy(), atol=0.1, rtol=0))


@cache
def build_panel(path, version, start, stop):
    split, snapshot, settled, model, penalty, training_days, model_id = frozen_fit(path, version)
    snapshot = dict(snapshot)
    if start != START:
        # The new window changes only the scored dates and the intervening bot
        # warm-up. Training labels and their receipt cutoff stay pinned.
        split, fresh = live_split(path, start, stop, True)
        snapshot = dict(fresh)
        with connect(path) as db:
            db.execute("BEGIN")
            _, settled = training_and_scored_releases(db, snapshot, split)
        snapshot["captured_days"] = len(snapshot["rounds"])
        eligible = np.array([verify_opening_vintage(c) for c in split.test_df.gate.iloc[::24]])
        if eligible.sum() < 14:
            raise ValueError(f"Only {eligible.sum()} complete later dates match their opening forecast vintages")
        split = replace(split, test_df=split.test_df.loc[np.repeat(eligible, 24)].reset_index(drop=True))
        snapshot["rounds"] = [r for r, ok in zip(snapshot["rounds"], eligible, strict=True) if ok]
        settled = [r for r, ok in zip(settled, eligible, strict=True) if ok]
        snapshot["scored_days_with_feed"] = int(eligible.sum())

    contexts = []
    rows = []
    for context, payload in zip(split.test_df.gate.iloc[::24], settled, strict=True):
        info = opening_energy(context)
        actual = daily_label(info, payload)
        if info is None:
            contexts.append(context)
            rows.extend(np.full((24, 5 + len(FEATURES)), np.nan))
            continue
        _, native, features, sensitivity = info
        energy = native.sum()
        relative_delta = float(predict_relative(model, features))
        expected = energy * (1.0 + relative_delta)
        bias = energy * (1.0 + max(-1.0, model[2]))
        correction = sensitivity * relative_delta * native
        exact = sensitivity * (actual / energy - 1.0) * native
        contexts.append(Gate(dict(context.brief, **{CORRECTION: correction.tolist()}), context.spreads))
        rows.extend(np.column_stack([exact, np.tile([energy, expected, bias, actual, *features], (24, 1))]))
    frame = split.test_df.copy()
    frame.loc[frame.index[::24], "gate"] = pd.Series(contexts, index=frame.index[::24], dtype=object)
    columns = [ORACLE, NATIVE, PREDICTED, BIAS, REALIZED, *FEATURES]
    frame[columns] = np.asarray(rows)

    digest = hashlib.sha256()
    for context in [*split.train_df.gate, *contexts]:
        digest.update(json.dumps(context.brief, sort_keys=True, default=str).encode())
        digest.update(pd.util.hash_pandas_object(context.spreads, index=False).to_numpy().tobytes())
    digest.update(pd.util.hash_pandas_object(frame[columns], index=False).to_numpy().tobytes())
    snapshot.pop("sqlite_sha256")
    snapshot.update(replay_gate_sha256=digest.hexdigest(), energy_training_days=training_days, penalty=penalty,
                    model_id=model_id)
    known_columns = [NATIVE, PREDICTED, BIAS, *FEATURES]
    return replace(split, test_df=frame, feature_cols=[*split.feature_cols, *known_columns]), snapshot


class SolarEnergyReplay(ThermalLiveReplay):
    def __init__(self, fresh=False, *, extended=False):
        if extended:
            name, start, stop = "solar_energy_ridge_extended", FRESH_STOP, EXTENDED_STOP
        elif fresh:
            name, start, stop = "solar_energy_ridge_later", FRESH_START, FRESH_STOP
        else:
            name, start, stop = "solar_energy_ridge_live", START, STOP
        super().__init__(name, start)
        self.stop = stop

    def load_split(self, zone):
        if zone != "dev":
            raise ValueError("Daily solar replay is dev-only")
        path = Path(os.environ.get("SF_MARKET_DB", harness_home() / "data/market_index/live.sqlite3")).resolve()
        split, self.snapshot = build_panel(path, path.stat().st_mtime_ns, self.start, self.stop)
        return split

    def score(self, split, orders):
        result = super().score(split, orders)
        frame = split.test_df
        daily = frame.iloc[::24].dropna(subset=[NATIVE, PREDICTED, BIAS, REALIZED])
        if daily.empty:
            raise ValueError("No scored energy labels in the pinned window")
        spread = frame[SETTLEMENT] - frame[PRICE]
        perfect = np.where(spread > 0, spread * frame.buy_cap, -spread * frame.sell_cap)
        metrics = {f"{label}_daily_rmse_mwh": float(np.sqrt(np.mean((daily[REALIZED] - daily[col]) ** 2)))
                   for label, col in (("native", NATIVE), ("constant_bias", BIAS), ("ridge", PREDICTED))}
        for label, col in (("native", NATIVE), ("ridge", PREDICTED)):
            error = daily[col] - daily[REALIZED]
            metrics.update({f"{label}_forecast_sd_mwh": float(daily[col].std()),
                            f"{label}_error_sd_mwh": float(error.std()),
                            f"{label}_mean_error_mwh": float(error.mean()),
                            f"{label}_abs_error_p90_mwh": float(error.abs().quantile(.9))})
        pnl = np.asarray(result.period_scores)
        cap = frame[["buy_cap", "sell_cap"]].max(axis=1).iloc[::24]
        from bot import strategy

        effective = float(strategy.QMAX_MW) if strategy.QMAX_MW is not None else float(cap.max())
        cap_metrics = {}
        for limit in cap.unique():
            selected = cap.eq(limit)
            physical = daily.loc[daily.index.intersection(cap.index[selected])]
            if physical.empty:
                continue
            tag = f"cap_{limit:g}mw"
            cap_metrics.update({
                f"{tag}_days": float(selected.sum()),
                f"{tag}_mean_pnl": float(pnl[selected.to_numpy()].mean()),
                f"{tag}_native_rmse_mwh": float(np.sqrt(np.mean((physical[REALIZED] - physical[NATIVE]) ** 2))),
                f"{tag}_ridge_rmse_mwh": float(np.sqrt(np.mean((physical[REALIZED] - physical[PREDICTED]) ** 2))),
            })
        effective_perfect = np.where(spread > 0, spread * frame.buy_cap.clip(upper=effective),
                                    -spread * frame.sell_cap.clip(upper=effective))
        return replace(result, extra_metrics=dict(
            result.extra_metrics, **metrics, oracle_PnL=float(perfect.sum()),
            **cap_metrics, native_order_ceiling_mw=effective,
            oracle_effective_cap_PnL=float(effective_perfect.sum()),
            requested_days=float((self.stop - self.start).days),
            captured_days=float(self.snapshot.get("captured_days", len(result.period_ids))),
            daily_solar_label_days=float(len(daily)), training_days=float(self.snapshot["energy_training_days"]),
            ridge_penalty=float(self.snapshot["penalty"]),
            frozen_fit_id=float(int(self.snapshot["model_id"], 16)),
            daily_pnl_sd_eur=float(pnl.std(ddof=1)),
            downside_daily_rms_eur=float(np.sqrt(np.mean(np.minimum(pnl, 0.0) ** 2))),
            days_at_60_mw=float(cap.eq(60).sum()),
            days_at_180_mw=float(cap.eq(180).sum()),
            daylight_PnL=float(np.asarray(result.hourly_results["pnl_eur"]).reshape(-1, 24)[:, 6:20].sum()),
        ))


class SolarDailyEnergyRidge(BotOrders):
    DEFAULTS = {"solar_energy_head": False}
    name = "solar_daily_energy_ridge"

    def __init__(self):
        super().__init__("active")
        self.name = type(self).name

    def fit_predict(self, split, params):
        if not params["solar_energy_head"]:
            return super().fit_predict(split, params)

        native_book = strategy_v2rd.book

        def adjusted_book(brief, prediction, shift):
            adjustment = brief.get(CORRECTION)
            if adjustment is None:
                return native_book(brief, prediction, shift)
            products = pd.to_datetime(brief["products"], utc=True)
            delta = prediction["delivery_utc"].map(pd.Series(adjustment, index=products))
            if delta.isna().any():
                return native_book(brief, prediction, shift)
            return native_book(brief, prediction.assign(s_hat=prediction.s_hat + delta), shift)

        with patch.object(strategy_v2rd, "book", adjusted_book):
            return super().fit_predict(split, params)


class SolarDailyEnergyOracle(SolarDailyEnergyRidge):
    ORACLE = True
    name = "solar_daily_energy_oracle"

    def fit_predict(self, split, params):
        frame = split.test_df.copy()
        first = frame.index[::24]
        truth = frame[ORACLE].to_numpy().reshape(-1, 24)
        contexts = [Gate(dict(c.brief, **{CORRECTION: delta.tolist()}), c.spreads)
                    for c, delta in zip(frame.loc[first, "gate"], truth, strict=True)]
        frame.loc[first, "gate"] = pd.Series(contexts, index=first, dtype=object)
        return super().fit_predict(replace(split, test_df=frame), {"solar_energy_head": True})


STRATEGY = SolarDailyEnergyRidge()
ORACLE_STRATEGY = SolarDailyEnergyOracle()
