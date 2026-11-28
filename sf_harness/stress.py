"""`stress`: does the strategy survive dirty data? Mangles the dev split and checks the output.

A crash or NaN on submission day costs the whole round; this costs one command.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import numpy as np
import pandas as pd

from sf_harness.core import DatasetSplit, Problem, Strategy, resolve_params


def _with(split: DatasetSplit, train: pd.DataFrame | None = None, test: pd.DataFrame | None = None) -> DatasetSplit:
    return replace(
        split,
        train_df=split.train_df if train is None else train,
        test_df=split.test_df if test is None else test,
    )


def _set(df: pd.DataFrame, cols: list[str], rows: np.ndarray, fn: Callable[[pd.Series], Any]) -> pd.DataFrame:
    df = df.copy()
    for c in cols:
        j = df.columns.get_loc(c)
        df.iloc[rows, j] = fn(df[c].astype(float).iloc[rows])
    return df


def mangled_splits(split: DatasetSplit, seed: int = 0) -> dict[str, DatasetSplit]:
    """Pure: one dirty variant per failure mode we have seen in real data feeds."""
    rng = np.random.default_rng(seed)
    tr, te, y, X = split.train_df, split.test_df, split.target_col, list(split.feature_cols)
    pick = lambda df, frac: rng.choice(len(df), max(1, int(frac * len(df))), replace=False)  # noqa: E731
    sd = float(tr[y].astype(float).std()) or 1.0
    cases = {
        "nan_target": _with(split, _set(tr, [y], pick(tr, 0.02), lambda s: np.nan),
                            _set(te, [y], pick(te, 0.02), lambda s: np.nan)),
        "outlier_x50sd": _with(split, _set(tr, [y], pick(tr, 0.001), lambda s: s + 50 * sd)),
        "partial_last_day": _with(split, test=te.iloc[: len(te) - max(1, split.rows_per_period // 3)].copy()),
        "unlabelled_test": _with(split, test=te.assign(**{y: np.nan})),  # the submission split
    }
    if X:
        cases["nan_features"] = _with(split, _set(tr, X, pick(tr, 0.02), lambda s: np.nan),
                                      _set(te, X, pick(te, 0.02), lambda s: np.nan))
        cases["zero_features"] = _with(split, _set(tr, X, np.arange(len(tr)), lambda s: 0.0),
                                       _set(te, X, np.arange(len(te)), lambda s: 0.0))
    return cases


def run_stress(problem: Problem, strategy: Strategy, base_params: dict[str, Any] | None = None) -> tuple[str, bool]:
    """Search split only. OK = no exception, len(pred) == len(test_df), every prediction finite."""
    params = resolve_params(strategy, base_params)
    split = problem.load_split("dev")
    lines = [f"=== STRESS: {strategy.name} on {problem.name} [dev] ===", f"Params: {params}"]
    all_ok = True
    for name, case in mangled_splits(split).items():
        t0 = time.perf_counter()
        try:
            pred = np.asarray(strategy.fit_predict(case, params), dtype=float)
            n_bad = int((~np.isfinite(pred)).sum())
            if pred.shape[0] != len(case.test_df):
                verdict = f"FAIL wrong length {pred.shape[0]} != {len(case.test_df)}"
            elif n_bad:
                verdict = f"FAIL {n_bad} non-finite predictions"
            else:
                verdict = "OK"
        except Exception as exc:  # the point is to catch every crash
            verdict = f"FAIL crash {type(exc).__name__}: {' '.join(str(exc).split())[:80]}"
        all_ok = all_ok and verdict == "OK"
        lines.append(f"  {name:18s} {verdict}  ({time.perf_counter() - t0:.1f}s)")
    lines.append("Stress: " + ("PASS" if all_ok else "FAIL -> add a fallback (ffill / clip / naive) inside fit_predict"))
    return "\n".join(lines), all_ok
