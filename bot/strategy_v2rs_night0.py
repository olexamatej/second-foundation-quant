"""Candidate v2rs_night0: live v2rs (thermal=True, wind=False) flat during UTC 00-05."""
from __future__ import annotations
from typing import Any
import pandas as pd
from sf_harness.strategies.crowd_adapt import decide_with_params

def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    return decide_with_params(brief, spreads, {"night_damp": 0.0, "thermal": True, "wind": False})
