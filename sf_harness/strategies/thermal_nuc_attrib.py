"""Attribution wrapper (flags: thermal = nuclear overlay, extras = feed-based model columns, i.e. SF_V2_EXTRAS): live `bot.strategy.decide` with the nuclear thermal-merit overlay behind one flag.

thermal=True (default) is the live reference (v2rs-kguard-nosolar-thermal-nuc-nonight); thermal=False changes only
`bot.strategy._thermal_active`, so strategy_v2rb never calls thermal_merit. Wind, solar, K, ladder and NIGHT_OFF_UTC
stay as checked in. Own file, no shared code touched.
"""

from __future__ import annotations

from unittest.mock import patch

from bot import strategy, strategy_v2
from sf_harness.strategies.live_bots import BotOrders


class ThermalNucAttrib(BotOrders):
    DEFAULTS = {"thermal": True, "extras": True}

    def __init__(self):
        super().__init__("active")
        self.name = "thermal_nuc_attrib"

    def fit_predict(self, split, params):
        with (patch.object(strategy, "_thermal_active", bool(params["thermal"]) and strategy._thermal_active),
              patch.object(strategy_v2, "USE_EXTRAS", bool(params["extras"]) and strategy_v2.USE_EXTRAS)):
            return super().fit_predict(split, params)


STRATEGY = ThermalNucAttrib()
