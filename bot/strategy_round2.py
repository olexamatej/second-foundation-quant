"""Round 2 fundamental policy, callable by bot.run's order builder."""

from sf_harness.strategies.r2_new_fundamentals import Policy


NAME = "round2-fundamentals"
_policy = Policy()


def decide(brief, spreads):
    limits = brief["order_constraints"]
    if (limits["max_buy_mw_per_product"], limits["max_sell_mw_per_product"]) != (60, 60):
        return []
    return [
        {
            "delivery_utc": order.delivery_utc,
            "side": order.side,
            "volume_mw": order.volume_mw,
            "price_eur_mwh": order.price_eur_mwh,
        }
        for order in _policy.decide(brief, spreads)
    ]
