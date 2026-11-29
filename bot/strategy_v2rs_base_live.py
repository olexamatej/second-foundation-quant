"""Candidate v2rs_base_live: exact reproduction of origin/master live strategy (v2rs + thermal=True, wind=False)."""
from __future__ import annotations
from typing import Any
import pandas as pd
from sf_harness.strategies.crowd_adapt import decide_with_params

def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    return decide_with_params(brief, spreads, {"thermal": True, "wind": False})
