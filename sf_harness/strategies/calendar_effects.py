"""Calendar overlays for the solar-enabled v2rs one-order replay."""

from functools import lru_cache

import holidays
import numpy as np
import pandas as pd

from bot import _v1_core as v1, _v2_core as v2, strategy_v2
from sf_harness.problems.market import TIME
from sf_harness.strategies.wind_power import SolarV2RS


@lru_cache(maxsize=4)
def public_calendars(first_year, last_year):
    """Country/territory public calendars, including observed dates."""
    dates = pd.date_range(f"{first_year}-01-01", f"{last_year}-12-31", tz="UTC")
    # Adjacent years cover observed dates that cross a year boundary.
    years = range(first_year - 1, last_year + 2)
    countries = {}
    for code in sorted(holidays.list_supported_countries()):
        calendar = holidays.country_holidays(code, observed=True, categories=holidays.PUBLIC)
        if code == calendar.country:
            countries[code] = holidays.country_holidays(
                code, years=years, observed=True, categories=holidays.PUBLIC,
            )
    return pd.DataFrame(
        {code: np.isin(dates.date, list(calendar)) for code, calendar in countries.items()},
        index=dates,
    )


def calendar_features(times, seven_days, world_holidays):
    t = pd.DatetimeIndex(pd.to_datetime(times, utc=True))
    day = t.day_of_week.to_numpy()
    block = np.eye(4)[t.hour.to_numpy() // 6]
    columns = []
    if seven_days:
        # Center within Mon–Fri and Sat–Sun so this is incremental to the weekend flag.
        weekend = day >= 5
        contrasts = np.eye(7)[day] - np.where(
            weekend[:, None], [0, 0, 0, 0, 0, 0.5, 0.5], [0.2] * 5 + [0, 0],
        )
        columns.append((contrasts[:, :, None] * block[:, None, :]).reshape(len(t), 28))
    if world_holidays:
        days = t.normalize()
        calendars = public_calendars(int(days.year.min()), int(days.year.max()))
        prevalence = calendars.mean(axis=1).loc[days].to_numpy()
        columns.append(prevalence[:, None] * block)
    return np.column_stack(columns)


@lru_cache(maxsize=3)
def training_calendar(seven_days, world_holidays):
    return calendar_features(v2.training_arrays()["t"], seven_days, world_holidays)


def structural_spread(model, imbalance):
    return model["c"][0] + sum(
        model["c"][k + 1] * v1.ridge_predict(component, imbalance)
        for k, component in enumerate(model["imb"])
    )


@lru_cache(maxsize=8)
def fit_calendar(cutoff, extras, seven_days, world_holidays):
    model = v2.fitted(cutoff, extras, strategy_v2.LAM)
    archive = v2.training_arrays()
    before_gate = archive["t"] < cutoff
    indices = [archive["I_names"].index(name) for name in model["I_names"]]
    structural = structural_spread(model, archive["I"][before_gate][:, indices])
    base = np.column_stack((archive["F"][before_gate], structural))
    calendar = training_calendar(seven_days, world_holidays)[before_gate]
    return v1.ridge_fit(np.column_stack((base, calendar)), archive["s"][before_gate], strategy_v2.LAM)


class CalendarV2RS(SolarV2RS):
    name = "v2rs_calendar"
    DEFAULTS = SolarV2RS.DEFAULTS | {"seven_days": False, "world_holidays": False}

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        spread = super().adjust_spread(split, params, day, spread, cutoff, extras)
        seven_days, world_holidays = params["seven_days"], params["world_holidays"]
        if not (seven_days or world_holidays):
            return spread
        model = v2.fitted(cutoff, extras, strategy_v2.LAM)
        columns = [name for name in v2.EXTRA_COLS if name in model["I_names"]]
        imbalance = v2.imbalance_features(v2.with_da_view(day), columns)[model["I_names"]].to_numpy()
        features = v1.features(day, v1.providers(day.columns))[model["F_names"]].to_numpy()
        base = np.column_stack((features, structural_spread(model, imbalance)))
        calendar = calendar_features(day[TIME], seven_days, world_holidays)
        updated = v1.ridge_predict(
            fit_calendar(cutoff, extras, seven_days, world_holidays),
            np.column_stack((base, calendar)),
        )
        return spread + (updated - v1.ridge_predict(model["final"], base))
