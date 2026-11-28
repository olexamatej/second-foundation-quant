"""Dev diagnostics for residual load and the low-priced thermal offer block."""

from dataclasses import replace
from functools import cache
from hashlib import sha256

import numpy as np
import pandas as pd

from bot import _v1_core as v1, _v2_core as v2, strategy_v2
from bot.features import load_category, notice_unavailable_hourly, notices_as_of
from sf_harness import cli, problems
from sf_harness.core import compute_data_fingerprint
from sf_harness.problems.market import MAX_ORDERS_PER_SIDE, TIME, MarketProblem, archive_curves
from sf_harness.strategies.v2rb_replay import SPREAD, V2RBReplay

RESIDUAL = "residual_load"
OUTAGE = "announced_nuclear_unavailable_mw"
CHEAP_OFFERS = "cheap_thermal_offers"
RESIDUAL_PANEL = "residual_load_archive"
NUCLEAR_PANEL = "nuclear_offer_archive"
MIDDAY = range(10, 16)
EVENING = range(16, 22)
HOUR = pd.Timedelta(hours=1)
RESIDUAL_SIGNS = np.array([-1, -1, 1])
FUNDAMENTALS = ("solar", "wind", "load")


def raw_residual(day):
    blend = v2.with_da_view(day)
    return blend["load_da"] - blend["solar_da"] - blend["wind_da"]


def structural_inputs(day, model, extras):
    return v2.imbalance_features(v2.with_da_view(day), extras)[model["I_names"]].to_numpy()


def predicted_imbalance(features, model):
    return np.column_stack([v1.ridge_predict(ridge, features) for ridge in model["imb"][:3]])


def actual_imbalance(day, actual):
    blend = v2.with_da_view(day)
    return np.column_stack([
        (actual[v2.TARGETS[tech][0]].to_numpy() - blend[v2.TARGETS[tech][1]].to_numpy()) / 1000
        for tech in FUNDAMENTALS
    ])


def spread_per_gw(model):
    coefficients, _, scale = model["final"]
    return model["c"][1:4] * (coefficients[-1] / scale[-1])


@cache
def hourly_imbalance_bias(cutoff, gate, extras):
    """Observed minus fitted imbalance by hour over recently settled complete days."""
    model = v2.fitted(cutoff, extras, strategy_v2.LAM)
    data = v2.training_arrays()
    settled = gate.floor("D")
    begin = settled - pd.Timedelta(days=28)
    past = (data["t"] >= begin.value) & (data["t"] < min(settled.value, cutoff))
    columns = [data["I_names"].index(name) for name in model["I_names"]]
    fitted = predicted_imbalance(data["I"][np.ix_(past, columns)], model)
    errors = data["E"][past, :3] - fitted
    hours = pd.to_datetime(data["t"][past], utc=True).hour
    return pd.DataFrame(errors, index=hours).groupby(level=0).mean().reindex(range(24), fill_value=0).to_numpy()


def hourly_adjustment(day, cutoff, extras):
    gate = day["gate_utc"].iloc[0]
    hours = day[TIME].dt.hour.to_numpy()
    active = np.isin(hours, [*MIDDAY, *EVENING])
    return hourly_imbalance_bias(cutoff, gate, extras)[hours] * active[:, None]


class ResidualLoadForecast:
    name = "residual_load_forecast"
    DEFAULTS = {"v2_correction": False, "hourly_bias": False}

    def fit_predict(self, split, params):
        known = split.test_df[[TIME, *split.feature_cols]]
        forecast = raw_residual(known).to_numpy(copy=True)
        if params["v2_correction"]:
            for _, day in known.groupby(known[TIME].dt.floor("D"), sort=False):
                gate = day["gate_utc"].iloc[0]
                model = v2.fitted(gate.value, True, strategy_v2.LAM)
                f = structural_inputs(day, model, True)
                imbalance = predicted_imbalance(f, model)
                if params["hourly_bias"]:
                    imbalance += hourly_adjustment(day, gate.value, True)
                forecast[day.index] += 1000 * (imbalance @ RESIDUAL_SIGNS)
        return forecast


class HourlyResidualBias(V2RBReplay):
    name = "hourly_residual_bias"
    DEFAULTS = V2RBReplay.DEFAULTS | {"hourly_bias": False}

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        if not params["hourly_bias"]:
            return spread
        model = v2.fitted(cutoff, extras, strategy_v2.LAM)
        return spread + hourly_adjustment(day, cutoff, extras) @ spread_per_gw(model)


class PerfectResidualLoad(V2RBReplay):
    name = "perfect_residual_load"
    ORACLE = True
    hours = range(24)

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        active = day[TIME].dt.hour.isin(self.hours).to_numpy()
        model = v2.fitted(cutoff, extras, strategy_v2.LAM)
        observed = split.test_df.set_index(TIME).reindex(day[TIME])
        truth = actual_imbalance(day, observed)
        predicted = predicted_imbalance(structural_inputs(day, model, extras), model)
        improvement = (truth - predicted) @ spread_per_gw(model)
        return spread + np.where(active, improvement, 0)


class PerfectMiddayResidualLoad(PerfectResidualLoad):
    name = "perfect_midday_residual_load"
    hours = MIDDAY


