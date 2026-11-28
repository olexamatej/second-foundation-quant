"""Problem registry: maps CLI problem names to Problem adapters."""

from __future__ import annotations

from sf_harness.core import Problem
from sf_harness.problems.auction_sim import AuctionSimProblem


MARKET_CAPS = {"market_archive": 180.0, "market_archive_20": 20.0, "market_live": None}


def list_problems() -> list[str]:
    return sorted(("auction_sim", *MARKET_CAPS))


def get_problem(name: str) -> Problem:
    if name == "auction_sim":
        return AuctionSimProblem()
    if name in MARKET_CAPS:
        from sf_harness.problems.market import MarketProblem

        return MarketProblem(name, MARKET_CAPS[name])
    raise KeyError(f"Unknown problem '{name}'. Available: {', '.join(list_problems())}")
