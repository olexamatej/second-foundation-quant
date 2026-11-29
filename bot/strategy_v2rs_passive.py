"""Candidate v2rs_passive: live v2rs (thermal=True, wind=False) with passive v2rb ladder (no +20 EUR aggression)."""
from __future__ import annotations
from typing import Any
import pandas as pd
from sf_harness.strategies.crowd_adapt import decide_with_params

def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    return decide_with_params(brief, spreads, {"passive_ladder": True, "thermal": True, "wind": False})
