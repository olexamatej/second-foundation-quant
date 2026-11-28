"""Order allocation by wind uncertainty at a matched daily volume budget."""

import numpy as np
import pandas as pd

from bot import _v2_core as v2, wind_power
from sf_harness.problems.market import TIME
from sf_harness.strategies.wind_power import SolarV2RS


class UniformWindRiskBudget(SolarV2RS):
    name = "v2rs_wind_uniform_budget"

    def fit_predict(self, split, params):
        book = super().fit_predict(split, params)
        book[..., 1] *= 0.5
        return book


def allocate(book: np.ndarray, risk: np.ndarray) -> None:
    """Spend half of the original offered MW, lowest uncertainty first."""
    volume = np.abs(book[..., 1]).sum(axis=1)
    order = np.argsort(risk, kind="stable")
    ranked = volume[order]
    before = ranked.cumsum() - ranked
    awarded = np.clip(0.5 * volume.sum() - before, 0, ranked)
    scale = np.divide(awarded, ranked, out=np.zeros_like(ranked), where=ranked > 0)
    book[order, :, 1] *= scale[:, None]


class PerfectWindRiskBudget(SolarV2RS):
    ORACLE = True

    def fit_predict(self, split, params):
        book = super().fit_predict(split, params)
        days = split.test_df[TIME].dt.floor("D")
        fit_end = int(v2.training_arrays()["t"].max()) + 1
        for _, day in split.test_df.groupby(days, sort=False):
            cutoff = min(day["gate_utc"].iloc[0].value, fit_end)
            extras = all(c in day and day[c].notna().all() for c in v2.EXTRA_COLS)
            native = wind_power.v2_forecast_mw(day, v2.fitted(cutoff, extras, wind_power.PENALTY))
            daily_book = book[day.index]
            allocate(daily_book, np.abs(day["wind_mw"].to_numpy() - native))
            book[day.index] = daily_book
        return book
