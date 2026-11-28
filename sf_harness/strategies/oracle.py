"""Truth as the signal, for the ceiling waterfall (see the sf-explore skill).

Reads the test target, so every oracle run is search-only, skips the causality probe, and stays
out of the leaderboard and `tried #N` (`sf_harness.evaluator.is_oracle_run`).
"""

from __future__ import annotations

from typing import Any

import numpy as np

from sf_harness.core import DatasetSplit


def truth(split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
    """Test target + `noise_sd` iid noise per row + one `day_shift_sd` level shift per period."""
    y = split.test_df[split.target_col].to_numpy(dtype=float)
    rng = np.random.default_rng(int(params.get("seed", 0)))
    p = int(split.rows_per_period)
    shift_sd = float(params.get("day_shift_sd", 0.0))
    shift = np.repeat(rng.normal(0.0, shift_sd, len(y) // p + 1), p)[: len(y)]
    return y + shift + rng.normal(0.0, float(params.get("noise_sd", 0.0)), len(y))


class OracleStrategy:
    """Truth used directly as the action (no execution layer): the quick zero -> naive -> oracle ladder."""

    name = "oracle"
    ORACLE = True
    DEFAULTS: dict[str, Any] = {"noise_sd": 0.0, "day_shift_sd": 0.0, "seed": 0}

    def fit_predict(self, split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
        return truth(split, params)
