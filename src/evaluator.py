"""Single-source-of-truth evaluation runner: budgets, timeout/crash ledger, smart causality probe."""

from __future__ import annotations

import signal
import time
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import numpy as np
import pandas as pd

from src.core import (
    ORACLE_SIGNAL,
    DatasetSplit,
    EvaluationOutput,
    Problem,
    RunKind,
    RunSummary,
    SplitZone,
    Strategy,
    get_git_sha,
    get_object_sha256,
    resolve_params,
)
from src.stats import cvar_tail, evaluate_promote_gate
from src.store import (
    append_ledger,
    count_trials,
    count_zone_runs,
    has_verified_causality,
    load_summary,
    make_run_id,
    save_run,
)

SELECT_BUDGET = 10
HOLDOUT_BUDGET = 2


class HoldoutLockedError(PermissionError):
    """Raised when holdout is locked or its query budget is exhausted."""


class SelectBudgetError(PermissionError):
    """Raised when the select zone query budget is exhausted."""


class CausalityViolationError(RuntimeError):
    """Raised when a strategy leaks future targets or future features."""


class EvalTimeoutError(TimeoutError):
    """Raised when a strategy exceeds the per-eval wall-clock timeout."""


@contextmanager
def _wall_timeout(seconds: int | None) -> Iterator[None]:
    if not seconds or seconds <= 0 or not hasattr(signal, "SIGALRM"):
        yield
        return

    def _handler(_signum: int, _frame: Any) -> None:
        raise EvalTimeoutError(f"Strategy exceeded wall-clock timeout ({seconds}s).")

    prev = signal.signal(signal.SIGALRM, _handler)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, prev)


def is_oracle_run(strategy: Strategy, params: dict[str, Any] | None) -> bool:
    """Reads the test target: the built-in `oracle`, or any strategy with `oracle_signal` on."""
    return bool(getattr(strategy, "ORACLE", False)) or bool(
        resolve_params(strategy, params).get(ORACLE_SIGNAL, False)
    )


def _is_reference(
    strategy: Strategy, params: dict[str, Any] | None, baseline_run_id: str | None, kind: str
) -> bool:
    """Built-in strategy at its defaults, ungated: a fixed reference baseline, free of zone budgets."""
    return (
        kind == "eval"
        and not is_oracle_run(strategy, params)
        and baseline_run_id is None
        and type(strategy).__module__.startswith("src.strategies.")
        and resolve_params(strategy, params) == resolve_params(strategy, None)
    )


