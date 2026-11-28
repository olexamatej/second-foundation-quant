"""Standard EPF baselines: zero (abstain) and the Lago et al. naive (d-1 / d-7)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from src.core import DatasetSplit
from src.strategies.robust import causal_fill


class ZeroStrategy:
    """Zero-volume / do-nothing baseline (must beat forced activity on null scenarios)."""

    name = "zero"
    DEFAULTS: dict[str, Any] = {}

    def fit_predict(self, split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
        return np.zeros(len(split.test_df), dtype=float)


class NaiveEPFStrategy:
    """Official Lago et al. naive benchmark: d-7 for Mon/Sat/Sun, d-1 for Tue-Fri."""

    name = "naive"
    DEFAULTS: dict[str, Any] = {}

    def fit_predict(self, split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
        split = causal_fill(split)
        p = int(split.rows_per_period)
        full = pd.concat([split.train_df, split.test_df], ignore_index=True)
        prices = full[split.target_col].to_numpy(dtype=float)
        dates = pd.to_datetime(full[split.time_col])

        n_train = len(split.train_df)
        n_test = len(split.test_df)
        preds = np.empty(n_test, dtype=float)

        for i in range(n_test):
            idx = n_train + i
            lag = 7 * p if dates.iloc[idx].dayofweek in (0, 5, 6) else p
            preds[i] = prices[idx - lag] if idx >= lag else prices[max(0, idx - p)]
        return preds
