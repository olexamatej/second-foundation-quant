"""Template for a 1-mechanic = 1-flag candidate strategy.

Run directly without editing strategies/__init__.py:
  sf-harness eval --problem epf_de_synth --strategy src.strategies.template:CandidateStrategy
"""

from __future__ import annotations

from typing import Any

import numpy as np

from src.core import DatasetSplit
from src.strategies.robust import causal_fill


class CandidateStrategy:
    """Every new mechanic lives behind a DEFAULTS flag whose default reproduces the baseline."""

    name = "candidate"
    DEFAULTS: dict[str, Any] = {
        "use_new_mechanic": False,
    }

    def fit_predict(self, split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
        split = causal_fill(split)  # past-only gap fill; keeps `doctor` green
        use_new_mechanic = bool(params["use_new_mechanic"])
        _ = use_new_mechanic
        raise NotImplementedError("Implement strictly causal fit on train_df -> predict test_df.")
