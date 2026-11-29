"""Replay-only current-selector controls with the recorded live D-hat state."""
from sf_harness.strategies.live_bots import BotOrders
from unittest.mock import patch
from copy import deepcopy
from pathlib import Path
import numpy as np

class Active(BotOrders):
    name = "current_active"
    def __init__(self): super().__init__("active")
    def fit_predict(self, split, params):
        import pandas as pd
        from bot import strategy, strategy_v2rd, _v2rb_core
        from bot.run import clip
        from kit.sf_hackathon_client import Order
        frame = split.test_df
        blocks = list(frame["gate"].iloc[::24])
        slots = 2 * max(g.brief["order_constraints"].get("max_orders_per_side_per_product") or 1 for g in blocks)
        actions = np.zeros((len(frame), slots, 3))
        strategy_v2rd._DHAT.clear(); strategy_v2rd._loaded = False; _v2rb_core._live.clear()
        root = Path("/srv/hackathon/apps/second-foundation-quant/runs/live")
        seed = pd.read_parquet("/srv/hackathon/apps/second-foundation-quant/research/drift_fix/shat_v2r_live.parquet")["s_hat"]
        with patch.object(strategy_v2rd, "dhat_file", return_value=root / "v2rd_dhat.jsonl"), patch.object(strategy_v2rd, "persist", return_value=None), patch.object(_v2rb_core, "_seed", return_value=seed), patch.object(_v2rb_core, "live_file", return_value=root / "v2rb_shat.jsonl", create=True):
            for gate in split.train_df["gate"]:
                strategy.decide(deepcopy(gate.brief), gate.spreads.copy())
            strategy_v2rd._DHAT.clear(); strategy_v2rd._loaded = False
            strategy_v2rd.load(root / "v2rd_dhat.jsonl")
            for day, gate in enumerate(blocks):
                brief = deepcopy(gate.brief); products = {hour: day * 24 + index for index, hour in enumerate(brief["products"])}
                orders = clip(strategy.decide(brief, gate.spreads.copy()), brief["order_constraints"], set(products))
                used = {}
                for order in orders:
                    row = products[order.delivery_utc]; slot = used.get(row, 0)
                    actions[row, slot] = (1 if order.side == "buy" else -1, order.price_eur_mwh, order.volume_mw)
                    used[row] = slot + 1
        return actions

class V2rb(BotOrders):
    name = "current_v2rb"
    def __init__(self): super().__init__("v2rb")

class V2rs(BotOrders):
    name = "current_v2rs"
    def __init__(self): super().__init__("v2rs")

class NoWind(BotOrders):
    name = "current_no_wind"
    def __init__(self): super().__init__("v2rs_no_wind")

class SolarOn(BotOrders):
    name = "current_solar_on"
    def __init__(self): super().__init__("v2rs_solar_on")

class Fill20(BotOrders):
    name = "current_fill20"
    def __init__(self): super().__init__("v2rb_fill20")
