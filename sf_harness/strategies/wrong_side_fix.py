"""Harness strategy for Round 2 wrong-side fix with one ablative boolean flag per mechanic.

All flags off (DEFAULTS) reproduces bot.strategy.decide identically ([IDENTICAL]).
"""

from __future__ import annotations

from copy import deepcopy
from unittest.mock import patch

import numpy as np
import pandas as pd


class WrongSideFix:
    name = "wrong_side_fix"
    DEFAULTS = {
        "drop_wind_level": False,
        "online_spread": False,
        "online_no_lags": False,
        "online_pure_outlook": False,
        "online_fast_hl": False,
        "online_residual": False,
        "online_dhat": False,
        "no_drift_shift": False,
        "soft_sizing": False,
        "no_agg_shift": False,
    }

    def fit_predict(self, split, params):
        from bot import _v2rb_core, strategy_v2_adaptive, strategy_v2rd
        from bot.run import clip

        cfg = {**self.DEFAULTS, **(params or {})}
        frame = split.test_df
        blocks = list(frame["gate"].iloc[::24])
        slots = 2 * max(g.brief["order_constraints"].get("max_orders_per_side_per_product") or 1 for g in blocks)
        actions = np.zeros((len(frame), slots, 3))

        strategy_v2rd._DHAT.clear()
        strategy_v2rd._loaded = False
        _v2rb_core._live.clear()
        strategy_v2_adaptive.reset_state()
        empty_seed = pd.Series(dtype=float, index=pd.DatetimeIndex([], tz="UTC"))

        with (
            patch.object(strategy_v2rd, "dhat_file", return_value=None),
            patch.object(_v2rb_core, "_seed", return_value=empty_seed),
            patch.object(_v2rb_core, "live_file", return_value=None, create=True),
        ):
            for gate in split.train_df["gate"]:
                strategy_v2_adaptive.decide_adaptive(deepcopy(gate.brief), gate.spreads.copy(), **cfg)
            for day, gate in enumerate(blocks):
                brief = deepcopy(gate.brief)
                products = {hour: day * 24 + index for index, hour in enumerate(brief["products"])}
                orders = clip(
                    strategy_v2_adaptive.decide_adaptive(brief, gate.spreads.copy(), **cfg),
                    brief["order_constraints"],
                    set(products),
                )
                used: dict[int, int] = {}
                for order in orders:
                    row = products[order.delivery_utc]
                    slot = used.get(row, 0)
                    actions[row, slot] = (1 if order.side == "buy" else -1, order.price_eur_mwh, order.volume_mw)
                    used[row] = slot + 1
        return actions


strategy = WrongSideFix()
