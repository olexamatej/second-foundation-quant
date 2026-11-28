"""Truth as the signal, for the ceiling waterfall (see the sf-setup skill).

Reads the test target, so every oracle run is dev-only, skips the causality probe, and stays
out of the leaderboard and `tried #N` (`sf_harness.evaluator.is_oracle_run`).
"""

from __future__ import annotations

from typing import Any

import numpy as np

from sf_harness.core import DatasetSplit


def truth(split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
    """Test target, degraded to RMSE `noise_sd` (calibrated, below) + one `day_shift_sd` level shift per period.

    `noise_sd` > 0 returns the best forecast a noisy reading of the truth allows at that RMSE:
    s = μ + k·(y + ε − μ), k = σy² / (σy² + σε²), with σε chosen so that RMSE(s, y) = `noise_sd`.
    Raw `y + ε` would be optimistic: at the same RMSE it correlates with y better than any real
    forecast can. A `noise_sd` ≥ σy gives the constant μ (RMSE σy).
    """
    y = split.test_df[split.target_col].to_numpy(dtype=float)
    rng = np.random.default_rng(int(params.get("seed", 0)))
    p = int(split.rows_per_period)
    shift_sd = float(params.get("day_shift_sd", 0.0))
    shift = np.repeat(rng.normal(0.0, shift_sd, len(y) // p + 1), p)[: len(y)]
    r = float(params.get("noise_sd", 0.0))
    eps = rng.standard_normal(len(y))
    if r <= 0:
        return y + shift
    mu, vy = float(np.nanmean(y)), float(np.nanvar(y))
    if r * r >= vy:
        return np.full(len(y), mu) + shift
    vn = r * r * vy / (vy - r * r)
    k = vy / (vy + vn)
    return mu + k * (y + np.sqrt(vn) * eps - mu) + shift


class OracleStrategy:
    """Truth used directly as the action (no execution layer): the quick zero -> naive -> oracle ladder."""

    name = "oracle"
    ORACLE = True
    DEFAULTS: dict[str, Any] = {"noise_sd": 0.0, "day_shift_sd": 0.0, "seed": 0}

    def fit_predict(self, split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
        return truth(split, params)
