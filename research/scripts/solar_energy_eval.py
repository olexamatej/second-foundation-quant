"""Run sf-harness eval with daily solar energy and a forward live scoring window."""

from dataclasses import replace
import os
import sys

import numpy as np
import pandas as pd

from bot.solar_geometry import PROVIDER_COLS
from sf_harness import cli, problems
from sf_harness.core import compute_data_fingerprint
from sf_harness.problems.market import TIME, MarketProblem
from sf_harness.problems.solar import SolarProblem

ENERGY = "solar_daily_energy_live"
ARCHIVE_ENERGY = "solar_daily_energy_archive"
FRESH = "market_live_solar_june"
START = pd.Timestamp(os.environ.get("SF_SOLAR_SCORE_FROM", "1900-01-01"), tz="UTC")


def window(split, prediction):
    rows = split.test_df
    keep = rows[TIME].ge(START)
    return replace(split, test_df=rows.loc[keep].reset_index(drop=True)), prediction[keep.to_numpy()]


class EnergyProblem(SolarProblem):
    metric_name = "daily_energy_MAE_MWh"

    def __init__(self, name):
        super().__init__(name)
        self.metric_name = "daily_energy_MAE_MWh"

    def score(self, split, prediction):
        split, prediction = window(split, prediction)
        hourly = super().score(split, prediction)
        rows = split.test_df
        error = pd.Series(prediction - rows["solar_mw"].to_numpy()).groupby(rows[TIME].dt.floor("D")).sum()
        daily = rows.groupby(rows[TIME].dt.floor("D"))[["solar_mw", *PROVIDER_COLS]].sum()
        methods = daily[PROVIDER_COLS]
        actual = daily["solar_mw"]
        return replace(
            hourly, period_scores=error.abs().to_numpy(), y_true=None, y_pred=None, timestamps=None,
            extra_metrics={
                "energy_bias_MWh": float(error.mean()),
                "energy_RMSE_MWh": float(np.sqrt((error ** 2).mean())),
                "above_all_providers": float(actual.gt(methods.max(axis=1)).sum()),
                "below_all_providers": float(actual.lt(methods.min(axis=1)).sum()),
            },
        )


class FreshMarket(MarketProblem):
    def score(self, split, predictions):
        full = super().score(split, predictions)
        scored, scored_predictions = window(split, predictions)
        fresh = super().score(scored, scored_predictions)
        return replace(fresh, data_fingerprint=compute_data_fingerprint(
            self.name, split.zone, fresh.period_ids, None,
            {"full_context": full.data_fingerprint, "scored_window": fresh.data_fingerprint},
        ))


if __name__ == "__main__":
    default_problem = cli.get_problem
    custom = {
        ENERGY: EnergyProblem(ENERGY),
        ARCHIVE_ENERGY: EnergyProblem(ARCHIVE_ENERGY),
        FRESH: FreshMarket(FRESH, None),
    }
    problems.MARKET_CAPS.update(dict.fromkeys(custom))
    cli.get_problem = lambda name: custom[name] if name in custom else default_problem(name)
    raise SystemExit(cli.main(["eval", "--zone", "dev", *sys.argv[1:]]))