class PerfectEveningResidualLoad(PerfectResidualLoad):
    name = "perfect_evening_residual_load"
    hours = EVENING


@cache
def nuclear_offer_inputs():
    notices = load_category(v2._archive(), "thermal_notices")
    history = v2.history_frame()
    unavailable = []
    for date, day in history.groupby(history.index.floor("D")):
        gate = date - 12 * HOUR
        known = notices_as_of(notices, gate)
        nuclear = known[known["unit_id"].str.fullmatch(r"NUC\d+", na=False)]
        unavailable.append(notice_unavailable_hourly(nuclear, day.index, gate).rename(OUTAGE))

    def supply_at(price, price_points, cumulative):
        index = np.searchsorted(price_points, price, side="right") - 1
        return cumulative[index] if index >= 0 else 0.0

    cheap_supply = {
        stamp: supply_at(20, prices, supply) - supply_at(0, prices, supply)
        for stamp, (prices, supply, _) in archive_curves().items()
    }
    return pd.concat(unavailable), pd.Series(cheap_supply, name=CHEAP_OFFERS)


class NuclearOfferForecast:
    name = "nuclear_offer_forecast"
    DEFAULTS = {"nuclear_outages": False}

    def fit_predict(self, split, params):
        start_gate = split.test_df["gate_utc"].min()
        settled = split.train_df.loc[split.train_df["end_utc"].le(start_gate)]
        if params["nuclear_outages"]:
            installed_proxy = (settled[CHEAP_OFFERS] + settled[OUTAGE]).median()
            return (installed_proxy - split.test_df[OUTAGE]).clip(lower=0).to_numpy()
        return np.full(len(split.test_df), settled[CHEAP_OFFERS].median())


class HourlyForecast(MarketProblem):
    higher_is_better = False

    def __init__(self, name, target):
        super().__init__(name, 20.0)
        self.target = target
        self.metric_name = "daily_MAE_MW"

    def load_split(self, zone):
        base = super().load_split(zone)
        if self.target == RESIDUAL:
            def add_target(frame):
                return frame.assign(**{RESIDUAL: frame["demand_mw"] - frame["solar_mw"] - frame["wind_mw"]})
            features = base.feature_cols
        else:
            unavailable, cheap_supply = nuclear_offer_inputs()

            def add_target(frame):
                return frame.assign(**{
                    OUTAGE: frame[TIME].map(unavailable),
                    CHEAP_OFFERS: frame[TIME].map(cheap_supply),
                })
            features = [*base.feature_cols, OUTAGE]
        return replace(
            base, target_col=self.target, feature_cols=features,
            train_df=add_target(base.train_df), test_df=add_target(base.test_df),
        )

    def score(self, split, predictions):
        rows = split.test_df
        empty_book = np.zeros((len(rows), 2 * MAX_ORDERS_PER_SIDE, 2))
        panel = super().score(split, empty_book)
        actual = rows[self.target].to_numpy()
        error = predictions - actual
        if not np.isfinite(error).all():
            raise ValueError("The forecast comparison requires complete hourly data")
        hour = rows[TIME].dt.hour
        extras = {"hourly_bias_MW": float(error.mean())}
        if self.target == RESIDUAL:
            for window, hours in (("midday", MIDDAY), ("evening", EVENING)):
                active = hour.isin(hours)
                extras[f"{window}_MAE_MW"] = float(np.abs(error[active]).mean())
                for half, dates in (("AprJun", rows[TIME].dt.month.le(6)), ("JulSep", rows[TIME].dt.month.gt(6))):
                    extras[f"{window}_{half}_bias_MW"] = float(error[active & dates].mean())
            bias_by_hour = pd.Series(error).groupby(hour).mean()
            extras.update({f"bias_{h:02d}UTC": float(bias) for h, bias in bias_by_hour.items()})
        else:
            extras["MAE_during_nuclear_outages_MW"] = float(np.abs(error[rows[OUTAGE].gt(0)]).mean())
            extras["mean_offer_block_MW"] = float(predictions.mean())
            extras["hours_residual_load_within_1GW_of_block_pct"] = float(
                100 * (np.abs(raw_residual(rows) - predictions) <= 1000).mean()
            )
            extras["hours_with_nuclear_outage_pct"] = float(100 * rows[OUTAGE].gt(0).mean())
        return replace(
            panel, metric_name=self.metric_name, higher_is_better=False,
            data_fingerprint=compute_data_fingerprint(
                self.name, split.zone, panel.period_ids, None,
                {"market": panel.data_fingerprint, "outcomes": sha256(actual.tobytes()).hexdigest()},
            ),
            period_scores=np.abs(error).reshape(-1, 24).mean(axis=1),
            y_true=actual, y_pred=predictions, timestamps=[str(stamp) for stamp in rows[TIME]],
            extra_metrics=extras,
        )


if __name__ == "__main__":
    fallback = cli.get_problem
    custom = {
        RESIDUAL_PANEL: HourlyForecast(RESIDUAL_PANEL, RESIDUAL),
        NUCLEAR_PANEL: HourlyForecast(NUCLEAR_PANEL, CHEAP_OFFERS),
    }
    problems.MARKET_CAPS.update(dict.fromkeys(custom))
    cli.get_problem = lambda name: custom[name] if name in custom else fallback(name)
    raise SystemExit(cli.main())
