"""Replay-only wrapper for the deployed bot.strategy; no production mutation."""
from sf_harness.strategies import live_bots
from sf_harness.strategies.live_bots import BotOrders

live_bots.BOT_POLICY_MODULES["current_strategy"] = "bot.strategy"


class CurrentStrategy(BotOrders):
    name = "current_strategy"
    def __init__(self):
        super().__init__("current_strategy")
