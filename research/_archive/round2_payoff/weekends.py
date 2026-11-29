"""Weekend scoring for the isolated Round 2 conditional-payoff study."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch

import numpy as np
import pandas as pd

from sf_harness.problems.live_market import PRICE, SETTLEMENT

from research.round2_payoff import study

class WeekendReplay(study.Round2):
    name = "round2_weekends"

    def score(self, split, y_pred):
        all_days = split.test_df["delivery_utc"].iloc[::24]
        weekend_dates = set(all_days[all_days.dt.day_of_week >= 5].dt.date)
        paired_dates = {
            day for day in weekend_dates
            if day + timedelta(days=1 if day.weekday() == 5 else -1) in weekend_dates
        }
        keep_days = all_days.dt.date.isin(paired_dates).to_numpy()
        if not keep_days.any():
            raise ValueError("No complete Saturday–Sunday pairs in the scoring window")
        keep = np.repeat(keep_days, 24)
        paired = replace(split, test_df=split.test_df.loc[keep].reset_index(drop=True))
        orders = y_pred[keep]
        output = super().score(paired, orders)
        output.regimes = ["Saturday" if day.weekday() == 5 else "Sunday"
                          for day in all_days[keep_days].dt.date]
        output.extra_metrics["paired_weekends"] = int(keep_days.sum() // 2)
        add_execution_diagnostics(output.extra_metrics, paired.test_df, orders)
        return output


def add_execution_diagnostics(metrics, frame, orders):
    side, limit, mw = orders.transpose(2, 0, 1)
    da = frame[PRICE].to_numpy()[:, None]
    spread = frame[SETTLEMENT].to_numpy()[:, None] - da
    qualifies = ((side == 1) & (limit >= da)) | ((side == -1) & (limit <= da))
    aggressive = ((side == 1) & (da <= frame["price_cap"].to_numpy()[:, None])) | (
        (side == -1) & (da >= frame["price_floor"].to_numpy()[:, None])
    )
    signed_edge = side * spread
    for label, sign in (("buy", 1), ("sell", -1)):
        offered = np.where(side == sign, mw, 0.0)
        filled = np.where(qualifies, offered, 0.0)
        right = signed_edge > 0
        wrong = signed_edge < 0
        metrics.update({
            f"{label}_offered_mwh": float(offered.sum()),
            f"{label}_filled_mwh": float(filled.sum()),
            f"{label}_wrong_way_mwh": float(filled[wrong].sum()),
            f"{label}_right_pnl": float((filled * signed_edge)[right].sum()),
            f"{label}_wrong_pnl": float((filled * signed_edge)[wrong].sum()),
            f"{label}_at_cap_pnl": float((offered * signed_edge * aggressive).sum()),
        })

    days = frame["delivery_utc"].iloc[::24]
    gap = []
    for d, gate in zip(days, frame["gate"].iloc[::24]):
        counts = gate.spreads["delivery_utc"].dt.normalize().value_counts()
        complete = counts[counts == 24]
        gap.append(complete.empty or (d.normalize() - complete.index.max()).days > 7)
    gap = np.asarray(gap)
    daily_pnl = (np.where(qualifies, mw, 0.0) * signed_edge).sum(axis=1).reshape(-1, 24).sum(axis=1)
    metrics["gap_days"] = int(gap.sum())
    metrics["gap_pnl"] = float(daily_pnl[gap].sum())


class WeekendPolicy:
    name = "round2_weekend_hour_pooling"
    DEFAULTS = {"weekend_hour_pooling": False}

    def fit_predict(self, split, params):
        return study.payoff_orders(split, weekend_hour_pooling=params["weekend_hour_pooling"])


def main():
    import sf_harness.cli as cli
    from sf_harness import problems

    registry = problems._build_registry
    with patch.object(problems, "_build_registry", side_effect=lambda: {**registry(), WeekendReplay.name: WeekendReplay()}):
        return cli.main()


if __name__ == "__main__":
    raise SystemExit(main())
