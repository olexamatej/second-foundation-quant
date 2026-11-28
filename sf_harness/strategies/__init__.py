"""Strategy registry + dynamic `module:Class` loader (avoids git conflicts across agents)."""

from __future__ import annotations

import importlib

from sf_harness.core import Strategy
from sf_harness.strategies.baselines import NaiveStrategy, ZeroStrategy
from sf_harness.strategies.oracle import OracleStrategy


def _build_registry() -> dict[str, Strategy]:
    return {
        "zero": ZeroStrategy(),
        "naive": NaiveStrategy(),
        "oracle": OracleStrategy(),
    }


def is_builtin(strategy: Strategy) -> bool:
    """True for an instance of a registry class (`zero`, `naive`, `oracle`), not a user strategy."""
    return type(strategy) in {type(s) for s in _build_registry().values()}


def list_strategies() -> list[str]:
    return sorted(_build_registry().keys())


def get_strategy(name: str) -> Strategy:
    """Resolve a built-in strategy name or dynamic `pkg.module:ClassName` spec."""
    if ":" in name:
        mod_path, cls_name = name.split(":", 1)
        mod = importlib.import_module(mod_path)
        cls = getattr(mod, cls_name)
        return cls() if isinstance(cls, type) else cls

    reg = _build_registry()
    if name not in reg:
        raise KeyError(
            f"Unknown strategy '{name}'. Available: {', '.join(sorted(reg))} "
            "or pass `module.path:ClassName`."
        )
    return reg[name]
