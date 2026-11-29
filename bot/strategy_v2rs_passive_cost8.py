"""Candidate v2rs_passive_cost8: passive v2rb ladder + 8 EUR/MWh crowd-cost deadband (thermal=True, wind=False)."""
from __future__ import annotations
from typing import Any
import pandas as pd
from sf_harness.strategies.crowd_adapt import decide_with_params

def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    return decide_with_params(brief, spreads, {"passive_ladder": True, "crowd_cost": 8.0, "thermal": True, "wind": False})
