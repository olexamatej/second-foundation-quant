"""Evaluate the frozen Saturday filter on the organizer's Round 2 replay."""

from __future__ import annotations

from dataclasses import replace
import os
from unittest.mock import patch

import numpy as np
import pandas as pd

from research.round2_saturday.replay import Round2
from sf_harness.problems.live_market import PRICE, SETTLEMENT, Gate
from sf_harness.problems.round2_official import Round2Official


class OfficialSaturdayReplay(Round2Official):
    name = "round2_saturday_official"

    def load_split(self, zone):
        official = super().load_split(zone)
        if not os.environ.get("SF_MARKET_DB"):
            return official
        capture_problem = Round2()
        captured = capture_problem.load_split(zone)
        manifest = self.snapshot["manifest"]
        capture = capture_problem.snapshot
        if (manifest["game"], manifest["history_revision"]) != (capture["game"], capture["revision"]):
            raise ValueError("Organizer and capture game revisions differ")
        left = official.test_df.set_index("delivery_utc")
        right = captured.test_df.set_index("delivery_utc")
        overlap = left.index.intersection(right.index)
        np.testing.assert_allclose(left.loc[overlap, [PRICE, SETTLEMENT]],
                                   right.loc[overlap, [PRICE, SETTLEMENT]], rtol=0, atol=1e-8)
        later = captured.test_df[captured.test_df["delivery_utc"] > left.index.max()]
        frame = pd.concat([official.test_df, later], ignore_index=True)
        tape = frame[["delivery_utc", PRICE]].rename(columns={PRICE: "da"})
        tape["spread"] = frame[SETTLEMENT] - frame[PRICE]
        ends = pd.DatetimeIndex(tape["delivery_utc"] + pd.Timedelta(hours=1))
        for row in range(0, len(frame), 24):
            brief = frame.at[row, "gate"].brief
            cutoff = ends.searchsorted(pd.Timestamp(brief["simulated_gate_at"]), side="right")
            frame.at[row, "gate"] = Gate(brief, tape.iloc[:cutoff])
        self.snapshot["capture_extension"] = capture
        self.snapshot["extension_overlap_hours"] = len(overlap)
        return replace(official, test_df=frame)

    def score(self, split, y_pred):
        output = super().score(split, y_pred)
        days = split.test_df["delivery_utc"].iloc[::24].dt.day_of_week
        output.regimes = np.where(days == 5, "Saturday", np.where(days == 6, "Sunday", "weekday")).tolist()
        output.extra_metrics["saturdays"] = int((days == 5).sum())
        output.extra_metrics["sundays"] = int((days == 6).sum())
        return output


def main():
    import sf_harness.cli as cli
    from sf_harness import problems

    registry = problems._build_registry
    with patch.object(problems, "_build_registry",
                      side_effect=lambda: {**registry(), OfficialSaturdayReplay.name: OfficialSaturdayReplay()}):
        return cli.main()


if __name__ == "__main__":
    raise SystemExit(main())
