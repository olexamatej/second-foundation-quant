"""Adapt the checked-in bot order policies to the live market harness."""

from __future__ import annotations

from copy import deepcopy
from importlib import import_module
from pathlib import Path
import re
from unittest.mock import patch

import numpy as np
import pandas as pd

from sf_harness.problems.live_market import PRICE, SETTLEMENT

BOT_DIR = Path(__file__).resolve().parents[2] / "bot"
BOT_POLICY_MODULES = {"active": "bot.strategy"}
BOT_POLICY_MODULES.update(
    (file.stem.removeprefix("strategy_"), f"bot.{file.stem}")
    for file in sorted(BOT_DIR.glob("strategy_v*.py"))
    if re.fullmatch(r"strategy_v[0-9]+[a-z]*(?:_[a-z0-9]+)*", file.stem)
)
BOT_VERSIONS = tuple(BOT_POLICY_MODULES)
# Test-only candidate strategies are labeled T3, T4, ... in UI / replay outputs.
BOT_DISPLAY_NAMES = {
    "v3": "T3",
    "v4": "T4",
}


def bot_label(version: str) -> str:
    return BOT_DISPLAY_NAMES.get(version, version)


class BotOrders:
    DEFAULTS = {}

    def __init__(self, version):
        self.version = version
        self.name = f"bot_{version}"

    def fit_predict(self, split, params):
        from bot import _v2rb_core, strategy_v2rd
        from bot.run import clip

        decide = import_module(BOT_POLICY_MODULES[self.version]).decide
        frame = split.test_df
        blocks = list(frame["gate"].iloc[::24])
        slots = 2 * max(g.brief["order_constraints"].get("max_orders_per_side_per_product") or 1 for g in blocks)
        actions = np.zeros((len(frame), slots, 3))
        strategy_v2rd._DHAT.clear()
        strategy_v2rd._loaded = False
        _v2rb_core._live.clear()
        empty_seed = pd.Series(dtype=float, index=pd.DatetimeIndex([], tz="UTC"))
        with (
            patch.object(strategy_v2rd, "dhat_file", return_value=None),
            patch.object(_v2rb_core, "_seed", return_value=empty_seed),
            patch.object(_v2rb_core, "live_file", return_value=None, create=True),
        ):
            for gate in split.train_df["gate"]:
                decide(deepcopy(gate.brief), gate.spreads.copy())
            for day, gate in enumerate(blocks):
                brief = deepcopy(gate.brief)
                products = {hour: day * 24 + index for index, hour in enumerate(brief["products"])}
                orders = clip(decide(brief, gate.spreads.copy()), brief["order_constraints"], set(products))
                used = {}
                for order in orders:
                    row = products[order.delivery_utc]
                    slot = used.get(row, 0)
                    actions[row, slot] = (1 if order.side == "buy" else -1, order.price_eur_mwh, order.volume_mw)
                    used[row] = slot + 1
        return actions


class PerfectPrices:
    name = "live_oracle"
    DEFAULTS = {}
    ORACLE = True

    def fit_predict(self, split, params):
        frame = split.test_df
        side = np.sign(frame[SETTLEMENT] - frame[PRICE])
        buys = side > 0
        limit = np.where(buys, frame["price_cap"], frame["price_floor"])
        volume = np.where(buys, frame["buy_cap"], frame["sell_cap"])
        return np.column_stack((side, limit, volume))[:, None, :]


STRATEGIES = {version: BotOrders(version) for version in BOT_VERSIONS}
STRATEGIES["oracle"] = PerfectPrices()

# sf-harness eval accepts module:object specs.
globals().update(STRATEGIES)
