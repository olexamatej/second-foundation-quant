"""Research-only Sunday weak-buy change through the frozen live selector."""

from __future__ import annotations

from unittest.mock import patch

import pandas as pd

from research.round2_saturday.replay import incumbent_orders
from research.round2_saturday.official import OfficialSaturdayReplay
from research.round2_saturday.reclear import CurveSaturdayReplay
from research.round2_saturday.study import SaturdayReplay


class CapturedSundayReplay(SaturdayReplay):
    name = "round2_sunday_captured"


class OfficialSundayReplay(OfficialSaturdayReplay):
    name = "round2_sunday_official"


class CurveSundayReplay(CurveSaturdayReplay):
    name = "round2_sunday_curves"
    weekday = 6
    weekday_label = "Sunday"


def eligible_weak_buy(s_hat, product, weekday):
    if product is None:
        return False
    from bot import strategy_v2rs as rs

    delivery = pd.Timestamp(product)
    return (0 < s_hat < rs.WEAK_S and delivery.tzinfo is not None
            and delivery.tz_convert("UTC").day_of_week == weekday)


class FrozenIncumbent:
    name = "round2_sunday_incumbent"
    DEFAULTS = {}

    def fit_predict(self, split, params):
        return incumbent_orders(split)


class SundayWeakBuy(FrozenIncumbent):
    name = "round2_sunday_weak_buy"
    DEFAULTS = {"sunday_weak_buy_no_extra": False}

    def fit_predict(self, split, params):
        if not params["sunday_weak_buy_no_extra"]:
            return super().fit_predict(split, params)
        from bot import strategy_v2rs as rs

        baseline_offset = rs.aggressive_offset

        def sunday_offset(s_hat):
            product = rs.v2.ladder_delivery.get()
            return 0.0 if eligible_weak_buy(s_hat, product, 6) else baseline_offset(s_hat)

        with patch.object(rs, "aggressive_offset", sunday_offset):
            return super().fit_predict(split, params)


def main():
    import sf_harness.cli as cli
    from sf_harness import problems

    registry = problems._build_registry
    studies = (CapturedSundayReplay, OfficialSundayReplay, CurveSundayReplay)
    with patch.object(problems, "_build_registry",
                      side_effect=lambda: {**registry(), **{study.name: study() for study in studies}}):
        return cli.main()


if __name__ == "__main__":
    raise SystemExit(main())
