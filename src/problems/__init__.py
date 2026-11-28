"""Problem registry: maps CLI problem names to Problem adapters."""

from __future__ import annotations

from src.core import Problem
from src.problems.auction_sim import AuctionSimProblem
from src.problems.epf_de import EPFBatteryProblem, EPFDEProblem


def _build_registry() -> dict[str, Problem]:
    return {
        "epf_de": EPFDEProblem(market="DE", synthetic=False),
        "epf_np": EPFDEProblem(market="NP", synthetic=False),
        "epf_fr": EPFDEProblem(market="FR", synthetic=False),
        "epf_de_synth": EPFDEProblem(market="DE", synthetic=True),
        "epf_battery": EPFBatteryProblem(market="DE", synthetic=False),
        "epf_battery_synth": EPFBatteryProblem(market="DE", synthetic=True),
        "auction_sim": AuctionSimProblem(),
    }


def list_problems() -> list[str]:
    return sorted(_build_registry().keys())


def get_problem(name: str) -> Problem:
    reg = _build_registry()
    if name not in reg:
        raise KeyError(f"Unknown problem '{name}'. Available: {', '.join(sorted(reg))}")
    return reg[name]
