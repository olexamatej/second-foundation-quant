"""Calibrate geometry's daily energy using recent settled live solar."""

import numpy as np
import pandas as pd

from bot import _v2_core as v2, solar_geometry as solar, strategy_v2
from sf_harness.problems.market import TIME
from sf_harness.problems.solar import SolarProblem
from sf_harness.strategies.solar_geometry import SolarForecast
from sf_harness.strategies.wind_power import SolarV2RS

WINDOW = pd.Timedelta(days=14)
PRIOR_DAYS = 14


def daily_scales(rows, forecast, truth):
    """Fit the scale on whole days with all 24 labels released by the gate."""
    day = rows[TIME].dt.floor("D")
    capacity = rows["solar_installed_mw"].to_numpy()
    periods = pd.DataFrame({
        "day": day,
        "end": rows["end_utc"],
        "gate": rows["gate_utc"],
        "forecast": forecast / capacity,
        "actual": truth / capacity,
    }).groupby("day", sort=True).agg(
        end=("end", "max"),
        gate=("gate", "min"),
        forecast=("forecast", "sum"),
        actual=("actual", "sum"),
        available=("actual", "count"),
    )

    scales = pd.Series(1.0, index=periods.index)
    for delivery_day, gate in periods["gate"].items():
        past = periods.loc[
            periods["end"].between(gate - WINDOW, gate)
            & periods["available"].eq(24)
            & periods.index.to_series().lt(delivery_day)
        ]
        x = past["forecast"].to_numpy()
        weight = x @ x
        if weight > 0:
            error = past["actual"].to_numpy() - x
            scales.loc[delivery_day] += (x @ error) / weight * len(past) / (len(past) + PRIOR_DAYS)
    return scales


class SolarAdaptiveEnergyForecast(SolarForecast):
    name = "solar_adaptive_energy_forecast"
    DEFAULTS = {"solar_adaptive_energy": False}

    def fit_predict(self, split, params):
        geometry = super().fit_predict(split, {"solar_geometry": True})
        if not params["solar_adaptive_energy"]:
            return geometry
        rows = split.test_df
        scales = daily_scales(rows, geometry, rows["solar_mw"].to_numpy())
        scale = rows[TIME].dt.floor("D").map(scales).to_numpy()
        return np.clip(geometry * scale, 0, rows["solar_installed_mw"].to_numpy())


class V2RSSolarAdaptiveEnergy(SolarV2RS):
    name = "v2rs_solar_adaptive_energy"
    DEFAULTS = SolarV2RS.DEFAULTS | SolarAdaptiveEnergyForecast.DEFAULTS

    def fit_predict(self, split, params):
        self._scales = None
        if params["solar_adaptive_energy"]:
            rows = split.test_df
            truth = SolarProblem("solar_live").live_truth().set_index(TIME, verify_integrity=True)["solar_mw"]
            geometry = SolarForecast().fit_predict(split, {"solar_geometry": True})
            self._scales = daily_scales(rows, geometry, truth.reindex(rows[TIME]).to_numpy())
        return super().fit_predict(split, params)

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        spread = super().adjust_spread(split, params, day, spread, cutoff, extras)
        if self._scales is None:
            return spread
        original = solar.forecast_mw(day, cutoff, extras)
        scale = self._scales.at[day[TIME].iloc[0].floor("D")]
        forecast = np.clip(original * scale, 0, day["solar_installed_mw"].to_numpy())
        model = v2.fitted(cutoff, extras, strategy_v2.LAM)
        return spread + (forecast - original) * solar.price_per_gw(model) / 1000
