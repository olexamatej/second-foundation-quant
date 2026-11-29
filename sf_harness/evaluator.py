"""Single-source-of-truth evaluation runner: budgets, timeout/crash ledger, smart causality probe."""

from __future__ import annotations

import os
import pickle
import signal
import sys
import time
import traceback
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import numpy as np
import pandas as pd

from sf_harness.core import (
    ORACLE_SIGNAL,
    DatasetSplit,
    EvaluationOutput,
    Problem,
    RunKind,
    RunSummary,
    SplitZone,
    Strategy,
    gate_settings,
    get_code_sha256,
    get_git_sha,
    get_object_sha256,
    resolve_params,
)
from sf_harness.stats import cvar_tail, evaluate_promote_gate
from sf_harness.strategies import is_builtin
from sf_harness.store import (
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


class EvalTimeoutError(BaseException):
    """Raised when a strategy exceeds the per-eval wall-clock timeout.

    A BaseException, so a strategy's own `try/except Exception` cannot swallow it and carry on
    (a swallowed timeout inside the probe would read as a causality failure).
    """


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
    """Registry built-in (`zero`, `naive`) at its defaults, ungated: a free baseline.

    Only registry classes qualify: a user strategy run at tuned DEFAULTS would otherwise get
    unlimited free select queries.
    """
    return (
        kind == "eval"
        and not is_oracle_run(strategy, params)
        and baseline_run_id is None
        and is_builtin(strategy)
        and resolve_params(strategy, params) == resolve_params(strategy, None)
    )


def check_period_alignment(split: DatasetSplit) -> None:
    """Every block of `rows_per_period` test rows must fall on one calendar date.

    Bootstrap blocks, the causality probe and period scores all slice the test set by this fixed
    stride, so a 23- or 25-row DST day, a gap or a start off a period boundary shifts every later
    period silently. Fail loudly instead.
    """
    p = int(split.rows_per_period)
    dates = pd.to_datetime(split.test_df[split.time_col]).dt.date.to_numpy()
    starts = dates[(np.arange(len(dates)) // p) * p]
    bad = np.flatnonzero(dates != starts)
    if bad.size:
        i = int(bad[0])
        raise ValueError(
            f"Test row {i} ({dates[i]}) falls in the period that starts at row {i // p * p} "
            f"({starts[i]}): rows_per_period={p} does not match the data (DST day, gap, or a start "
            f"off a period boundary). Fix the adapter, e.g. index by UTC or pad/drop to {p} rows per period."
        )


def perturb_future(split: DatasetSplit, cutoff: int, seed: int) -> DatasetSplit:
    """Copy of `split` whose test rows from `cutoff` on carry independent noise in every numeric column.

    `feature_cols` are known at gate closure for the whole period, so they move from the next
    period on. Every other numeric column (target, scoring columns such as a clearing price) is
    unknown until it happens, so it moves from the current period on. The noise is drawn per
    column and per row, so a leak through a difference (`Price - Clearing`) or a row-to-row change
    moves too; one shared shift would cancel there.
    """
    rng = np.random.default_rng(seed)
    n_rows, block = len(split.test_df), int(split.rows_per_period)
    known = set(split.feature_cols)
    test = split.test_df.copy()
    for col in test.columns:
        if col == split.time_col or not pd.api.types.is_numeric_dtype(test[col]):
            continue
        start = min(cutoff + block, n_rows) if col in known else cutoff
        values = test[col].to_numpy(dtype=float, copy=True)
        values[start:] += rng.uniform(1e3, 1e4, n_rows - start)
        test[col] = values
    return replace(split, test_df=test)


def _probe_cutoffs(split: DatasetSplit) -> list[int]:
    """Test rows where the probe starts perturbing: one third and two thirds into the test set."""
    block = int(split.rows_per_period)
    n_periods = len(split.test_df) // block
    if n_periods < 2:
        return []
    return [p * block for p in sorted({max(1, n_periods // 3), max(1, 2 * n_periods // 3)})]


def _check_no_overlap(split: DatasetSplit) -> None:
    tr_max = pd.to_datetime(split.train_df[split.time_col]).max()
    te_min = pd.to_datetime(split.test_df[split.time_col]).min()
    if tr_max >= te_min:
        raise CausalityViolationError(
            f"Train/test timestamp overlap: train max ({tr_max}) >= test min ({te_min})."
        )


def _perturbed_predict(
    strategy: Strategy, split: DatasetSplit, params: dict[str, Any], cutoff: int, seed: int
) -> np.ndarray:
    return np.asarray(strategy.fit_predict(perturb_future(split, cutoff, seed), params), dtype=float)


def _compare_probe(
    strategy: Strategy, split: DatasetSplit, nominal: np.ndarray, perturbed: np.ndarray, cutoff: int
) -> None:
    """Fail if the perturbed run moved any prediction before the cutoff or in its own period."""
    check_end = min(cutoff + int(split.rows_per_period), len(split.test_df))
    max_diff = float(np.nanmax(np.abs(nominal[:check_end] - perturbed[:check_end]), initial=0.0))
    nan_moved = bool((np.isnan(nominal[:check_end]) != np.isnan(perturbed[:check_end])).any())
    if max_diff > 1e-6 or nan_moved:
        raise CausalityViolationError(
            f"Strategy '{strategy.name}' failed causality probe: perturbing the future from test "
            f"row {cutoff} changed earlier/same-period predictions by max {max_diff:.4g}."
        )


def verify_causality(
    strategy: Strategy,
    split: DatasetSplit,
    params: dict[str, Any],
    nominal_pred: np.ndarray,
) -> None:
    """Assert (1) train/test have zero time overlap, (2) perturbing the future (`perturb_future`)
    at a cutoff one third and two thirds into the test set does not alter the predictions before
    the cutoff or in its own period. Non-numeric columns are not perturbed. Serial reference
    path; `fit_predict_checked` runs the same probe in forked processes.
    """
    _check_no_overlap(split)
    for seed, cutoff in enumerate(_probe_cutoffs(split)):
        _compare_probe(
            strategy, split, nominal_pred, _perturbed_predict(strategy, split, params, cutoff, seed), cutoff
        )


class _ForkedPredict:
    """One perturbed `fit_predict` in a forked child; only the prediction array (or the error's
    type name, message and traceback) comes back through a pipe, so nothing has to pickle in."""

    def __init__(
        self, strategy: Strategy, split: DatasetSplit, params: dict[str, Any], cutoff: int, seed: int
    ) -> None:
        sys.stdout.flush()
        sys.stderr.flush()
        r, w = os.pipe()
        try:
            pid = os.fork()
        except OSError:
            os.close(r)
            os.close(w)
            raise
        if pid == 0:  # child: no pending SIGALRM survives fork, the parent owns the timeout
            code = 1
            try:
                os.close(r)
                try:
                    payload: tuple[Any, ...] = ("ok", _perturbed_predict(strategy, split, params, cutoff, seed))
                except Exception as exc:
                    payload = ("err", type(exc).__name__, type(exc).__module__, str(exc),
                               isinstance(exc, CausalityViolationError), traceback.format_exc())
                with os.fdopen(w, "wb") as f:
                    pickle.dump(payload, f, protocol=pickle.HIGHEST_PROTOCOL)
                code = 0
            finally:
                os._exit(code)
        os.close(w)
        self.pid: int | None = pid
        self._file = os.fdopen(r, "rb")

    def result(self) -> np.ndarray:
        """Block until the child finishes; re-raise its exception with the same type name and message."""
        try:
            payload = pickle.load(self._file)
        except (EOFError, pickle.UnpicklingError) as exc:
            raise RuntimeError("Causality probe worker died without a result.") from exc
        finally:
            self.close()
        if payload[0] == "ok":
            return payload[1]
        _, name, module, message, is_causality, child_tb = payload
        cls = CausalityViolationError if is_causality else type(name, (Exception,), {"__module__": module})
        err = cls(message)
        err.add_note(f"Raised in the causality probe worker:\n{child_tb}")
        raise err

    def close(self) -> None:
        """Kill (if still running) and reap the child. Idempotent."""
        self._file.close()
        if self.pid is not None:
            try:
                os.kill(self.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            os.waitpid(self.pid, 0)
            self.pid = None


def fit_predict_checked(
    strategy: Strategy, split: DatasetSplit, params: dict[str, Any], do_causality: bool
) -> np.ndarray:
    """Main `fit_predict`, plus the causality probe when `do_causality`.

    The probe's perturbed fits run in forked children alongside the main fit in this process, so
    a first eval costs ~1 fit of wall time instead of 3. Checks then run in the serial order
    (main fit, overlap, cutoff 1, cutoff 2), so the first failure and its message match the serial
    `verify_causality`. Children inherit the parent's BLAS/OpenMP thread settings unchanged:
    a different thread count can change float reductions (MKL, LightGBM histograms).
    Serial when `os.fork` is missing or fails, or `SF_CAUSALITY_SERIAL=1`. Raised `EvalTimeoutError`
    (SIGALRM in this process) kills the children through `close`.
    """
    if not do_causality:
        return np.asarray(strategy.fit_predict(split, params), dtype=float)
    probes: list[tuple[int, _ForkedPredict]] = []
    try:
        if hasattr(os, "fork") and os.environ.get("SF_CAUSALITY_SERIAL") != "1":
            try:
                for seed, cutoff in enumerate(_probe_cutoffs(split)):
                    probes.append((cutoff, _ForkedPredict(strategy, split, params, cutoff, seed)))
            except OSError:
                for _, probe in probes:
                    probe.close()
                probes = []
        y_pred = np.asarray(strategy.fit_predict(split, params), dtype=float)
        if not probes:
            verify_causality(strategy, split, params, y_pred)
            return y_pred
        _check_no_overlap(split)
        for cutoff, probe in probes:
            _compare_probe(strategy, split, y_pred, probe.result(), cutoff)
        return y_pred
    finally:
        for _, probe in probes:
            probe.close()


def run_evaluation(
    problem: Problem,
    strategy: Strategy,
    *,
    strategy_spec: str | None = None,
    zone: SplitZone = "dev",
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
        if zone != "dev":
            raise ValueError("Oracle runs read the truth: dev zone only.")
        check_causality = False  # it reads the test target by design
    if check_causality is False and zone != "dev":
        raise ValueError("The causality probe cannot be disabled on select/holdout.")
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
    knobs = gate_settings(problem)  # validated before any compute is spent
    effective_params = resolve_params(strategy, params)
    is_reference = _is_reference(strategy, params, baseline_run_id, kind)
    is_oracle = is_oracle_run(strategy, params)
    # A bad `--baseline` fails before the run is spent.
    base_sum = load_summary(baseline_run_id, runs_dir=runs_dir) if baseline_run_id is not None else None
    if base_sum is not None and (base_sum["problem"] != problem.name or base_sum["zone"] != zone):
        raise ValueError(
            f"Baseline mismatch: baseline is ({base_sum['problem']}, {base_sum['zone']}), "
            f"current run is ({problem.name}, {zone})."
        )
    strat_sha = get_object_sha256(strategy)
    code_sha = get_code_sha256(strategy)
    git_sha = get_git_sha()
    run_id = make_run_id(zone, strategy.name)
    ts_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")

    # Smart causality schedule: always on select/holdout, and on first dev eval of a new strategy hash
    if check_causality is None:
        do_causality = (
            kind == "eval"
            and (
                zone in ("select", "holdout")
                or not has_verified_causality(
                    problem.name, code_sha, effective_params, runs_dir=runs_dir
                )
            )
        )
    else:
        do_causality = bool(check_causality) and kind == "eval"

    t0 = time.monotonic()
    try:
        split = problem.load_split(zone)
        check_period_alignment(split)
        with _wall_timeout(timeout_s):
            y_pred = fit_predict_checked(strategy, split, effective_params, do_causality)
        eval_out = problem.score(split, y_pred)
    except (Exception, EvalTimeoutError) as exc:
        if isinstance(exc, EvalTimeoutError):
            status, error = "timeout", str(exc)
        elif isinstance(exc, CausalityViolationError):
            status, error = "causality_fail", str(exc)
        else:
            status, error = "crash", f"{type(exc).__name__}: {exc}"
        append_ledger(
            {
                "run_id": run_id,
                "timestamp_utc": ts_utc,
                "problem": problem.name,
                "zone": zone,
                "strategy": strategy.name,
                "status": status,
                "reference": is_reference,  # a failed select/holdout query still costs budget
                "wall_seconds": round(time.monotonic() - t0, 3),
                "params": effective_params,
                "git_sha": git_sha,
                "strategy_sha256": strat_sha,
                "error": error,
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
    k = knobs["risk_penalty"]
    risk_adj = mean_score - k * sd if eval_out.higher_is_better else mean_score + k * sd

    gate_dict: dict[str, Any] | None = None
    if base_sum is not None:
        if base_sum.get("data_fingerprint") != eval_out.data_fingerprint:
            raise ValueError(
                f"Data fingerprint mismatch vs baseline '{base_sum['run_id']}': "
                f"{base_sum.get('data_fingerprint')} != {eval_out.data_fingerprint}."
            )
        if list(base_sum.get("period_ids", [])) != list(eval_out.period_ids):
            raise ValueError("period_ids mismatch between baseline and candidate.")

        base_scores = np.asarray(base_sum["period_scores"], dtype=float)
        # Dev: fixed screen, winner's curse shown via shrink_Δ over distinct configs tried.
        # Select/holdout: Bonferroni over every query spent in that zone, ungated ones and this
        # one included (dev shrinkage is already paid out-of-sample).
        if zone == "dev":
            n_tried = count_trials(
                problem.name, zone, runs_dir=runs_dir, including=(strat_sha, effective_params)
            )
        else:
            n_tried = count_zone_runs(problem.name, zone, runs_dir=runs_dir) + 1
        gate_res = evaluate_promote_gate(
            base_scores=base_scores,
            cand_scores=scores,
            higher_is_better=eval_out.higher_is_better,
            baseline_run_id=base_sum["run_id"],
            n_trials=1 if zone == "dev" else n_tried,
            n_tried=n_tried,
            **knobs,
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
        risk_penalty=k,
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
        oracle=is_oracle,
        code_sha256=code_sha,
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
                "note": note,
            },
            runs_dir=runs_dir,
        )

    return summary, eval_out
