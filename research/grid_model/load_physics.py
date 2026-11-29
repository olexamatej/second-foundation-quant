"""Screen ten gate-time demand drivers and confirm the frozen recipes on the VM."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from research.grid_model.component_evals import _ComponentProblem, _evidence, _validate_hours
from sf_harness.core import DatasetSplit, EvaluationOutput, RunSummary
from sf_harness.evaluator import run_evaluation


HOURS = 24
WARMUP_DAYS = 30
SCREEN_END_DAY = 262
CONFIRMATION_DAYS = 131
ALPHA = 0.05
TARGET = "demand_mw"
PROVIDERS = {
    kind: [f"{kind}_forecaster_{i}" for i in range(1, 5)]
    for kind in ("load", "solar", "wind")
}
PANEL_COLUMNS = [
    TARGET, "solar_installed_mw", "wind_installed_mw",
    *(column for providers in PROVIDERS.values() for column in providers),
]
DRIVERS = {
    "daily_activity": {
        "definition": "Sine and cosine at one and two cycles per 24 UTC hours.",
        "variation": "Recurring intraday changes in occupancy, appliance use and production.",
        "limit": "The clock also captures other recurring schedules. Occupancy is unobserved.",
    },
    "weekend_activity": {
        "definition": "Saturday/Sunday indicator and its interaction with 07:00–18:59 UTC.",
        "variation": "Differences in average level and daytime activity between weekends and workdays.",
        "limit": "No holiday or locally timed work-shift records are available.",
    },
    "schedule_transitions": {
        "definition": "Separate Friday and Sunday 17:00–22:59 and Monday 05:00–10:59 UTC indicators.",
        "variation": "Specific hours near the switch between the workweek and weekend schedules.",
        "limit": "These windows are behavioral proxies and may miss local schedule changes.",
    },
    "winter_demand": {
        "definition": "Positive part of an annual cosine peaking on December 21, using June 21 as the opposite phase.",
        "variation": "Smooth changes in demand with the cold-half calendar.",
        "limit": "Calendar intensity can absorb other annual changes. Temperature and heating load are unobserved.",
    },
    "summer_demand": {
        "definition": "Positive part of the complementary annual cosine peaking on June 21.",
        "variation": "Smooth changes in demand with the warm-half calendar.",
        "limit": "Calendar intensity can absorb other annual changes. Temperature and cooling load are unobserved.",
    },
    "daylight_lighting": {
        "definition": "D−2 same-hour unconditional daylight probability minus the seasonal daylight probability.",
        "variation": "Seasonal changes in darkness at a given clock hour, especially at dawn and dusk.",
        "limit": "Expected daylight is inferred from generation forecasts. Location and lighting load are unobserved.",
    },
    "cloud_illumination": {
        "definition": "Relative deficit of current solar yield to its seasonal hourly normal, clipped to [−1, 1], "
                      "when the normal is at least 0.01 and daylight probability at least 0.5.",
        "variation": "Daylight forecast differences at similar clock hours and seasons.",
        "limit": "A solar yield deficit can reflect plant conditions as well as weather. Cloud and irradiance are unobserved.",
    },
    "wind_exposure": {
        "definition": "Current wind yield minus its expanding D−2 same-UTC-hour mean.",
        "variation": "Forecast wind deviations from the typical same-hour yield, independent of installed fleet size.",
        "limit": "Wind generation forecasts are affected by turbine geography and conditions. Wind at buildings is unobserved.",
    },
    "winter_wind": {
        "definition": "Wind exposure multiplied by winter intensity.",
        "variation": "Wind anomalies weighted toward the cold half of the year, consistent with infiltration or wind chill.",
        "limit": "The sign cannot isolate cold-weather building effects from correlated weather and behavior.",
    },
    "recent_load": {
        "definition": "Mean same-hour load on D−2 through D−8 minus its D−2 expanding hourly mean, plus D−2 "
                      "same-hour actual minus that seven-day mean, as two regressors.",
        "variation": "Demand persisting above or below the historical hourly norm and recent changes around that level.",
        "limit": "Lagged use summarizes many behavioral and weather conditions. It does not isolate a mechanism.",
    },
}
BASELINES = {
    "historical": "Expanding global mean of observed load through D−2, pooled across UTC hours.",
    "opening": "Same-day mean of available gate-time load providers, falling back to the expanding historical mean.",
}


def _past_hourly(values: np.ndarray, window: int | None = None) -> np.ndarray:
    """Each row is a complete day. Shift two days before any averaging."""
    lagged = pd.DataFrame(values).shift(2)
    if window is not None:
        return lagged.rolling(window, min_periods=1).mean().to_numpy()
    return lagged.expanding().mean().to_numpy()


def _yield(frame: pd.DataFrame, kind: str) -> np.ndarray:
    capacity = frame[f"{kind}_installed_mw"]
    forecast = frame[PROVIDERS[kind]].mean(axis=1)
    return (forecast / capacity.where(capacity > 0)).clip(0, 1).to_numpy().reshape(-1, HOURS)


def _seasonal_solar(solar: np.ndarray, dates: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    # A relative daily support threshold reduces sensitivity to gloomy days and
    # small near-zero provider outputs. Entirely dark/missing profiles give no envelope observations.
    peak = np.max(np.where(np.isfinite(solar), solar, 0.0), axis=1, keepdims=True)
    support = np.where(np.isfinite(solar) & (peak > 0), solar >= 0.05 * peak, np.nan)
    values = np.column_stack((solar, support))
    valid = np.isfinite(values)
    filled = np.where(valid, values, 0.0)
    normal = np.full_like(values, np.nan)
    for day in range(2, len(solar)):
        eligible = slice(0, day - 1)
        distance = np.abs(dates[day] - dates[eligible])
        annual_distance = np.minimum(distance, 365 - distance)
        weight = np.exp(-0.5 * (annual_distance / 35) ** 2)
        count = weight @ valid[eligible]
        normal[day] = (weight @ filled[eligible]) / np.where(count > 0, count, np.nan)
    return normal[:, :HOURS], normal[:, HOURS:], _past_hourly(support)


def _blocks(frame: pd.DataFrame) -> dict[str, np.ndarray]:
    clock = frame.index
    hour = clock.hour.to_numpy()
    weekday = clock.dayofweek.to_numpy()
    day_of_year = clock.dayofyear.to_numpy() - (clock.is_leap_year & (clock.month >= 3))
    daily_angle = 2 * np.pi * (hour + 0.5) / HOURS
    seasonal_cosine = np.cos(2 * np.pi * (day_of_year - 172) / 365)
    winter = np.maximum(-seasonal_cosine, 0)
    summer = np.maximum(seasonal_cosine, 0)
    weekend = weekday >= 5
    evening = (17 <= hour) & (hour < 23)
    solar = _yield(frame, "solar")
    solar_normal, daylight, daylight_average = _seasonal_solar(solar, day_of_year[::HOURS])
    daytime = (daylight >= 0.5) & (solar_normal >= 0.01)
    solar_deficit = (solar_normal - solar) / np.where(daytime, solar_normal, np.nan)
    wind = _yield(frame, "wind")
    wind_anomaly = (wind - _past_hourly(wind)).ravel()
    load = frame[TARGET].to_numpy(dtype=float).reshape(-1, HOURS)
    recent = _past_hourly(load, window=7)
    last_settled = pd.DataFrame(load).shift(2).to_numpy()
    return {
        "daily_activity": np.column_stack((
            np.cos(daily_angle), np.sin(daily_angle), np.cos(2 * daily_angle), np.sin(2 * daily_angle),
        )),
        "weekend_activity": np.column_stack((weekend, weekend & (7 <= hour) & (hour < 19))),
        "schedule_transitions": np.column_stack((
            (weekday == 4) & evening, (weekday == 6) & evening, (weekday == 0) & (5 <= hour) & (hour < 11),
        )),
        "winter_demand": winter,
        "summer_demand": summer,
        "daylight_lighting": (daylight_average - daylight).ravel(),
        "cloud_illumination": np.clip(solar_deficit, -1, 1).ravel(),
        "wind_exposure": wind_anomaly,
        "winter_wind": wind_anomaly * winter,
        "recent_load": np.column_stack(((recent - _past_hourly(load)).ravel(), (last_settled - recent).ravel())),
    }


def _baseline(frame: pd.DataFrame, mode: str) -> np.ndarray:
    actual = frame[TARGET].to_numpy(dtype=float).reshape(-1, HOURS)
    finite = np.isfinite(actual)
    daily_total = np.where(finite, actual, 0.0).sum(axis=1)
    cumulative_mw = np.r_[0.0, 0.0, np.cumsum(daily_total)[:-2]] if len(actual) >= 2 else np.zeros(len(actual))
    cumulative_hours = np.r_[0, 0, np.cumsum(finite.sum(axis=1))[:-2]] if len(actual) >= 2 else np.zeros(len(actual))
    historical = np.repeat(cumulative_mw / np.where(cumulative_hours > 0, cumulative_hours, np.nan), HOURS)
    if mode == "historical":
        return historical
    opening = frame[PROVIDERS["load"]].mean(axis=1).to_numpy()
    return np.where(np.isfinite(opening), opening, historical)


def _fit(frame: pd.DataFrame, mode: str, groups: list[str], *, explain: bool = False) -> pd.DataFrame:
    anchor = _baseline(frame, mode)
    pred = anchor.copy()
    parts: dict[str, np.ndarray] = {"anchor": anchor} if explain else {}
    if groups:
        blocks = _blocks(frame)
        matrices = [np.asarray(blocks[name], dtype=float).reshape(len(frame), -1) for name in groups]
        values = np.column_stack(matrices)
        values = np.where(np.isfinite(values), values, 0.0)
        residual = frame[TARGET].to_numpy(dtype=float) - anchor
        n_features = values.shape[1]
        penalty = np.eye(n_features)
        gram = np.zeros_like(penalty)
        cross = np.zeros(n_features)
        feature_sum = np.zeros(n_features)
        residual_sum = 0.0
        count = 0
        offsets = np.r_[0, np.cumsum([matrix.shape[1] for matrix in matrices])]
        if explain:
            parts.update({name: np.zeros(len(frame)) for name in groups})
        for start in range(2 * HOURS, len(frame), HOURS):
            released = slice(start - 2 * HOURS, start - HOURS)
            valid = np.isfinite(residual[released])
            x_known, y_known = values[released][valid], residual[released][valid]
            count += len(y_known)
            if not count:
                continue
            gram += x_known.T @ x_known
            cross += x_known.T @ y_known
            feature_sum += x_known.sum(axis=0)
            residual_sum += y_known.sum()

            mean = feature_sum / count
            centered = gram - np.outer(mean, feature_sum)
            std = np.sqrt(np.maximum(np.diag(centered) / count, 0.0))
            scale = np.where(std > 1e-8, std, 1.0)
            normalized = centered / scale[:, None] / scale
            coefficients = np.linalg.solve(normalized + penalty, (cross - mean * residual_sum) / scale) / scale
            block = slice(start, start + HOURS)
            contributions = (values[block] - mean) * coefficients
            pred[block] += contributions.sum(axis=1)
            if explain:
                for name, lo, hi in zip(groups, offsets[:-1], offsets[1:], strict=True):
                    parts[name][block] = contributions[:, lo:hi].sum(axis=1)

    bounded = np.maximum(pred, 0.0)
    if explain:
        parts["physical_floor"] = bounded - pred
    return pd.DataFrame({**parts, "prediction": bounded}, index=frame.index)


class LoadPhysicsStrategy:
    DEFAULTS = dict.fromkeys(DRIVERS, False)

    def __init__(self, name: str, mode: str) -> None:
        self.name = name
        self.mode = mode

    def fit_predict(self, split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
        frame = pd.concat([split.train_df, split.test_df])
        groups = [group for group in self.DEFAULTS if params[group]]
        return _fit(frame, self.mode, groups)["prediction"].iloc[len(split.train_df):].to_numpy()


def _run(
    problem: _ComponentProblem,
    mode: str,
    groups: list[str],
    variant: str,
    runs: Path,
    baseline_id: str | None = None,
) -> tuple[RunSummary, EvaluationOutput]:
    summary, output = run_evaluation(
        problem,
        LoadPhysicsStrategy(f"{problem.name}_{variant}", mode),
        strategy_spec="research.grid_model.load_physics:LoadPhysicsStrategy",
        params=dict.fromkeys(groups, True),
        baseline_run_id=baseline_id,
        check_causality=True,
        note=f"load-physics:{mode}:{variant}",
        runs_dir=runs,
    )
    evidence = _evidence(summary)
    print(f"{summary.run_id} {evidence['status']} {evidence.get('verdict', '')}", flush=True)
    return summary, output


def _example(
    panel: pd.DataFrame, mode: str, groups: list[str], output: EvaluationOutput, date: pd.Timestamp,
) -> dict[str, Any]:
    # Only the first confirmation day was chosen, in advance, and labels are for display.
    day_end = date + pd.Timedelta(hours=HOURS - 1)
    parts = _fit(panel.loc[:day_end], mode, groups, explain=True).loc[date:day_end]
    times = parts.index.strftime("%Y-%m-%dT%H:%M:%SZ")
    verified = pd.DataFrame({"actual": output.y_true, "prediction": output.y_pred}, index=output.timestamps)
    day = verified.reindex(times)
    np.testing.assert_allclose(day["prediction"].dropna(), parts["prediction"].to_numpy()[day["prediction"].notna()])
    missing_groups = dict.fromkeys(set(DRIVERS) - set(groups), 0.0)
    parts = parts.assign(**missing_groups)
    parts["actual"] = day["actual"].to_numpy()
    means = parts.mean().dropna().round(4).to_dict()
    return {
        "date_utc": date.date().isoformat(),
        "daily_mean_mw": means,
        "hourly_mw": json.loads(parts[["anchor", *DRIVERS, "physical_floor", "prediction", "actual"]]
                                .round(4).to_json(orient="records")),
    }


def _screen(panel: pd.DataFrame, mode: str, runs: Path) -> tuple[list[str], dict[str, Any]]:
    warmup = WARMUP_DAYS * HOURS
    screen_end = SCREEN_END_DAY * HOURS
    problem = _ComponentProblem(
        panel.iloc[:warmup], panel.iloc[warmup:screen_end], TARGET,
        f"load_physics_{mode}_screen", ALPHA / len(DRIVERS),
    )
    base, _ = _run(problem, mode, [], "baseline", runs)
    selected = {
        group: _evidence(_run(problem, mode, [group], group, runs, base.run_id)[0])
        for group in DRIVERS
    }
    retained = [group for group, evidence in selected.items() if evidence["status"] == "PASS"]
    combined = None
    if retained:
        cand, _ = _run(problem, mode, retained, "combined", runs, base.run_id)
        combined = dict(_evidence(cand), groups=retained)
        if combined["status"] != "PASS":
            retained = [max(retained, key=lambda group: selected[group]["t"])]
    return retained, {"baseline": _evidence(base), "individual": selected, "combined": combined}


def _confirm(panel: pd.DataFrame, mode: str, groups: list[str], runs: Path) -> dict[str, Any]:
    boundary = SCREEN_END_DAY * HOURS
    train, confirm = panel.iloc[:boundary], panel.iloc[boundary:]
    problem = _ComponentProblem(train, confirm, TARGET, f"load_physics_{mode}_confirmation", ALPHA)
    base, output = _run(problem, mode, [], "baseline", runs)
    candidate = base
    if groups:
        candidate, output = _run(problem, mode, groups, "frozen", runs, base.run_id)
    return {
        "baseline": _evidence(base),
        "candidate": _evidence(candidate),
        "example": _example(panel, mode, groups, output, confirm.index[0]),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study-dir", type=Path, required=True, help="Directory containing panel.parquet")
    parser.add_argument("--runs-dir", type=Path, required=True, help="Harness evidence output directory")
    args = parser.parse_args()
    panel = pd.read_parquet(args.study_dir / "panel.parquet", columns=PANEL_COLUMNS)
    _validate_hours(panel)
    if (str(panel.index.tz) != "UTC" or str(panel.index[0].date()) != "2025-07-31"
            or len(panel) != (SCREEN_END_DAY + CONFIRMATION_DAYS) * HOURS):
        raise ValueError("Expected 393 complete Round 2 UTC days starting 2025-07-31.")
    report: dict[str, Any] = {
        "target": TARGET,
        "units": "MW",
        "panel_start_utc": panel.index[0].isoformat(),
        "screen_start_utc": panel.index[WARMUP_DAYS * HOURS].isoformat(),
        "confirmation_start_utc": panel.index[SCREEN_END_DAY * HOURS].isoformat(),
        "panel_end_utc_inclusive": panel.index[-1].isoformat(),
        "zone": "dev",
        "inputs": {
            "delivery_clock": "Known at gate; labels and schedules use UTC.",
            "providers_and_installed_capacity": "Original four opening outlooks and installed MW known at gate.",
            "observed_load": "Use only complete days through D−2 for training, historical anchors and lagged inputs.",
            "renewable_yield": "Available provider mean divided by positive installed MW, clipped to [0, 1].",
            "daylight_normal": "Per-hour frequency of yield ≥5% of a day's peak, using prior days through D−2 "
                               "with a 35-day Gaussian bandwidth in circular calendar distance. The expected solar "
                               "yield uses the same weighting. The reference daylight probability uses uniform weights.",
        },
        "fit": "Daily expanding ridge on residual demand with unit penalty after historical centering and "
               "unit-variance scaling, no intercept, zero-filled unavailable deviations, and a zero lower bound.",
        "decision": "Ten comparisons per baseline at one-sided alpha 0.005. Gate the combination of passing blocks "
                    "at the same alpha. If it fails, keep the passing block with greatest t, breaking ties by "
                    "driver order. If none pass, keep the baseline. Confirm the unchanged model recipe at alpha 0.05 "
                    "using daily coefficient updates through D−2.",
        "interpretation": "Singleton gates measure predictive improvement against one anchor. Shared variation "
                          "prevents causal attribution to particular uses. The example contributions are additive MW "
                          "adjustments for the jointly fitted model and the first confirmation date.",
        "drivers": DRIVERS,
        "screens": {},
    }
    selections = {mode: _screen(panel, mode, args.runs_dir) for mode in BASELINES}
    for mode, (groups, screen) in selections.items():
        report["screens"][mode] = {
            "baseline_definition": BASELINES[mode],
            "frozen_groups": groups,
            "screen": screen,
            "confirmation": _confirm(panel, mode, groups, args.runs_dir),
        }
    path = args.study_dir / "load_physics.json"
    pending = path.with_suffix(".json.part")
    pending.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    pending.replace(path)
    print(path, flush=True)


if __name__ == "__main__":
    main()
