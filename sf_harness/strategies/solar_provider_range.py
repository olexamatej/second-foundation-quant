"""Oracle test of the opening providers' attainable daily energy range."""

import numpy as np

from bot import solar_geometry as solar
from sf_harness.problems.market import TIME
from sf_harness.strategies.solar_geometry import SolarForecast


class SolarProviderRangeOracle(SolarForecast):
    name = "solar_provider_range_oracle"
    ORACLE = True

    def fit_predict(self, split, params):
        forecast = super().fit_predict(split, {"solar_geometry": True})
        test = split.test_df
        for _, day in test.groupby(test[TIME].dt.floor("D"), sort=False):
            native = forecast[day.index]
            energy = native.sum()
            if energy <= 0:
                continue
            provider = day[solar.PROVIDER_COLS].sum().to_numpy()
            goal = np.clip(day["solar_mw"].sum(), provider.min(), provider.max())
            forecast[day.index] = np.clip(native * goal / energy, 0, day["solar_installed_mw"].to_numpy())
        return forecast
