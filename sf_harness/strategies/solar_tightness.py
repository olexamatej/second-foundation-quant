"""Let the price of a solar imbalance vary with forecast thermal headroom."""

from functools import lru_cache

import numpy as np
from scipy.special import expit

from bot import _v1_core as v1, _v2_core as v2, solar_geometry as solar, strategy_v2
from sf_harness.strategies.wind_power import SolarV2RS


def tightness(margin):
    # Match the thermal-headroom feature in v1.features.
    return expit((14.0 - margin) / 3.0)


@lru_cache(maxsize=4)
def solar_coefficients(cutoff):
    data = v2.training_arrays()
    settled = data["t"] < cutoff
    margin = data["F"][settled, data["F_names"].index("margin")]
    tight = tightness(margin)
    imbalance = data["E"][settled]
    design = np.column_stack([np.ones(len(tight)), tight, imbalance, imbalance * tight[:, None]])
    coefficients, *_ = np.linalg.lstsq(design, data["s"][settled], rcond=None)
    return coefficients[2 + solar.SOLAR], coefficients[2 + imbalance.shape[1] + solar.SOLAR]


class V2RSSolarTightness(SolarV2RS):
    name = "v2rs_solar_tightness"
    DEFAULTS = SolarV2RS.DEFAULTS | {"solar_tightness": False}

    def adjust_spread(self, split, params, day, spread, cutoff, extras):
        spread = super().adjust_spread(split, params, day, spread, cutoff, extras)
        if not params["solar_tightness"]:
            return spread
        model = v2.fitted(cutoff, extras, strategy_v2.LAM)
        level, interaction = solar_coefficients(cutoff)
        margin = v1.features(day, v1.providers(day.columns))["margin"].to_numpy()
        slope_delta = level + interaction * tightness(margin) - model["c"][solar.SOLAR + 1]
        solar_imbalance = (solar.forecast_mw(day, cutoff, extras) - day["solar_da"].to_numpy()) / 1000
        weights, _, scales = model["final"]
        return spread + slope_delta * solar_imbalance * weights[-1] / scales[-1]
