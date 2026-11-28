"""Built-in oracle for the ceiling waterfall: truth (L1) or truth + realistic noise (L1n).

Reads the test target, so it is exempt from the causality probe, search-only, and kept out of
the leaderboard and `tried #N`.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from src.core import DatasetSplit


class OracleStrategy:
    """`noise_sd` = iid noise per row; `day_shift_sd` = one level shift per period (level vs shape)."""

    name = "oracle"
    ORACLE = True
    DEFAULTS: dict[str, Any] = {"noise_sd": 0.0, "day_shift_sd": 0.0, "seed": 0}

    def fit_predict(self, split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
        y = split.test_df[split.target_col].to_numpy(dtype=float)
        rng = np.random.default_rng(int(params["seed"]))
        p = int(split.rows_per_period)
        shift = np.repeat(rng.normal(0.0, float(params["day_shift_sd"]), len(y) // p + 1), p)[: len(y)]
        return y + shift + rng.normal(0.0, float(params["noise_sd"]), len(y))
