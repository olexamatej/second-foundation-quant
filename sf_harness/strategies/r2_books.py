"""Clean-room strategy entry points and offline controls for the Round 2 panel."""

from importlib import import_module
from pathlib import Path
import sys

import numpy as np

from sf_harness.problems.live_market import PRICE, SETTLEMENT


class Empty:
    name = "r2_empty"
    DEFAULTS = {}

    def fit_predict(self, split, params):
        return np.zeros((len(split.test_df), 2, 3))


def _marketable(frame, energy):
    actions = np.zeros((len(frame), 2, 3))
    actions[:, 0, 0] = np.sign(energy)
    actions[:, 0, 1] = np.where(energy > 0, frame.price_cap, frame.price_floor)
    actions[:, 0, 2] = np.abs(energy)
    return actions


class TeamReceipts:
    """Hindsight benchmark reconstructing published PnL from actual net positions."""
    name = "r2_team_receipts"
    DEFAULTS = {}
    ORACLE = True

    def fit_predict(self, split, params):
        return _marketable(split.test_df, split.test_df.team_mwh)


class Perfect:
    name = "r2_perfect"
    DEFAULTS = {}
    ORACLE = True

    def fit_predict(self, split, params):
        frame = split.test_df
        energy = np.where(frame[SETTLEMENT] > frame[PRICE], frame.buy_cap, -frame.sell_cap)
        return _marketable(frame, energy)


class _Candidate(Empty):
    DEFAULTS = {"enabled": False}

    def fit_predict(self, split, params):
        actions = super().fit_predict(split, params)
        if not params["enabled"]:
            return actions
        kit = str(Path(__file__).resolve().parents[2] / "kit")
        if kit not in sys.path:
            sys.path.insert(0, kit)
        policy = import_module(f"sf_harness.strategies.{self.name}").Policy()
        for gate in split.train_df.gate:
            policy.decide(gate.brief, gate.spreads)
        for day, row in enumerate(split.test_df.iloc[::24].itertuples()):
            for gate in row.earlier_openings:
                policy.decide(gate.brief, gate.spreads)
            gate = row.gate
            book = policy.decide(gate.brief, gate.spreads)
            index = {t: day * 24 + h for h, t in enumerate(gate.brief["products"])}
            limits = gate.brief["order_constraints"]
            for order in book:
                hour = index[order.delivery_utc]
                slot = 0 if order.side == "buy" else 1
                if actions[hour, slot, 2] or not 0 < order.volume_mw <= limits[f"max_{order.side}_mw_per_product"]:
                    raise ValueError(f"Invalid {order.side} volume or duplicate order at {order.delivery_utc}")
                if not limits["price_floor_eur_mwh"] <= order.price_eur_mwh <= limits["price_cap_eur_mwh"]:
                    raise ValueError(f"Price outside auction bounds at {order.delivery_utc}")
                actions[hour, slot] = (1 if slot == 0 else -1, order.price_eur_mwh, order.volume_mw)
        return actions


class Distribution(_Candidate):
    name = "r2_new_distribution"


class Fundamentals(_Candidate):
    name = "r2_new_fundamentals"


class Online(_Candidate):
    name = "r2_new_online"
