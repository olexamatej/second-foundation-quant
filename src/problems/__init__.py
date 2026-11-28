"""Problem registry: maps CLI problem names to Problem adapters."""

from __future__ import annotations

from src.core import Problem
from src.problems.auction_sim import AuctionSimProblem
from src.problems.epf_de import EPFBatteryProblem, EPFDEProblem


def _build_registry() -> dict[str, Problem]:
    return {
        "epf_de_synth": EPFDEProblem(),
        "epf_battery_synth": EPFBatteryProblem(),
        "auction_sim": AuctionSimProblem(),
    }


def list_problems() -> list[str]:
    return sorted(_build_registry().keys())


def get_problem(name: str) -> Problem:
    reg = _build_registry()
    if name not in reg:
        raise KeyError(f"Unknown problem '{name}'. Available: {', '.join(sorted(reg))}")
    return reg[name]