def verify_causality(
    strategy: Strategy,
    split: DatasetSplit,
    params: dict[str, Any],
    nominal_pred: np.ndarray,
) -> None:
    """Assert (1) train/test have zero time overlap, (2) perturbing future targets & features
    does not alter earlier/same-day predictions.
    """
    tr_max = pd.to_datetime(split.train_df[split.time_col]).max()
    te_min = pd.to_datetime(split.test_df[split.time_col]).min()
    if tr_max >= te_min:
        raise CausalityViolationError(
            f"Train/test timestamp overlap: train max ({tr_max}) >= test min ({te_min})."
        )

    block_size = int(split.rows_per_period)
    n_rows = len(split.test_df)
    if n_rows < 2 * block_size:
        return
    mid_day = (n_rows // block_size) // 2
    cutoff = mid_day * block_size

    perturbed_test = split.test_df.copy()
    # Perturb target from day `mid_day` onward (day `mid_day` predictions must not see day `mid_day` target)
    perturbed_test.iloc[cutoff:, perturbed_test.columns.get_loc(split.target_col)] = (
        perturbed_test.iloc[cutoff:][split.target_col].astype(float) + 1e4
    )
    # Perturb day-ahead features strictly AFTER day `mid_day` (day `mid_day` features are known at decision time)
    feat_cutoff = min(cutoff + block_size, n_rows)
    if feat_cutoff < n_rows:
        for col in split.feature_cols:
            if col in perturbed_test.columns and pd.api.types.is_numeric_dtype(perturbed_test[col]):
                perturbed_test.iloc[feat_cutoff:, perturbed_test.columns.get_loc(col)] = (
                    perturbed_test.iloc[feat_cutoff:][col].astype(float) + 1e4
                )

    perturbed_split = replace(split, test_df=perturbed_test)
    perturbed_pred = np.asarray(strategy.fit_predict(perturbed_split, params), dtype=float)
    check_end = min(cutoff + block_size, n_rows)
    max_diff = float(np.max(np.abs(nominal_pred[:check_end] - perturbed_pred[:check_end])))
    if max_diff > 1e-6:
        raise CausalityViolationError(
            f"Strategy '{strategy.name}' failed causality probe: perturbing future targets/features "
            f"changed earlier/same-day predictions by max {max_diff:.4g}."
        )


def run_evaluation(
    problem: Problem,
    strategy: Strategy,
    *,
    strategy_spec: str | None = None,
    zone: SplitZone = "search",
    params: dict[str, Any] | None = None,
    baseline_run_id: str | None = None,
    kind: RunKind = "eval",
    unlock_holdout: bool = False,
    check_causality: bool | None = None,
    timeout_s: int = 600,
    note: str = "",
    runs_dir: Path | None = None,
    save: bool = True,
) -> tuple[RunSummary, EvaluationOutput]:
    """Execute strategy on zone with budgets, timeout/crash ledger, smart causality probe & gate."""
    if is_oracle_run(strategy, params):
        if zone != "search":
            raise ValueError("Oracle runs read the truth: search zone only.")
        check_causality = False  # it reads the test target by design
    if zone in ("select", "holdout"):
        # Budgeted zones always live in the canonical runs dir, so `--runs-dir` cannot reset budgets.
        runs_dir = None
    if zone == "holdout":
        if not unlock_holdout:
            raise HoldoutLockedError(
                "Holdout zone is LOCKED. Pass --unlock-holdout ONLY with explicit user approval."
            )
        used = count_zone_runs(problem.name, "holdout")
        if used >= HOLDOUT_BUDGET and not _is_reference(strategy, params, baseline_run_id, kind):
            raise HoldoutLockedError(
                f"Holdout budget exhausted for '{problem.name}' ({used}/{HOLDOUT_BUDGET} runs used)."
            )
    elif zone == "select":
        used = count_zone_runs(problem.name, "select")
        if used >= SELECT_BUDGET and not _is_reference(strategy, params, baseline_run_id, kind):
            raise SelectBudgetError(
                f"Select budget exhausted for '{problem.name}' ({used}/{SELECT_BUDGET} runs used)."
            )

    must_save = save or zone in ("select", "holdout")
    effective_params = resolve_params(strategy, params)
    is_reference = _is_reference(strategy, params, baseline_run_id, kind)
    strat_sha = get_object_sha256(strategy)
    git_sha = get_git_sha()
    run_id = make_run_id(zone, strategy.name)
    ts_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")

    # Smart causality schedule: always on select/holdout, and on first search eval of a new strategy hash
    if check_causality is None:
        do_causality = (
            kind == "eval"
            and (
                zone in ("select", "holdout")
                or not has_verified_causality(
                    problem.name, strat_sha, effective_params, runs_dir=runs_dir
                )
            )
        )
    else:
        do_causality = bool(check_causality) and kind == "eval"

    t0 = time.monotonic()
    try:
        split = problem.load_split(zone)
        with _wall_timeout(timeout_s):
            y_pred = np.asarray(strategy.fit_predict(split, effective_params), dtype=float)
            if do_causality:
                verify_causality(strategy, split, effective_params, y_pred)
        eval_out = problem.score(split, y_pred)
    except EvalTimeoutError as exc:
        append_ledger(
            {
                "run_id": run_id,
                "timestamp_utc": ts_utc,
                "problem": problem.name,
                "zone": zone,
                "strategy": strategy.name,
                "status": "timeout",
                "wall_seconds": round(time.monotonic() - t0, 3),
                "params": effective_params,
                "git_sha": git_sha,
                "strategy_sha256": strat_sha,
                "error": str(exc),
            },
            runs_dir=runs_dir,
        )
        raise
    except CausalityViolationError as exc:
        append_ledger(
            {
                "run_id": run_id,
                "timestamp_utc": ts_utc,
                "problem": problem.name,
                "zone": zone,
                "strategy": strategy.name,
                "status": "causality_fail",
                "wall_seconds": round(time.monotonic() - t0, 3),
                "params": effective_params,
                "git_sha": git_sha,
                "strategy_sha256": strat_sha,
                "error": str(exc),
            },
            runs_dir=runs_dir,
        )
        raise
    except Exception as exc:
        append_ledger(
            {
                "run_id": run_id,
                "timestamp_utc": ts_utc,
                "problem": problem.name,
                "zone": zone,
                "strategy": strategy.name,
                "status": "crash",
                "wall_seconds": round(time.monotonic() - t0, 3),
                "params": effective_params,
                "git_sha": git_sha,
                "strategy_sha256": strat_sha,
                "error": f"{type(exc).__name__}: {exc}",
            },
            runs_dir=runs_dir,
        )
        raise

    wall_seconds = round(time.monotonic() - t0, 3)
    scores = np.asarray(eval_out.period_scores, dtype=float)
    mean_score = float(np.mean(scores))
    median_score = float(np.median(scores))
    cvar_10 = cvar_tail(scores, eval_out.higher_is_better, alpha=0.10)
    sd = float(np.std(scores))
    risk_adj = mean_score - 0.5 * sd if eval_out.higher_is_better else mean_score + 0.5 * sd

    gate_dict: dict[str, Any] | None = None
    if baseline_run_id is not None:
        base_sum = load_summary(baseline_run_id, runs_dir=runs_dir)
        if base_sum["problem"] != problem.name or base_sum["zone"] != zone:
            raise ValueError(
                f"Baseline mismatch: baseline is ({base_sum['problem']}, {base_sum['zone']}), "
                f"current run is ({problem.name}, {zone})."
            )
        if base_sum.get("data_fingerprint") != eval_out.data_fingerprint:
            raise ValueError(
                f"Data fingerprint mismatch vs baseline '{base_sum['run_id']}': "
                f"{base_sum.get('data_fingerprint')} != {eval_out.data_fingerprint}."
            )
        if list(base_sum.get("period_ids", [])) != list(eval_out.period_ids):
            raise ValueError("period_ids mismatch between baseline and candidate.")

        base_scores = np.asarray(base_sum["period_scores"], dtype=float)
        # Search: fixed screen, winner's curse shown via shrink_Δ. Select/holdout: Bonferroni
        # over gated queries in that zone (search shrinkage is already paid out-of-sample).
        n_tried = count_trials(
            problem.name, zone, runs_dir=runs_dir, including=(strat_sha, effective_params)
        )
        gate_res = evaluate_promote_gate(
            base_scores=base_scores,
            cand_scores=scores,
            higher_is_better=eval_out.higher_is_better,
            baseline_run_id=base_sum["run_id"],
            n_trials=1 if zone == "search" else n_tried,
            n_tried=n_tried,
        )
        gate_dict = gate_res.to_dict()

    select_count = (
        count_zone_runs(problem.name, "select", runs_dir=runs_dir) + (0 if is_reference else 1)
        if zone == "select"
        else None
    )

    spec = strategy_spec or f"{type(strategy).__module__}:{type(strategy).__qualname__}"
    summary = RunSummary(
        run_id=run_id,
        timestamp_utc=ts_utc,
        problem=problem.name,
        strategy=strategy.name,
        strategy_spec=spec,
        zone=zone,
        kind=kind,
        metric_name=eval_out.metric_name,
        higher_is_better=eval_out.higher_is_better,
        mean_score=round(mean_score, 6),
        median_score=round(median_score, 6),
        cvar_10=round(cvar_10, 6),
        risk_adj=round(risk_adj, 6),
        n_periods=int(len(scores)),
        wall_seconds=wall_seconds,
        data_fingerprint=eval_out.data_fingerprint,
        period_ids=list(eval_out.period_ids),
        period_scores=[float(x) for x in scores],
        params=effective_params,
        extra_metrics={k: round(float(v), 6) for k, v in eval_out.extra_metrics.items()},
        git_sha=git_sha,
        strategy_sha256=strat_sha,
        causality_checked=do_causality,
        causality_disabled=check_causality is False and kind == "eval",
        reference=is_reference,
        note=note,
        select_runs_so_far=select_count,
        gate=gate_dict,
    )

    if must_save:
        save_run(summary, eval_out, runs_dir=runs_dir)
        append_ledger(
            {
                "run_id": run_id,
                "timestamp_utc": ts_utc,
                "problem": problem.name,
                "zone": zone,
                "strategy": strategy.name,
                "kind": kind,
                "status": "ok",
                "mean_score": summary.mean_score,
                "wall_seconds": wall_seconds,
                "gate_passed": None if gate_dict is None else gate_dict["passed"],
                "git_sha": git_sha,
                "strategy_sha256": strat_sha,
            },
            runs_dir=runs_dir,
        )

    return summary, eval_out
