"""Dev-only solar oracle attribution on settled live delivery days."""

import numpy as np

from bot import _v2_core as v2, solar_geometry as solar, strategy_v2
from sf_harness.problems.market import TIME
from sf_harness.problems.solar import SolarProblem
from sf_harness.strategies.wind_power import SolarV2RS


class PerfectLiveSolar(SolarV2RS):
    name = "perfect_live_solar"
    ORACLE = True

    def fit_predict(self, split, params):
        truth = SolarProblem("solar_live").live_truth().set_index(TIME, verify_integrity=True)["solar_mw"]
        self._truth = truth.reindex(split.test_df[TIME])
        if not np.isfinite(self._truth).all():
            raise ValueError("Live solar headroom requires a settled solar observation for each product")
        return super().fit_predict(split, params)

    def correction(self, forecast, actual):
        return actual - forecast

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        baseline = super().adjust_spread(split, params, day, spread, cutoff, extras)
        forecast = solar.forecast_mw(day, cutoff, extras)
        actual = self._truth.reindex(day[TIME]).to_numpy()
        model = v2.fitted(cutoff, extras, strategy_v2.LAM)
        return baseline + self.correction(forecast, actual) * solar.price_per_gw(model) / 1000


def daily_level(forecast, actual):
    energy = forecast.sum()
    if energy <= 0:
        raise ValueError("The daily solar forecast must have positive energy to split level and shape")
    return forecast / energy * (actual.sum() - energy)


class PerfectLiveSolarLevel(PerfectLiveSolar):
    name = "perfect_live_solar_level"

    def correction(self, forecast, actual):
        return daily_level(forecast, actual)


class PerfectLiveSolarShape(PerfectLiveSolar):
    name = "perfect_live_solar_shape"

    def correction(self, forecast, actual):
        return super().correction(forecast, actual) - daily_level(forecast, actual)
