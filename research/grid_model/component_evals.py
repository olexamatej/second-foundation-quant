"""Daily component ablations with the harness gate and a frozen confirmation window."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from sf_harness.core import DatasetSplit, EvaluationOutput, RunSummary, compute_data_fingerprint
from sf_harness.evaluator import run_evaluation
from sf_harness.stats import verdict_tag
from sf_harness.strategies.grid_fit import gate_feature_cols, predict_component, specs_for

_DAY_HOURS = 24
_TIME_COL = "__delivery_utc__"
_FAMILY_ALPHA = 0.05


class GridComponentStrategy:
    """Recompute predictions from the actual frame provided by the harness."""

    def __init__(self, name: str, group_names: list[str]) -> None:
        self.name = name
        self.DEFAULTS = dict.fromkeys(group_names, False)

    def fit_predict(self, split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
        groups = [name for name in self.DEFAULTS if params[name]]
        frame = pd.concat([split.train_df, split.test_df]).drop(columns=_TIME_COL)
        # The common learner rebuilds settled lags and slices label availability at
        # each gate. The harness perturbs raw outcomes and later outlooks here.
        predictions = predict_component(frame, split.target_col, groups)
        return predictions[len(split.train_df) :]


class _ComponentProblem:
    metric_name = "negative_daily_mae"
    higher_is_better = True

    def __init__(
        self,
        train: pd.DataFrame,
        test: pd.DataFrame,
        target: str,
        phase: str,
        gate_alpha: float,
    ) -> None:
        self.name = f"grid_component_{target}_{phase}"
        self.gate_alpha = gate_alpha
        self._target = target
        self._train = train.assign(**{_TIME_COL: train.index})
        self._test = test.assign(**{_TIME_COL: test.index})
        self._known = list(gate_feature_cols(test))
        if target in self._known:
            raise ValueError(f"Outcome {target!r} cannot be a gate-known feature.")

    def load_full_data(self, allow_holdout: bool = False) -> pd.DataFrame:
        return pd.concat([self._train, self._test])

    def load_split(self, zone: str) -> DatasetSplit:
        if zone != "dev":
            raise ValueError("Component diagnostics use the harness dev zone.")
        return DatasetSplit(
            zone="dev",
            train_df=self._train,
            test_df=self._test,
            target_col=self._target,
            time_col=_TIME_COL,
            feature_cols=self._known,
            rows_per_period=_DAY_HOURS,
        )

    def score(self, split: DatasetSplit, y_pred: np.ndarray) -> EvaluationOutput:
        y_true = split.test_df[self._target].to_numpy(dtype=float, na_value=np.nan)
        if y_pred.shape != y_true.shape:
            raise ValueError(f"Expected predictions of shape {y_true.shape}, got {y_pred.shape}.")
        paired = np.isfinite(y_true)
        if not paired.any():
            raise ValueError(f"No settled outcomes for {self._target!r} in the scoring window.")
        if not np.isfinite(y_pred[paired]).all():
            raise ValueError(f"Missing {self._target!r} predictions on rows with settled outcomes.")

        dates = split.test_df.index[paired].normalize()
        errors = pd.Series(np.abs(y_true[paired] - y_pred[paired]), index=dates)
        daily = -errors.groupby(level=0, sort=False).mean()
        period_ids = daily.index.strftime("%Y-%m-%d").tolist()
        scored_hours = split.test_df.index[paired]
        timestamps = scored_hours.strftime("%Y-%m-%dT%H:%M:%SZ").tolist()
        fingerprint = compute_data_fingerprint(
            self.name, split.zone, period_ids, y_true[paired], {"timestamps": timestamps}
        )
        return EvaluationOutput(
            metric_name=self.metric_name,
            higher_is_better=self.higher_is_better,
            period_ids=period_ids,
            period_scores=daily.to_numpy(dtype=float),
            data_fingerprint=fingerprint,
            y_true=y_true[paired],
            y_pred=y_pred[paired],
            timestamps=timestamps,
        )


def _cutoff(frame: pd.DataFrame, selection_days: int) -> pd.Timestamp:
    if selection_days < 1 or frame.empty:
        raise ValueError("Expected a nonempty frame and a positive selection_days count.")
    if not isinstance(frame.index, pd.DatetimeIndex) or str(frame.index.tz) != "UTC":
        raise ValueError("The delivery index must be UTC.")
    return frame.index[0].normalize() + pd.Timedelta(days=selection_days)


def _validate_hours(frame: pd.DataFrame) -> None:
    if frame.empty or len(frame) % _DAY_HOURS:
        raise ValueError("Expected one or more complete UTC delivery days.")
    expected = pd.date_range(frame.index[0].normalize(), periods=len(frame), freq="h")
    if not frame.index.equals(expected):
        raise ValueError("Expected unique, ordered hourly timestamps on complete UTC days.")


def _run(
    problem: _ComponentProblem,
    all_groups: list[str],
    enabled: list[str],
    variant: str,
    runs_dir: Path | None,
    baseline_run_id: str | None = None,
) -> RunSummary:
    strategy = GridComponentStrategy(f"{problem.name}_{variant}", all_groups)
    summary, _ = run_evaluation(
        problem,
        strategy,
        strategy_spec="research.grid_model.component_evals:GridComponentStrategy",
        params=dict.fromkeys(enabled, True),
        baseline_run_id=baseline_run_id,
        check_causality=True,
        note=f"grid-component:{variant}",
        runs_dir=runs_dir,
    )
    return summary


def _evidence(summary: RunSummary) -> dict[str, Any]:
    result = dict(run_id=summary.run_id, daily_mae=-summary.mean_score, n_days=summary.n_periods)
    if summary.gate is None:
        return dict(result, status="BASELINE")
    gate = summary.gate
    tag = verdict_tag(gate)
    passed = gate["passed"] and tag not in {"WORSE", "NOISE"}
    return dict(
        result,
        status="PASS" if passed else "FAIL",
        delta=gate["raw_delta"],
        t=gate["t_stat"],
        t_required=gate["z_required"],
        bootstrap_lower=gate["bootstrap_p5"],
        gate_alpha=gate["alpha"],
        verdict=tag,
    )


def _write_report(outdir: Path, target: str, phase: str, report: dict[str, Any]) -> None:
    root = Path(outdir)
    root.mkdir(parents=True, exist_ok=True)
    (root / f"{target}_{phase}.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


def evaluate_component(
    x: pd.DataFrame,
    target: str,
    selection_days: int,
    outdir: Path,
    runs_dir: Path | None,
) -> tuple[list[str], dict[str, Any]]:
    """Screen each block versus the raw physics baseline and freeze the survivors.

    Dev uses one comparison per gate. Supplying alpha/number of groups to the
    adapter applies Bonferroni to the paired t critical value and also lowers the
    moving-block bootstrap percentile. When the combined candidate fails, freeze
    the highest-t passing singleton. Its predeclared order breaks ties.
    """
    cutoff = _cutoff(x, selection_days)
    sample = x.loc[: cutoff - pd.Timedelta(hours=1)]
    _validate_hours(sample)
    if len(sample) != selection_days * _DAY_HOURS:
        raise ValueError("The requested selection window extends past the available hours.")
    _, blocks = specs_for(sample, target)
    names = list(blocks)
    alpha = _FAMILY_ALPHA / max(1, len(names))
    problem = _ComponentProblem(sample.iloc[:0], sample, target, "selection", alpha)
    base = _run(problem, names, [], "raw", runs_dir)
    individual = {
        name: _evidence(_run(problem, names, [name], name, runs_dir, base.run_id))
        for name in names
    }
    frozen = [name for name in names if individual[name]["status"] == "PASS"]
    combined = None
    if len(frozen) == 1:
        combined = dict(individual[frozen[0]], groups=frozen)
    elif frozen:
        candidate = _run(problem, names, frozen, "combined", runs_dir, base.run_id)
        combined = dict(_evidence(candidate), groups=frozen)
        if combined["status"] != "PASS":
            frozen = [max(frozen, key=lambda name: individual[name]["t"])]

    report = {
        "target": target,
        "cutoff_utc_exclusive": cutoff.isoformat(),
        "baseline": _evidence(base),
        "groups": individual,
        "combined": combined,
        "frozen_groups": frozen,
    }
    _write_report(outdir, target, "selection", report)
    return frozen, report


def confirm_component(
    x: pd.DataFrame,
    target: str,
    selection_days: int,
    frozen_groups: list[str],
    outdir: Path,
    runs_dir: Path | None,
) -> dict[str, Any]:
    """Compare the frozen group set with a raw baseline on the later window."""
    cutoff = _cutoff(x, selection_days)
    _validate_hours(x)
    before = x.index < cutoff
    prior, later = x.loc[before], x.loc[~before]
    if len(prior) != selection_days * _DAY_HOURS or later.empty:
        raise ValueError("Confirmation requires complete, nonempty prior and later windows.")
    _, blocks = specs_for(prior, target)
    names = list(blocks)
    unknown = set(frozen_groups) - set(names)
    if unknown:
        raise ValueError(f"Unknown frozen groups: {sorted(unknown)}.")
    problem = _ComponentProblem(prior, later, target, "confirmation", _FAMILY_ALPHA)
    base = _run(problem, names, [], "raw", runs_dir)
    candidate = base
    if frozen_groups:
        candidate = _run(problem, names, frozen_groups, "frozen", runs_dir, base.run_id)
    report = {
        "target": target,
        "start_utc_inclusive": cutoff.isoformat(),
        "baseline": _evidence(base),
        "candidate": _evidence(candidate),
        "frozen_groups": list(frozen_groups),
    }
    _write_report(outdir, target, "confirmation", report)
    return report
