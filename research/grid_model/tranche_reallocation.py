"""Learn when to move a native tranche to more or less aggressive limit prices."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from research.grid_model.execution import _PRICE_TICKS, _VOLUME_TICKS
from research.grid_model.marginal_execution import MarginalExperiment, _CHANGES, evaluate


def _allocate_ticks(ticks: int, weights: np.ndarray) -> np.ndarray:
    """Allocate integer lots proportionally, resolving equal remainders by native order."""
    numerator = ticks * weights
    assigned, remainder = np.divmod(numerator, weights.sum())
    left = ticks - int(assigned.sum())
    assigned[np.argsort(-remainder, kind="stable")[:left]] += 1
    return assigned


def reallocation_books(orders: np.ndarray, *, buy_cap: float, sell_cap: float, minimum_mw: float = 0.001) -> np.ndarray:
    """Return hold and four same-capacity actions from [side ±1, limit, MW] rows."""
    native = np.asarray(orders, dtype=float)
    if native.ndim != 2 or native.shape[1] != 3:
        raise ValueError("Expected order rows with side, price and MW.")
    books = np.repeat(native[None, :, :], len(_CHANGES) + 1, axis=0)
    minimum = max(1, int(np.ceil(minimum_mw * _VOLUME_TICKS - 1e-9)))

    for side, cap, first_action in ((1, buy_cap, 1), (-1, sell_cap, 3)):
        positions = np.flatnonzero((native[:, 0] == side) & (native[:, 2] > 0))
        if not len(positions):
            continue
        orders_side = native[positions]
        lots = np.rint(orders_side[:, 2] * _VOLUME_TICKS).astype(np.int64)
        if (lots < minimum).any() or lots.sum() > np.floor(cap * _VOLUME_TICKS + 1e-9):
            continue
        if not np.allclose(lots / _VOLUME_TICKS, orders_side[:, 2], rtol=0.0, atol=1e-9):
            continue
        levels = side * np.rint(orders_side[:, 1] * _PRICE_TICKS).astype(np.int64)
        ordered = np.unique(levels)
        half = len(ordered) // 2
        if not half:
            continue

        passive = np.flatnonzero(np.isin(levels, ordered[:half]))
        aggressive = np.flatnonzero(np.isin(levels, ordered[-half:]))
        tranche = int(lots.sum()) // len(positions)
        for action, donor, receiver in ((first_action, passive, aggressive), (first_action + 1, aggressive, passive)):
            removable = lots[donor] - minimum
            transfer = min(tranche, int(removable.sum()))
            if transfer == 0:
                continue
            changed = lots.copy()
            changed[donor] -= _allocate_ticks(transfer, removable)
            changed[receiver] += _allocate_ticks(transfer, lots[receiver])
            if changed.sum() != lots.sum() or (changed < minimum).any():
                raise ValueError("The reallocation failed exact side-volume or minimum-lot parity.")
            books[action, positions, 2] = changed / _VOLUME_TICKS
    return books


_EXPERIMENT = MarginalExperiment(
    "tranche_reallocation", reallocation_books,
    "Move up to one native average tranche between the passive and aggressive halves of one side's existing limits. "
    "Allocate integer 0.001 MW lots proportionally, preserve every active limit and the minimum order size, and "
    "leave the middle level alone when the side has an odd number of levels. Total native MW is unchanged on each side. "
    "Moved MW counts the transfer once.",
    action_descriptions={
        "increase_buy": "Move buy volume to more aggressive limits.",
        "decrease_buy": "Move buy volume to more passive limits.",
        "increase_sell": "Move sell volume to more aggressive limits.",
        "decrease_sell": "Move sell volume to more passive limits.",
    },
    volume_divisor=2.0,
    hindsight_ceiling=True,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("panel", "official", "feeds", "runs", "out"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    parser.add_argument("--start", required=True)
    parser.add_argument("--stop", required=True, help="Exclusive UTC delivery date.")
    parser.add_argument("--break-at", help="First UTC date in the second diagnostic window.")
    parser.add_argument("--label-cache", type=Path, help="Shared verified cache for the reallocation actions.")
    args = parser.parse_args()
    evaluate(args.panel, args.official, args.feeds, args.runs, args.out, start=args.start, stop=args.stop,
             break_at=args.break_at, label_cache=args.label_cache, experiment=_EXPERIMENT)


if __name__ == "__main__":
    main()
