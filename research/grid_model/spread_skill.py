"""Score the frozen spread forecasts on the registered 70-day forward window."""

import argparse
import json
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from research.grid_model import spread_calibration
from research.grid_model.component_evals import _ComponentProblem, _FAMILY_ALPHA, _TIME_COL, _evidence
from sf_harness.core import DatasetSplit, EvaluationOutput, RunSummary, compute_data_fingerprint
from sf_harness.evaluator import run_evaluation
from sf_harness.store import load_summary
from sf_harness.strategies.grid_fit import TARGET_HATS


_START = pd.Timestamp("2027-03-14", tz="UTC")
_STOP = pd.Timestamp("2027-05-23", tz="UTC")
_FIRST_180_MW_DAY = pd.Timestamp("2026-11-23", tz="UTC")
_TARGET = "realized_spread_eur_mwh"
_GATE_COLUMNS = ("gate_utc", "buy_cap", "sell_cap", "da_hat", "settlement_hat", TARGET_HATS["fossil_cleared_mw"])
_PRICE_COLUMNS = ("da", "settlement")
_ARMS = (
    ("raw", {}),
    ("calibrated", {"calibrated_spread": True}),
    ("calibrated_fossil", {"calibrated_spread": True, "fossil_shape": True}),
)


class _SpreadForecast:
    DEFAULTS = {"calibrated_spread": False, "fossil_shape": False}

    def __init__(self, arm: str) -> None:
        self.name = f"grid_spread_skill_{arm}"

    def fit_predict(self, split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
        if not params["calibrated_spread"]:
            return (split.test_df["settlement_hat"] - split.test_df["da_hat"]).to_numpy(dtype=float)
        frame = pd.concat([split.train_df, split.test_df]).drop(columns=_TIME_COL)
        predictions = spread_calibration.forecast(frame, include_fossil=params["fossil_shape"])
        return predictions[len(split.train_df) :]


class _SpreadSignProblem(_ComponentProblem):
    metric_name = "daily_spread_sign_hit_rate"

    def score(self, split: DatasetSplit, y_pred: np.ndarray) -> EvaluationOutput:
        paired = super().score(split, y_pred)
        eligible = paired.y_true != 0.0
        if not eligible.any():
            raise ValueError("No nonzero realized spreads in the scoring window.")
        observed = paired.y_true[eligible]
        predicted = paired.y_pred[eligible]
        timestamps = np.asarray(paired.timestamps)[eligible].tolist()
        dates = pd.to_datetime(timestamps, utc=True).normalize()
        hits = np.where(predicted == 0.0, 0.5, np.sign(predicted) == np.sign(observed))
        daily = pd.Series(hits, index=dates).groupby(level=0, sort=False).mean()
        period_ids = daily.index.strftime("%Y-%m-%d").tolist()
        fingerprint = compute_data_fingerprint(
            self.name, split.zone, period_ids, observed, {"timestamps": timestamps}
        )
        return replace(
            paired,
            period_ids=period_ids,
            period_scores=daily.to_numpy(dtype=float),
            data_fingerprint=fingerprint,
            y_true=observed,
            y_pred=predicted,
            timestamps=timestamps,
            extra_metrics={"pooled_sign_hit_rate": float(hits.mean()), "eligible_hours": int(hits.size)},
        )


def _split(panel: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    frame = pd.read_parquet(
        panel,
        columns=[*_GATE_COLUMNS, *_PRICE_COLUMNS],
        filters=[("delivery_utc", "<", _STOP.to_pydatetime())],
    )
    index = frame.index
    if not isinstance(index, pd.DatetimeIndex) or str(index.tz) != "UTC" or index.empty:
        raise ValueError("Expected a nonempty panel with a UTC delivery index.")
    if index[0] > _FIRST_180_MW_DAY:
        raise ValueError("The panel must include the complete calibration prefix from 2026-11-23.")
    expected = pd.date_range(index[0].normalize(), _STOP, inclusive="left", freq="h", unit=index.unit)
    if not index.equals(expected):
        raise ValueError("Expected consecutive complete UTC delivery days through 2027-05-22.")
    frame = frame.assign(**{_TARGET: frame["settlement"] - frame["da"]})
    before = index < _START
    train, test = frame.loc[before], frame.loc[~before]
    if not np.isfinite(test[_TARGET].to_numpy(dtype=float, na_value=np.nan)).all():
        raise ValueError("Every product in the registered window must have a realized spread.")
    return train, test


def _verify(summary: RunSummary, baseline: str | None, runs: Path) -> None:
    saved = load_summary(summary.run_id, runs_dir=runs)
    linked = None if saved["gate"] is None else saved["gate"]["baseline_run_id"]
    if saved != asdict(summary) or linked != baseline or not saved["causality_checked"] or saved["zone"] != "dev":
        raise ValueError(f"Saved harness evidence disagrees with run {summary.run_id}.")


def _score(problem: _ComponentProblem, runs: Path) -> dict[str, Any]:
    arms = {}
    baseline = None
    for arm, params in _ARMS:
        summary, _ = run_evaluation(
            problem,
            _SpreadForecast(arm),
            params=params,
            baseline_run_id=baseline,
            zone="dev",
            check_causality=True,
            note=f"grid-spread-skill:{arm}",
            runs_dir=runs,
        )
        _verify(summary, baseline, runs)
        row = _evidence(summary)
        if summary.metric_name == _SpreadSignProblem.metric_name:
            row.pop("daily_mae")
            row["daily_sign_hit_rate"] = summary.mean_score
            row.update(summary.extra_metrics)
        arms[arm] = dict(row, baseline_run_id=baseline)
        baseline = summary.run_id
    return arms


def evaluate(panel: Path, runs: Path, out: Path) -> dict[str, Any]:
    """Write paired spread MAE and sign hit-rate diagnostics from the original panel."""
    train, test = _split(panel)
    metrics = {}
    for metric, adapter in (("spread_mae", _ComponentProblem), ("spread_sign_hit_rate", _SpreadSignProblem)):
        problem = adapter(train, test, _TARGET, f"fresh_{metric}", _FAMILY_ALPHA)
        metrics[metric] = _score(problem, runs)
    report = {
        "window": {"start_utc": _START.isoformat(), "stop_utc_exclusive": _STOP.isoformat()},
        "train_prefix": {"start_utc": train.index[0].isoformat(), "stop_utc_exclusive": _START.isoformat()},
        "metrics": metrics,
        "units": {"spread_mae": "EUR/MWh", "spread_sign_hit_rate": "fraction"},
        "sign_scoring": "Exclude actual zero, award half credit for a zero forecast, average within UTC delivery days.",
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "spread_skill.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("panel", "runs", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    evaluate(args.panel, args.runs, args.out)


if __name__ == "__main__":
    main()
