"""Replay a day-ahead merit-order feature based on gate-known nuclear supply."""

from dataclasses import replace

import numpy as np
import pandas as pd

from bot.nuclear_day_ahead import (
    CHEAP_OFFERS, HOUR, OUTAGE, added_fossil_demand, nuclear_offer_inputs,
    predict_from_day, raw_residual, refit_day_ahead,
)
from sf_harness import cli, problems
from sf_harness.problems.market import DA, MAX_ORDERS_PER_SIDE, TIME, MarketProblem
from sf_harness.strategies.v2rb_replay import V2RBReplay

MARKET = "market_archive_nuclear_merit"
FORECAST = "da_archive_nuclear_merit"


class NuclearMeritReplay(V2RBReplay):
    name = "nuclear_merit_replay"
    DEFAULTS = V2RBReplay.DEFAULTS | {"nuclear_merit_order": False}

    def fit_predict(self, split, params):
        first_gate = split.test_df["gate_utc"].min()
        self.freeze_before = (first_gate - HOUR).value + 1
        return super().fit_predict(split, params)

    def available_mw(self, day, block_size):
        return (block_size - day[OUTAGE]).clip(lower=0).to_numpy()

    def adjust_day_ahead(self, split, params, day, da, cutoff):
        if not params["nuclear_merit_order"]:
            return da
        gate_end = (day["gate_utc"].iloc[0] - HOUR).value + 1
        block, model = refit_day_ahead(cutoff, min(gate_end, self.freeze_before))
        return predict_from_day(day, model, block, self.available_mw(day, block))


class PerfectNuclearMerit(NuclearMeritReplay):
    name = "perfect_nuclear_merit"
    ORACLE = True

    def fit_predict(self, split, params):
        self.observed_offers = split.test_df.set_index(TIME)[CHEAP_OFFERS]
        return super().fit_predict(split, params | {"nuclear_merit_order": True})

    def available_mw(self, day, block_size):
        actual = day[TIME].map(self.observed_offers)
        return actual.fillna(pd.Series(super().available_mw(day, block_size), index=day.index)).to_numpy()


def exposed_hours(split):
    rows = split.test_df
    gate = rows["gate_utc"].min()
    settled = split.train_df.loc[split.train_df["end_utc"].le(gate)]
    installed = (settled[OUTAGE] + settled[CHEAP_OFFERS]).median()
    available = np.maximum(0, installed - rows[OUTAGE].to_numpy())
    return added_fossil_demand(raw_residual(rows).to_numpy(), installed, available) > 0


class LocalNuclearMerit:
    name = "local_nuclear_merit"
    DEFAULTS = NuclearMeritReplay.DEFAULTS
    nuclear_model = NuclearMeritReplay

    def fit_predict(self, split, params):
        control = V2RBReplay().fit_predict(split, params)
        if not params["nuclear_merit_order"]:
            return control
        candidate = self.nuclear_model().fit_predict(split, params)
        return np.where(exposed_hours(split)[:, None, None], candidate, control)


class PerfectLocalNuclearMerit(LocalNuclearMerit):
    name = "perfect_local_nuclear_merit"
    ORACLE = True
    nuclear_model = PerfectNuclearMerit

    def fit_predict(self, split, params):
        return super().fit_predict(split, params | {"nuclear_merit_order": True})


class NuclearMeritForecast(NuclearMeritReplay):
    name = "nuclear_merit_forecast"

    def fit_predict(self, split, params):
        self.by_hour = {}
        super().fit_predict(split, params)
        return split.test_df[TIME].map(self.by_hour).to_numpy()

    def adjust_day_ahead(self, split, params, day, da, cutoff):
        forecast = super().adjust_day_ahead(split, params, day, da, cutoff)
        self.by_hour.update(zip(day[TIME], forecast))
        return forecast


class NuclearMeritMarket(MarketProblem):
    def load_split(self, zone):
        split = super().load_split(zone)
        outage, offers = nuclear_offer_inputs()

        def add_nuclear(frame):
            return frame.assign(**{OUTAGE: frame[TIME].map(outage), CHEAP_OFFERS: frame[TIME].map(offers)})

        return replace(
            split, train_df=add_nuclear(split.train_df), test_df=add_nuclear(split.test_df),
            feature_cols=[*split.feature_cols, OUTAGE],
        )

    def score(self, split, predictions):
        output = super().score(split, predictions)
        exposed_days = exposed_hours(split).reshape(-1, 24).any(axis=1)
        return replace(output, regimes=["Nuclear exposure" if active else "Other" for active in exposed_days])


class NuclearMeritDayAhead(NuclearMeritMarket):
    metric_name = "daily_DA_MAE_EUR_MWh"
    higher_is_better = False

    def score(self, split, predictions):
        rows = split.test_df
        output = super().score(split, np.zeros((len(rows), 2 * MAX_ORDERS_PER_SIDE, 2)))
        actual = rows[DA].to_numpy()
        error = predictions - actual
        if not np.isfinite(error).all():
            raise ValueError("Missing a day-ahead forecast in the comparison")
        exposed = exposed_hours(split)
        return replace(
            output, higher_is_better=False, period_scores=np.abs(error).reshape(-1, 24).mean(axis=1),
            y_true=actual, y_pred=predictions, timestamps=[str(stamp) for stamp in rows[TIME]],
            extra_metrics={
                "exposed_hours": float(exposed.sum()),
                "exposed_MAE_EUR_MWh": float(np.abs(error[exposed]).mean()),
                "other_MAE_EUR_MWh": float(np.abs(error[~exposed]).mean()),
            },
        )


if __name__ == "__main__":
    fallback = cli.get_problem
    custom = {MARKET: NuclearMeritMarket(MARKET, 20.0), FORECAST: NuclearMeritDayAhead(FORECAST, 20.0)}
    problems.MARKET_CAPS.update(dict.fromkeys(custom))
    cli.get_problem = lambda name: custom[name] if name in custom else fallback(name)
    raise SystemExit(cli.main())
