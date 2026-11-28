"""Causal building blocks: gap fill (see `stress`), walk-forward refit, as-of join."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Any

import numpy as np
import pandas as pd

from sf_harness.core import DatasetSplit


def causal_fill(split: DatasetSplit) -> DatasetSplit:
    """Fill gaps in target and features using the past only.

    Forward-fill runs from train into test, so a value never moves back in time and the causality
    probe stays valid. Gaps before the first observation get the train median (0 if all missing).
    Target rows after its last label stay NaN: an unlabelled submission test is not filled with
    invented targets that `walk_forward` would refit on.
    """
    cols = [c for c in (split.target_col, *split.feature_cols) if c in split.train_df.columns]
    full = pd.concat([split.train_df, split.test_df], ignore_index=True)
    n = len(split.train_df)
    values = full[cols].astype(float)
    full[cols] = values.ffill().fillna(values.iloc[:n].median()).fillna(0.0)
    if split.target_col in cols:
        last_label = values[split.target_col].last_valid_index()
        full.loc[(last_label if last_label is not None else -1) + 1 :, split.target_col] = np.nan
    return replace(
        split,
        train_df=full.iloc[:n].reset_index(drop=True),
        test_df=full.iloc[n:].reset_index(drop=True),
    )


def walk_forward(
    split: DatasetSplit,
    fit: Callable[[pd.DataFrame], Any],
    predict: Callable[[Any, pd.DataFrame], np.ndarray],
    every: int | None = None,
) -> np.ndarray:
    """Day-ahead refit: `predict(fit(known), block)` for each block of `every` test rows.

    `known` = train + every test row strictly before the block whose target is known (an unlabelled
    submission test has none); `every` defaults to `rows_per_period`. `predict` may read the block's
    features, never its target. Both frames are row slices of one concatenation, so build lag
    features once on the full frame before calling.
    """
    step = int(every or split.rows_per_period)
    full = pd.concat([split.train_df, split.test_df], ignore_index=True)
    n_train, n_test = len(split.train_df), len(split.test_df)
    preds = np.empty(n_test, dtype=float)
    for start in range(0, n_test, step):
        end = min(start + step, n_test)
        known = full.iloc[: n_train + start]
        model = fit(known[known[split.target_col].notna()])
        preds[start:end] = np.asarray(predict(model, full.iloc[n_train + start : n_train + end]), dtype=float)
    return preds


def as_of_join(
    decisions: pd.DataFrame,
    forecasts: pd.DataFrame,
    *,
    key: str,
    decision_col: str = "decision_at",
    published_col: str = "published_at",
) -> pd.DataFrame:
    """Leak-free join: each decision gets the latest forecast with `published_col <= decision_col`
    per `key` (a revision published after the decision is never seen)."""
    return pd.merge_asof(
        decisions.sort_values(decision_col),
        forecasts.sort_values(published_col),
        left_on=decision_col,
        right_on=published_col,
        by=key,
        direction="backward",
    )
