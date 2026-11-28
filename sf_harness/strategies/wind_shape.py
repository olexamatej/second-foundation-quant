"""Forecast and spread gates for a daily wind shape correction."""

import numpy as np

from bot import _v2_core as v2, wind_daily, wind_power
from sf_harness.problems.market import TIME
from sf_harness.strategies.wind_power import SolarV2RS, WindForecast
from sf_harness.strategies.wind_revision import WindResidualOracle


class WindShapeForecast(WindForecast):
    name = "wind_shape_forecast"
    FLAG = "wind_daily_shape"
    DEFAULTS = {FLAG: False}
    adjustment_mw = staticmethod(wind_daily.shape_adjustment_mw)

    def fit_predict(self, split, params):
        forecast = super().fit_predict(split, WindForecast.DEFAULTS)
        if params[self.FLAG]:
            test = split.test_df[[TIME, *split.feature_cols]]
            training_end = int(v2.training_arrays()["t"].max()) + 1
            for _, day in test.groupby(test[TIME].dt.floor("D"), sort=False):
                cutoff = min(day["gate_utc"].iloc[0].value, training_end)
                extras = all(c in day and day[c].notna().all() for c in v2.EXTRA_COLS)
                capacity = day["wind_installed_mw"].to_numpy()
                original = forecast[day.index]
                correction = self.adjustment_mw(day, cutoff, extras, original)
                forecast[day.index] = np.clip(original + correction, 0, capacity)
        return forecast


class V2RSWindShape(SolarV2RS):
    name = "v2rs_wind_shape"
    FLAG = WindShapeForecast.FLAG
    DEFAULTS = SolarV2RS.DEFAULTS | WindShapeForecast.DEFAULTS
    adjustment_mw = staticmethod(wind_daily.shape_adjustment_mw)

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        spread = super().adjust_spread(split, params, day, spread, cutoff, extras)
        if params[self.FLAG]:
            model = v2.fitted(cutoff, extras, wind_power.PENALTY)
            original = wind_power.v2_forecast_mw(day, model)
            correction = self.adjustment_mw(day, cutoff, extras, original)
            spread = spread + correction * wind_power.price_per_gw(model) / 1000
        return spread


class PerfectSmoothWindShape(WindResidualOracle):
    def component(self, residual):
        if len(residual) != wind_daily.HOURS:
            return np.zeros_like(residual)
        return wind_daily.BASIS @ (residual @ wind_daily.BASIS)


class WindDailyLevelForecast(WindShapeForecast):
    name = "wind_daily_level_forecast"
    FLAG = "wind_daily_level"
    DEFAULTS = {FLAG: False}
    adjustment_mw = staticmethod(wind_daily.level_adjustment_mw)


class V2RSWindDailyLevel(V2RSWindShape):
    name = "v2rs_wind_daily_level"
    FLAG = WindDailyLevelForecast.FLAG
    DEFAULTS = SolarV2RS.DEFAULTS | WindDailyLevelForecast.DEFAULTS
    adjustment_mw = staticmethod(wind_daily.level_adjustment_mw)


class V2RSWindDailyMean(V2RSWindShape):
    name = "v2rs_wind_daily_mean"
    FLAG = "wind_daily_mean"
    DEFAULTS = SolarV2RS.DEFAULTS | {FLAG: False}
    adjustment_mw = staticmethod(wind_daily.mean_adjustment_mw)
