"""Problem registry: maps CLI problem names to Problem adapters."""

from __future__ import annotations

from sf_harness.core import Problem
from sf_harness.problems.auction_sim import AuctionSimProblem
from sf_harness.problems.live_market import LiveMarketProblem


def _build_registry() -> dict[str, Problem]:
    return {
        "auction_sim": AuctionSimProblem(),
        "live_market": LiveMarketProblem(),
    }


def list_problems() -> list[str]:
    return sorted(_build_registry().keys())


def get_problem(name: str) -> Problem:
    reg = _build_registry()
    if name not in reg:
        raise KeyError(f"Unknown problem '{name}'. Available: {', '.join(sorted(reg))}")
    return reg[name]
