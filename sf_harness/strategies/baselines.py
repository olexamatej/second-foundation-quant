"""Reference baselines: zero (abstain) and seasonal naive (one period / one week back)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from sf_harness.core import DatasetSplit
from sf_harness.strategies.robust import causal_fill


class ZeroStrategy:
    """Zero-volume / do-nothing baseline (must beat forced activity on null scenarios)."""

    name = "zero"
    DEFAULTS: dict[str, Any] = {}

    def fit_predict(self, split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
        return np.zeros(len(split.test_df), dtype=float)


class NaiveStrategy:
    """Seasonal naive: value one week back on Mon/Sat/Sun, one period back otherwise.

    Past an unlabelled tail (the submission test), it steps back whole lags to the last labelled one.
    """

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
            j = idx - lag if idx >= lag else max(0, idx - p)
            while j >= lag and np.isnan(prices[j]):
                j -= lag
            preds[i] = prices[j]
        return preds
