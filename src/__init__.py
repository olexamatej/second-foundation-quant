"""sf-harness: minimalist quant & forecasting research harness."""

import os

# Parallel evals/agents on one box oversubscribe OpenMP/BLAS pools (a 1 s GBM eval took 482 s).
# Set before numpy/sklearn/lightgbm load; export a higher value to override.
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_var, "1")

from src.core import (
    DatasetSplit,
    EvaluationOutput,
    Problem,
    RunSummary,
    SplitZone,
    Strategy,
)

__all__ = [
    "DatasetSplit",
    "EvaluationOutput",
    "Problem",
    "RunSummary",
    "SplitZone",
    "Strategy",
]
