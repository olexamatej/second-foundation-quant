"""Candidate v2rs_k3: live v2rs (thermal=True, wind=False) with 3x effective impact K (K_eff=0.0585)."""
from __future__ import annotations
from typing import Any
import pandas as pd
from sf_harness.strategies.crowd_adapt import decide_with_params

def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    return decide_with_params(brief, spreads, {"crowd_k_mult": 3.0, "thermal": True, "wind": False})
