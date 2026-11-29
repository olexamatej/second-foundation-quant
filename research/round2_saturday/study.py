"""Round 2 replay for the Saturday weak buy v2rs experiment."""

from __future__ import annotations

import os
from unittest.mock import patch

import numpy as np

from sf_harness.problems.live_market import PRICE, SETTLEMENT, orders_at_market
from research.round2_saturday.replay import Round2, incumbent_orders


class SaturdayReplay(Round2):
    name = "round2_saturday_weak_buy"

    def score(self, split, y_pred):
        output = super().score(split, y_pred)
        frame = split.test_df
        days = frame["delivery_utc"].iloc[::24].dt.day_of_week
        output.regimes = np.where(days == 5, "Saturday", np.where(days == 6, "Sunday", "weekday")).tolist()
        output.extra_metrics["saturdays"] = int((days == 5).sum())
        output.extra_metrics["sundays"] = int((days == 6).sum())
        if os.environ.get("SF_ROUND2_ATTRIBUTION") == "1":
            add_weekend_attribution(output.extra_metrics, frame, y_pred)
        return output


def add_weekend_attribution(metrics, frame, orders):
    """Attribute offered and filled volume, missed fills, and PnL by hour and side."""
    side, limit, volume = orders.transpose(2, 0, 1)
    da = frame[PRICE].to_numpy()[:, None]
    spread = (frame[SETTLEMENT].to_numpy() - da[:, 0])
    qualifies = ((side == 1) & (limit >= da)) | ((side == -1) & (limit <= da))
    dow = frame["delivery_utc"].dt.day_of_week.to_numpy()
    hour = frame["delivery_utc"].dt.hour.to_numpy()
    sell_cap = frame["sell_cap"].to_numpy()
    for sign, name in ((1, "buy"), (-1, "sell")):
        offered = np.where(side == sign, volume, 0.0).sum(axis=1)
        filled = np.where((side == sign) & qualifies, volume, 0.0).sum(axis=1)
        good = sign * spread > 0
        wrong = sign * spread < 0
        fields = {
            "offered_mwh": offered,
            "filled_mwh": filled,
            "pnl_eur": filled * sign * spread,
            "wrong_side_mwh": filled * wrong,
            "wrong_side_pnl_eur": filled * sign * spread * wrong,
            "profitable_unfilled_mwh": (offered - filled) * good,
            "profitable_unfilled_eur": (offered - filled) * sign * spread * good,
        }
        if sign == -1:
            unoffered = (sell_cap - offered).clip(min=0) * good
            fields["profitable_unoffered_mwh"] = unoffered
            fields["profitable_unoffered_eur"] = -unoffered * spread
            fields["profitable_no_sell_hours"] = (offered == 0) & good
        for weekday, day in ((5, "sat"), (6, "sun")):
            mask = dow == weekday
            for label, values in fields.items():
                by_hour = np.bincount(hour[mask], weights=values[mask], minlength=24)
                metrics.update({f"{day}_{h:02d}_{name}_{label}": float(v) for h, v in enumerate(by_hour)})


class FrozenIncumbent:
    name = "round2_transfer_incumbent"
    DEFAULTS = {}

    def fit_predict(self, split, params):
        return incumbent_orders(split)


class SaturdayWeakBuy:
    name = "round2_saturday_weak_buy"
    DEFAULTS = {"saturday_weak_buy_no_extra": False}

    def fit_predict(self, split, params):
        from bot import strategy_v2rs

        with patch.object(strategy_v2rs, "SATURDAY_WEAK_BUY_NO_EXTRA", params["saturday_weak_buy_no_extra"]):
            return incumbent_orders(split)


class PerfectLimitTiming(FrozenIncumbent):
    name = "round2_saturday_weak_buy_ceiling"
    ORACLE = True

    def fit_predict(self, split, params):
        base = super().fit_predict(split, params)
        trial = SaturdayWeakBuy().fit_predict(split, {"saturday_weak_buy_no_extra": True})
        frame = split.test_df
        prices = frame[PRICE].to_numpy(), frame[SETTLEMENT].to_numpy()
        _, base_pnl = orders_at_market(base, *prices)
        _, trial_pnl = orders_at_market(trial, *prices)
        return np.where((trial_pnl > base_pnl)[:, None, None], trial, base)


def main():
    import sf_harness.cli as cli
    from sf_harness import problems

    registry = problems._build_registry
    with patch.object(problems, "_build_registry", side_effect=lambda: {**registry(), SaturdayReplay.name: SaturdayReplay()}):
        return cli.main()


if __name__ == "__main__":
    raise SystemExit(main())
