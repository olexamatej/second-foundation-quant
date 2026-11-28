"""Direct wind and price-spread evaluation of provider revision trajectories."""

from __future__ import annotations

import numpy as np

from bot import _v2_core as v2, wind_power, wind_revision
from sf_harness.problems.market import TIME
from sf_harness.strategies.solar_geometry import V2RBGeometry
from sf_harness.strategies.wind_power import SolarV2RS, WindForecast


class WindRevisionForecast(WindForecast):
    name = "wind_revision_forecast"
    DEFAULTS = {"wind_revision": False}

    def fit_predict(self, split, params):
        if not params["wind_revision"]:
            return super().fit_predict(split, WindForecast.DEFAULTS)
        test = split.test_df[[TIME, *split.feature_cols]]
        forecast = np.empty(len(test))
        training_end = int(v2.training_arrays()["t"].max()) + 1
        for _, day in test.groupby(test[TIME].dt.floor("D"), sort=False):
            cutoff = min(day["gate_utc"].iloc[0].value, training_end)
            extras = all(c in day and day[c].notna().all() for c in v2.EXTRA_COLS)
            _, adjusted = wind_revision.forecast_pair(day, cutoff, extras)
            forecast[day.index] = np.clip(adjusted, 0, day["wind_installed_mw"].to_numpy())
        return forecast


class V2RSWindRevision(SolarV2RS):
    name = "v2rs_wind_revision"
    DEFAULTS = SolarV2RS.DEFAULTS | WindRevisionForecast.DEFAULTS

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        spread = super().adjust_spread(split, params, day, spread, cutoff, extras)
        if params["wind_revision"]:
            original, adjusted = wind_revision.forecast_pair(day, cutoff, extras)
            model = v2.fitted(cutoff, extras, wind_power.PENALTY)
            spread = spread + (adjusted - original) * wind_power.price_per_gw(model) / 1000
        return spread


class WindResidualOracle(V2RBGeometry):
    """Attribute wind headroom to daily level versus within-day timing and shape."""
    ORACLE = True

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        spread = super().adjust_spread(split, params, day, spread, cutoff, extras)
        model = v2.fitted(cutoff, extras, wind_power.PENALTY)
        actual = split.test_df.set_index(TIME)["wind_mw"].reindex(day[TIME]).to_numpy()
        residual = actual - wind_power.v2_forecast_mw(day, model)
        correction = self.component(residual)
        return spread + correction * wind_power.price_per_gw(model) / 1000


class PerfectWindDailyLevel(WindResidualOracle):
    def component(self, residual):
        return residual.mean()


class PerfectWindHourlyShape(WindResidualOracle):
    def component(self, residual):
        return residual - residual.mean()
