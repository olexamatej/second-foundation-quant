"""Attribute the change in a shadow replay with fixed order sides and sizes."""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from bot.backtest import settle
from sf_harness.problems.da_price import FuelMarketProblem
from sf_harness.problems.market import DA, TARGET


def filled_volume(book, prices, realised):
    filled = np.zeros(book.shape[:2])
    rows, slots = np.nonzero(book[..., 1])
    for row, slot in zip(rows, slots):
        limit, quantity = book[row, slot]
        side = "buy" if quantity > 0 else "sell"
        filled[row, slot], _ = settle(side, limit, abs(quantity), prices[row], realised[row])
    return filled


class FuelAttributionProblem(FuelMarketProblem):
    metric_name = "daily_PnL_delta"

    def load_split(self, zone):
        market = self.name.replace("fuel_attribution", "fuel_market", 1)
        return FuelMarketProblem(market).load_split(zone)

    def score(self, split, y_pred):
        baseline, fuel = y_pred[:, 0], y_pred[:, 1]
        if not np.array_equal(baseline[..., 1], fuel[..., 1]):
            raise ValueError("Fill attribution requires identical order sides and volumes")
        base_score = super().score(split, baseline)
        fuel_score = super().score(split, fuel)
        delta = fuel_score.period_scores - base_score.period_scores

        rows = split.test_df
        da = rows[DA].to_numpy()
        realised = rows[TARGET].to_numpy()
        before = filled_volume(baseline, da, realised)
        after = filled_volume(fuel, da, realised)
        changed = after - before
        pnl = changed * (realised - da)[:, None]
        attributed = pnl.sum(axis=1).reshape(-1, 24).sum(axis=1)
        np.testing.assert_allclose(attributed, delta, atol=1e-8, rtol=0)

        extras = {}
        days = len(delta)
        added_sells = (after < 0) & (before == 0)
        intended_sells = np.maximum(-fuel[..., 1], 0)
        sell_edge = (da - realised)[:, None]
        if intended_sells.any():
            extras["all_sell_edge_EUR_MWh"] = float((intended_sells * sell_edge).sum() / intended_sells.sum())
        if added_sells.any():
            extras["added_sell_edge_EUR_MWh"] = float(pnl[added_sells].sum() / -after[added_sells].sum())
        for side, side_mask in (("buy", fuel[..., 1] > 0), ("sell", fuel[..., 1] < 0)):
            for action, fill_mask in (("added", before == 0), ("removed", after == 0)):
                mask = side_mask & fill_mask & (changed != 0)
                values = pnl[mask]
                key = f"{action}_{side}"
                extras[f"{key}_EUR_day"] = float(values.sum() / days)
                extras[f"{key}_MWh_day"] = float(np.abs(changed[mask]).sum() / days)
                extras[f"{key}_gains_EUR_day"] = float(values[values > 0].sum() / days)
                extras[f"{key}_losses_EUR_day"] = float(values[values < 0].sum() / days)

        solar = rows["solar_da"].to_numpy()
        high_solar = solar >= 0.35 * rows["solar_installed_mw"].to_numpy()
        extras["high_solar_EUR_day"] = float(pnl[high_solar].sum() / days)
        extras["other_hours_EUR_day"] = float(pnl[~high_solar].sum() / days)
        extras["no_solar_EUR_day"] = float(pnl[solar <= 1.0].sum() / days)
        extras["added_sells_no_solar_EUR_day"] = float(np.where(added_sells, pnl, 0)[solar <= 1.0].sum() / days)
        return replace(fuel_score, period_scores=delta, extra_metrics=extras)
