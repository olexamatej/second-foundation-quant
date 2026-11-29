"""Candidate v2rs_off8: live v2rs (thermal=True, wind=False) with +8 EUR aggressive shift instead of +20."""
from __future__ import annotations
from typing import Any
import pandas as pd
from sf_harness.strategies.crowd_adapt import decide_with_params

def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    return decide_with_params(brief, spreads, {"agg_off": 8.0, "thermal": True, "wind": False})
