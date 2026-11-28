"""Dev-only tests of a nuclear-specific correction to pooled thermal returns."""

from functools import lru_cache

import numpy as np
import pandas as pd

from bot import _v1_core as v1, _v2_core as v2, strategy_v2
from bot.features import load_category, notices_as_of, returning_outage_hourly
from sf_harness.problems.market import TIME
from sf_harness.strategies.v2rb_replay import V2RBReplay

NUCLEAR_MW = "returning_nuclear_mw"
THERMAL = tuple(v2.TARGETS).index("thermal")
HOUR = pd.Timedelta(hours=1)


def nuclear_returns(notices, products, gate):
    known = notices_as_of(notices, gate)
    nuclear = known[known["unit_id"].str.fullmatch(r"NUC\d+", na=False)]
    return returning_outage_hourly(nuclear, products, gate).rename(NUCLEAR_MW)


@lru_cache(maxsize=1)
def archive_nuclear_returns():
    history = v2.history_frame()
    notices = load_category(v2._archive(), "thermal_notices")
    return pd.concat([
        nuclear_returns(notices, rows.index, date - 12 * HOUR)
        for date, rows in history.groupby(history.index.floor("D"))
    ])


def thermal_price_per_gw(model):
    coefficients, _, scale = model["final"]
    return float(coefficients[-1] / scale[-1] * model["c"][THERMAL + 1])


@lru_cache(maxsize=1)
def training_nuclear_gw():
    timestamps = pd.to_datetime(v2.training_arrays()["t"], utc=True)
    return archive_nuclear_returns().reindex(timestamps).to_numpy() / 1000


@lru_cache(maxsize=8)
def nuclear_coefficient(cutoff, latest_settled_start):
    model = v2.fitted(cutoff, True, strategy_v2.LAM)
    training = v2.training_arrays()
    nuclear_gw = training_nuclear_gw()
    rows = (training["t"] < cutoff) & (training["t"] <= latest_settled_start) & (nuclear_gw > 0)
    exposure = nuclear_gw[rows]
    if not len(exposure):
        return 0.0
    pred = v1.ridge_predict(model["imb"][THERMAL], training["I"][rows])
    residual = training["E"][rows, THERMAL] - pred
    return float(exposure @ residual / (exposure @ exposure))


def nuclear_spread_offset(day, cutoff, model):
    latest_settled_start = (pd.Timestamp(day["gate_utc"].iloc[0]) - HOUR).value
    correction_gw = day[NUCLEAR_MW].to_numpy() / 1000
    return correction_gw * nuclear_coefficient(cutoff, latest_settled_start) * thermal_price_per_gw(model)


class NuclearReturns(V2RBReplay):
    name = "nuclear_returns"
    DEFAULTS = V2RBReplay.DEFAULTS | {"nuclear_returns": False}

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        if not params["nuclear_returns"] or not extras or not day[NUCLEAR_MW].gt(0).any():
            return spread
        model = v2.fitted(cutoff, extras, strategy_v2.LAM)
        return spread + nuclear_spread_offset(day, cutoff, model)


class PerfectThermalOnNuclearReturns(NuclearReturns):
    name = "perfect_thermal_on_nuclear_returns"
    ORACLE = True

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        active = day[NUCLEAR_MW].gt(0).to_numpy()
        if not extras or not active.any():
            return spread
        model = v2.fitted(cutoff, extras, strategy_v2.LAM)
        features = v2.imbalance_features(v2.with_da_view(day), extras)[model["I_names"]].to_numpy()
        pred = v1.ridge_predict(model["imb"][THERMAL], features)
        actual_col, announced_col = v2.TARGETS["thermal"]
        actual = split.test_df.set_index(TIME)[actual_col].reindex(day[TIME]).to_numpy()
        thermal_error_gw = (actual - day[announced_col].to_numpy()) / 1000 - pred
        return spread + np.where(active, thermal_error_gw * thermal_price_per_gw(model), 0.0)


class NuclearReturnsSpread(NuclearReturns):
    name = "nuclear_returns_spread"

    def fit_predict(self, split, params):
        self.spread_by_hour = {}
        super().fit_predict(split, params)
        return split.test_df[TIME].map(self.spread_by_hour).to_numpy()

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        forecast = super().adjust_spread(split, params, day, spread, cutoff, extras)
        self.spread_by_hour.update(zip(day[TIME], forecast))
        return forecast
