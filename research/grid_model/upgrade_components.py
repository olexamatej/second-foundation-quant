"""Paired harness gates for forecast components and day-ahead auction prices."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd

from research.grid_model import upgrade_demand, upgrade_thermal
from research.grid_model.component_evals import (
    _ComponentProblem,
    _DAY_HOURS,
    _FAMILY_ALPHA,
    _TIME_COL,
    _evidence,
    _validate_hours,
)
from sf_harness.core import DatasetSplit, EvaluationOutput, Strategy
from sf_harness.evaluator import run_evaluation
from sf_harness.store import load_summary


_ARCHIVE_DAYS = 500
_DEV_TRAIN_DAYS = 262
_R2_TEST_DAYS = 218
_R2_STOP = pd.Timestamp("2026-11-23", tz="UTC")
_FRESH_START = pd.Timestamp("2026-12-13", tz="UTC")
_FRESH_STOP = pd.Timestamp("2027-02-24", tz="UTC")
_R3_STOP = pd.Timestamp("2027-03-14", tz="UTC")
_PHASES = ("dev", "fresh", "r2", "r3_latest", "r3_all")


@dataclass(frozen=True)
class _Component:
    target: str
    clean: tuple[str, ...]
    production: str
    gate_inputs: tuple[str, ...]
    forecast: Callable[[pd.DataFrame], np.ndarray]
    release: str | None = None


_COMPONENTS = (
    _Component(
        "thermal_available_mw",
        ("nuclear_hat", "other_thermal_hat"),
        "production_thermal_mw",
        ("gate_utc", "thermal_announced_mw", *upgrade_thermal._NOTICE_COLUMNS),
        upgrade_thermal.forecast,
    ),
    _Component(
        "demand_mw",
        ("demand_hat",),
        "production_demand_mw",
        ("gate_utc", *upgrade_demand.OPENING_COLUMNS, *upgrade_demand.REVISION_COLUMNS),
        upgrade_demand.forecast,
        release="demand_release_utc",
    ),
)


class _UpgradeProblem(_ComponentProblem):
    def __init__(self, train: pd.DataFrame, test: pd.DataFrame, component: _Component, phase: str) -> None:
        known = [*component.clean, component.production, *component.gate_inputs]
        columns = [*known, component.target]
        if component.release is not None and component.release in train:
            columns.append(component.release)
        super().__init__(train[columns], test[columns], component.target, f"upgrade_{phase}", _FAMILY_ALPHA)
        self._known = known


class _UpgradeStrategy:
    DEFAULTS = {"upgrade": False}

    def __init__(self, name: str, component: _Component, baseline_columns: tuple[str, ...]) -> None:
        self.name = name
        self._component = component
        self._baseline_columns = baseline_columns

    def fit_predict(self, split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
        if params["upgrade"]:
            frame = pd.concat([split.train_df, split.test_df]).drop(columns=_TIME_COL)
            return self._component.forecast(frame)[len(split.train_df) :]
        values = split.test_df[list(self._baseline_columns)].to_numpy(dtype=float, na_value=np.nan)
        return values.sum(axis=1) if values.shape[1] > 1 else values[:, 0]


class _AuctionForecast:
    DEFAULTS = {"clean_da": False}

    def __init__(self, name: str) -> None:
        self.name = name

    def fit_predict(self, split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
        column = "da_hat" if params["clean_da"] else "production_da"
        return split.test_df[column].to_numpy(dtype=float, na_value=np.nan)


def _validate_delivery_index(frame: pd.DataFrame) -> None:
    if not isinstance(frame.index, pd.DatetimeIndex) or str(frame.index.tz) != "UTC":
        raise ValueError("Expected a UTC delivery DatetimeIndex.")
    if frame.index.has_duplicates or not frame.index.is_monotonic_increasing:
        raise ValueError("Expected distinct delivery timestamps in chronological order.")


def _complete_window(frame: pd.DataFrame, start: pd.Timestamp, stop: pd.Timestamp) -> pd.DataFrame:
    expected = pd.date_range(start, stop, freq="h", inclusive="left")
    window = frame.loc[start : stop - pd.Timedelta(hours=1)]
    if expected.empty or not window.index.as_unit("ns").equals(expected.as_unit("ns")):
        raise ValueError(f"Expected every UTC delivery hour from {start.date()} to {stop.date()} exclusive.")
    return window


def _split(frame: pd.DataFrame, phase: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    if phase not in _PHASES:
        raise ValueError(f"Expected one of {', '.join(_PHASES)}.")
    _validate_delivery_index(frame)
    archive_days = _DEV_TRAIN_DAYS + _R2_TEST_DAYS if phase == "r2" else _ARCHIVE_DAYS
    archive = frame.iloc[: archive_days * _DAY_HOURS]
    if len(archive) != archive_days * _DAY_HOURS:
        raise ValueError(f"Expected {archive_days} complete archive days.")
    _validate_hours(archive)
    if phase == "r2" and archive.index[-1] + pd.Timedelta(hours=1) != _R2_STOP:
        raise ValueError("Expected the Round 2 archive to end before 2026-11-23 UTC.")
    if phase in {"dev", "r2"}:
        cutoff = _DEV_TRAIN_DAYS * _DAY_HOURS
        return archive.iloc[:cutoff], archive.iloc[cutoff:]

    if archive.index[-1] >= _FRESH_START:
        raise ValueError("Archive dates must precede the fresh window.")
    if phase == "fresh":
        return archive, _complete_window(frame, _FRESH_START, _FRESH_STOP)
    if phase == "r3_latest":
        warm = _complete_window(frame, _FRESH_START, _FRESH_STOP)
        return pd.concat([archive, warm]), _complete_window(frame, _FRESH_STOP, _R3_STOP)
    return archive, _complete_window(frame, _FRESH_START, _R3_STOP)


def _run(
    problem: _UpgradeProblem,
    component: _Component,
    comparator: str,
    columns: tuple[str, ...],
    runs_dir: Path | None,
    baseline_id: str | None = None,
) -> tuple[dict[str, Any], EvaluationOutput]:
    variant = comparator if baseline_id is None else f"upgrade_vs_{comparator}"
    return _verified_run(
        problem,
        _UpgradeStrategy(f"{problem.name}_{variant}", component, columns),
        {"upgrade": baseline_id is not None},
        f"grid-component-upgrade:{variant}",
        runs_dir,
        baseline_id,
    )


def _verified_run(
    problem: _ComponentProblem,
    strategy: Strategy,
    params: dict[str, Any],
    note: str,
    runs_dir: Path | None,
    baseline_id: str | None = None,
) -> tuple[dict[str, Any], EvaluationOutput]:
    summary, output = run_evaluation(
        problem,
        strategy,
        params=params,
        baseline_run_id=baseline_id,
        check_causality=True,
        note=note,
        runs_dir=runs_dir,
    )
    saved = load_summary(summary.run_id, runs_dir=runs_dir)
    saved_baseline = None if saved["gate"] is None else saved["gate"]["baseline_run_id"]
    if saved != asdict(summary) or saved_baseline != baseline_id or not saved["causality_checked"]:
        raise ValueError(f"Saved harness evidence disagrees with run {summary.run_id}.")
    return _evidence(summary), output


def _matches_inputs(output: EvaluationOutput, test: pd.DataFrame, columns: tuple[str, ...]) -> bool:
    hours = pd.to_datetime(output.timestamps, utc=True)
    source = test.loc[hours, list(columns)].astype(float).sum(axis=1, skipna=False)
    return np.array_equal(output.y_pred, source.to_numpy())


def _evaluate(
    train: pd.DataFrame, test: pd.DataFrame, component: _Component, phase: str, runs_dir: Path | None
) -> dict[str, Any]:
    problem = _UpgradeProblem(train, test, component, phase)
    baselines, comparisons, candidates = {}, {}, {}
    parity = {"canonical_summaries": True}
    for comparator, columns in (("clean", component.clean), ("production", (component.production,))):
        baselines[comparator], baseline_output = _run(problem, component, comparator, columns, runs_dir)
        baseline_id = baselines[comparator]["run_id"]
        comparisons[comparator], candidates[comparator] = _run(
            problem, component, comparator, columns, runs_dir, baseline_id
        )
        parity[f"{comparator}_baseline_predictions"] = _matches_inputs(baseline_output, test, columns)

    clean_output, production_output = candidates["clean"], candidates["production"]
    parity["candidate_predictions"] = (
        clean_output.timestamps == production_output.timestamps
        and np.array_equal(clean_output.y_pred, production_output.y_pred)
    )
    parity["candidate_scores"] = (
        clean_output.data_fingerprint == production_output.data_fingerprint
        and clean_output.period_ids == production_output.period_ids
        and np.array_equal(clean_output.period_scores, production_output.period_scores)
    )
    if not all(parity.values()):
        raise ValueError(f"Failed forecast or score parity for {component.target}: {parity}.")
    return {
        "qualified": all(evidence["status"] == "PASS" for evidence in comparisons.values()),
        "baselines": baselines,
        "comparisons": comparisons,
        "parity": parity,
    }


def _window(frame: pd.DataFrame) -> dict[str, str]:
    return {
        "start_utc": frame.index[0].isoformat(),
        "stop_utc_exclusive": (frame.index[-1] + pd.Timedelta(hours=1)).isoformat(),
    }


def _write_json(outdir: Path | str, filename: str, report: dict[str, Any]) -> None:
    root = Path(outdir)
    root.mkdir(parents=True, exist_ok=True)
    (root / filename).write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def run_components(
    frame: pd.DataFrame, outdir: Path | str, runs_dir: Path | str | None, phase: str
) -> dict[str, Any]:
    """Run the explicit phase and write a report linked to the saved harness runs."""
    train, test = _split(frame, phase)
    run_path = None if runs_dir is None else Path(runs_dir)
    report = {
        "phase": phase,
        "train_window": _window(train),
        "test_window": _window(test),
        "targets": {
            component.target: _evaluate(train, test, component, phase, run_path)
            for component in _COMPONENTS
        },
    }
    _write_json(outdir, f"{phase}_upgrades.json", report)
    return report


def qualify_substitutions(dev_report: dict[str, Any], r2_report: dict[str, Any]) -> dict[str, bool]:
    """Allow a component substitution only after both registered gates pass."""
    if dev_report["phase"] != "dev" or r2_report["phase"] != "r2":
        raise ValueError("Component substitutions require the dev and r2 reports.")
    return {
        component.target: (
            dev_report["targets"][component.target]["qualified"] is True
            and r2_report["targets"][component.target]["qualified"] is True
        )
        for component in _COMPONENTS
    }


def _evaluate_auction(test: pd.DataFrame, phase: str, runs_dir: Path | None) -> dict[str, Any]:
    test = test[["da_hat", "production_da", "da"]]
    problem = _ComponentProblem(test.iloc[:0], test, "da", f"auction_{phase}", _FAMILY_ALPHA)
    problem._known = ["da_hat", "production_da"]
    baseline, baseline_output = _verified_run(
        problem,
        _AuctionForecast(f"{problem.name}_production"),
        {"clean_da": False},
        "grid-auction-da:production",
        runs_dir,
    )
    comparison, clean_output = _verified_run(
        problem,
        _AuctionForecast(f"{problem.name}_clean"),
        {"clean_da": True},
        "grid-auction-da:clean_vs_production",
        runs_dir,
        baseline["run_id"],
    )
    parity = {
        "canonical_summaries": True,
        "production_predictions": _matches_inputs(baseline_output, test, ("production_da",)),
        "clean_predictions": _matches_inputs(clean_output, test, ("da_hat",)),
    }
    if not all(parity.values()):
        raise ValueError(f"Failed auction forecast parity for {phase}: {parity}.")
    return {
        "test_window": _window(test),
        "baseline": baseline,
        "clean_vs_production": comparison,
        "parity": parity,
    }


def run_auction(frame: pd.DataFrame, outdir: Path | str, runs_dir: Path | str | None) -> dict[str, Any]:
    """Compare the two gate-time day-ahead price forecasts on the Round 3 windows."""
    _validate_delivery_index(frame)
    run_path = None if runs_dir is None else Path(runs_dir)
    round3 = _complete_window(frame, _FRESH_START, _R3_STOP)
    fresh = round3.index < _FRESH_STOP
    windows = {"fresh": round3.loc[fresh], "r3_latest": round3.loc[~fresh], "r3_all": round3}
    report = {
        "target": "da",
        "metric": "day_ahead_price_daily_mae_eur_per_mwh",
        "phases": {
            phase: _evaluate_auction(test, phase, run_path)
            for phase, test in windows.items()
        },
    }
    _write_json(outdir, "r3_auction.json", report)
    return report
