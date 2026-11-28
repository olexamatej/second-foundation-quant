"""Input fallbacks every submitted strategy should call first (see `doctor`)."""

from __future__ import annotations

from dataclasses import replace

import pandas as pd

from src.core import DatasetSplit


def causal_fill(split: DatasetSplit) -> DatasetSplit:
    """Fill gaps in target and features using the past only.

    Forward-fill runs from train into test, so a value never moves back in time and the causality
    probe stays valid. Gaps before the first observation get the train median (0 if all missing).
    """
    cols = [c for c in (split.target_col, *split.feature_cols) if c in split.train_df.columns]
    full = pd.concat([split.train_df, split.test_df], ignore_index=True)
    values = full[cols].astype(float)
    full[cols] = values.ffill().fillna(values.iloc[: len(split.train_df)].median()).fillna(0.0)
    n = len(split.train_df)
    return replace(
        split,
        train_df=full.iloc[:n].reset_index(drop=True),
        test_df=full.iloc[n:].reset_index(drop=True),
    )
