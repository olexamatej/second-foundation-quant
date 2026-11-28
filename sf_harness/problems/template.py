"""Problem template: copy this file to `<problem>.py` and register it in `problems/__init__.py`."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from sf_harness.core import DatasetSplit, EvaluationOutput, SplitZone


class TemplateProblem:
    """Skeleton adapter (~50 lines) to plug any new hackathon dataset into sf-harness."""

    name = "template"
    metric_name = "score"
    higher_is_better = True
    # Gate knobs, decided in SETUP_DECISIONS.md (G1-G3); leave them out for the defaults (t + bootstrap bind).
    # risk_penalty = 0.5           # k in risk_adj = mean - k*sd; 0 = plain mean (no variance penalty)
    # gate_alpha = 0.05            # one-sided level of the t check, before Bonferroni on select
    # gate_checks = (...)          # checks that decide PASS (core.GATE_CHECKS); the others print as info

    def load_full_data(self, allow_holdout: bool = False) -> pd.DataFrame:
        raise NotImplementedError("Load dataset and strip holdout when allow_holdout=False.")

    def load_split(self, zone: SplitZone) -> DatasetSplit:
        raise NotImplementedError(
            "Return strictly chronological DatasetSplit(zone, train, test, rows_per_period=<rows per "
            "gate closure: 24 hourly, 96 for 15-min>, feature_cols=<EVERY column known at gate closure>; "
            "the causality probe treats all other numeric columns as unknown). Fresh state per fold "
            "(sim: inventory=0 + uncounted warm-up; ML: purge >= label horizon). Data too short for a holdout: raise ValueError for zone "
            "'holdout'; select is then the last offline check. See the sf-setup skill."
        )

    def score(self, split: DatasetSplit, y_pred: np.ndarray) -> EvaluationOutput:
        raise NotImplementedError(
            "Return per-period scores + optional regimes/timestamps. Bidding problems: add extras "
            "oracle_PnL (perfect actions, L2) and capture = PnL / oracle_PnL (see auction_sim)."
        )

    def selfcheck(self) -> list[tuple[str, bool, str]]:
        raise NotImplementedError(
            "Return [(name, ok, detail)] known-answer checks for `sf-harness selfcheck`: reproduce the "
            "organisers' example PnL to the cent here (see AuctionSimProblem.selfcheck)."
        )

    def load_submission_split(self, allow_holdout: bool = False) -> DatasetSplit:
        raise NotImplementedError(
            "Return DatasetSplit('submission', train=<every labelled row; holdout rows only when "
            "allow_holdout>, test=<the organisers' unlabelled test file, target column present as NaN>). "
            "`freeze` refits the frozen recipe on it and writes the submission. Delete this method if "
            "the organisers score our predictions on data we already have."
        )

    def write_submission(self, split: DatasetSplit, y_pred: np.ndarray, path: Path) -> Path:
        raise NotImplementedError(
            "Write the organisers' exact submission file format (columns, order, header, decimals) for "
            "split.test_df + y_pred to `path` with the right suffix, and return that path. "
            "`freeze` calls it -> final/<run_id>/submission.<ext>."
        )
