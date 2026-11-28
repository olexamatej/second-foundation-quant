"""Template for a 1-mechanic = 1-flag candidate strategy.

Run directly without editing strategies/__init__.py:
  sf-harness eval --problem auction_sim --strategy sf_harness.strategies.template:CandidateStrategy

`signal` (forecast) and `act` (execution) are separate so the oracle waterfall can swap the signal
for the truth and keep our execution:
  L0  --params '{}'                                      ours
  L1  --params '{"oracle_signal": true}'                 perfect signal + our `act`
  L1+noise --params '{"oracle_signal": true, "noise_sd": <our RMSE>}'   best forecast at our RMSE
All levels in one call: sf-harness waterfall --problem <p> --strategy <this strategy>
"""

from __future__ import annotations

from typing import Any

import numpy as np

from sf_harness.core import ORACLE_SIGNAL, DatasetSplit
from sf_harness.strategies.oracle import truth
from sf_harness.strategies.robust import causal_fill


class CandidateStrategy:
    """Every new mechanic lives behind a DEFAULTS flag whose default reproduces the baseline."""

    name = "candidate"
    DEFAULTS: dict[str, Any] = {
        "use_new_mechanic": False,
        ORACLE_SIGNAL: False,  # dev only; `ablate` never flips it
        "noise_sd": 0.0,  # oracle_signal degraded to this RMSE (calibrated, see oracle.truth)
        "day_shift_sd": 0.0,  # oracle_signal noise (one level shift per period): level vs shape
    }

    def fit_predict(self, split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
        split = causal_fill(split)  # past-only gap fill; keeps `stress` green
        sig = truth(split, params) if params[ORACLE_SIGNAL] else self.signal(split, params)
        return self.act(sig, split, params)

    def signal(self, split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
        """Strictly causal forecast of the target for every test row (fit on train_df only).

        Day-ahead refit each period on everything known so far (`sf_harness.strategies.robust`):
            X = lambda df: np.c_[np.ones(len(df)), df["Signal"]]  # lstsq survives zero features
            fit = lambda known: np.linalg.lstsq(X(known), known[split.target_col], rcond=None)[0]
            predict = lambda beta, block: X(block) @ beta
            return walk_forward(split, fit, predict)
        """
        _ = bool(params["use_new_mechanic"])
        raise NotImplementedError("Implement strictly causal fit on train_df -> forecast test_df.")

    def act(self, signal: np.ndarray, split: DatasetSplit, params: dict[str, Any]) -> np.ndarray:
        """Execution: forecast -> action (bid, volume; 0 = abstain). Identity for pure forecasting."""
        return signal
