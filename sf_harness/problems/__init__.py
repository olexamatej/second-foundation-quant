"""Problem registry: maps CLI problem names to Problem adapters."""

from __future__ import annotations

from sf_harness.core import Problem
from sf_harness.problems.auction_sim import AuctionSimProblem
from sf_harness.problems.live_market import LiveMarketProblem
from sf_harness.problems.market_eval import MarketEvalProblem
from sf_harness.problems.round2_books import Round2Books
from sf_harness.problems.round2_official import Round2Official
from sf_harness.problems.wind_tail_replay import WindTailReplay


def _build_registry() -> dict[str, Problem]:
    return {
        "auction_sim": AuctionSimProblem(),
        "live_market": LiveMarketProblem(),
        "round2_books": Round2Books(),
        "round2_official": Round2Official(),
        "market_historical": MarketEvalProblem(include_live=False),
        "market_full": MarketEvalProblem(include_live=True),
        "wind_tail_archive": WindTailReplay("archive"),
        "wind_tail_live": WindTailReplay("live"),
    }


def list_problems() -> list[str]:
    return sorted(_build_registry().keys())


def get_problem(name: str) -> Problem:
    reg = _build_registry()
    if name not in reg:
        raise KeyError(f"Unknown problem '{name}'. Available: {', '.join(sorted(reg))}")
    return reg[name]
