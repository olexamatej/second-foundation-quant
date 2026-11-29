"""Deployed bot (`bot.strategy`) with a daily load/solar forecast-anomaly shift added to Ŝ (FINDINGS `load-solar-anom`).

z(D) = (L(D) − ½(L(D−7) + L(D−14))) / 1500 MW − (S(D) − ½(S(D−7) + S(D−14))) / 500 MW, where L / S are the
day means of the gate outlook's 4-provider mean load / solar forecast, as seen in each day's own brief.
Every product of D gets Ŝ + anom_c · clip(z, −2, 2). Load above (solar below) the same weekday's recent level
→ long. Leaders' extra side beyond ours on 60 MW one-sided days loads on these two anomalies
(research/leaders60/README.md). anom_c = 0 reproduces `live_bots:active` exactly.

Eval: `scripts/remote_eval.py eval --strategy sf_harness.strategies.load_solar_anom:strategy --params '{"anom_c": 3}'`.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from unittest.mock import patch

from sf_harness.strategies.live_bots import BotOrders

LOAD_SCALE_MW = 1500.0  # pre-registered, ≈ 1 sd of the daily load anomaly (history and live)
SOLAR_SCALE_MW = 500.0
Z_CLIP = 2.0


def _levels(brief: dict[str, Any], archive: pd.DataFrame | None) -> tuple[float, float] | None:
    """(load, solar) day means of the 4-provider mean forecast in the gate outlook, or None.
    Live briefs carry the outlook; archive briefs don't, so the archive's outlook_hourly rows (gate-time) stand in."""
    from bot import _v1_core as v1

    o = v1.outlook_from_brief(brief)
    if o is None and archive is not None:
        products = [pd.Timestamp(t).tz_convert("UTC") for t in brief["products"]]
        o = archive.reindex(products)
    cols = {k: [f"{k}_forecaster_{i}" for i in range(1, 5)] for k in ("load", "solar")}
    if o is None or len(o) < 24 or any(c not in o for cs in cols.values() for c in cs):
        return None
    load, solar = (o[cols[k]].mean(axis=1).mean() for k in ("load", "solar"))
    return (float(load), float(solar)) if np.isfinite(load) and np.isfinite(solar) else None


class LoadSolarAnom(BotOrders):
    DEFAULTS = {"anom_c": 0.0}

    def __init__(self) -> None:
        super().__init__("active")
        self.name = "load_solar_anom"

    def fit_predict(self, split, params):
        c = float(params.get("anom_c", 0.0))
        if c == 0.0:
            return super().fit_predict(split, params)
        import bot.strategy as active
        from bot import strategy_v2rs

        from bot import _v1_core as v1

        try:
            archive = v1.history_outlook()
        except (ValueError, OSError):
            archive = None
        seen: dict[pd.Timestamp, tuple[float, float]] = {}
        shift = {"s": 0.0}
        base_decide, base_ladder = active.decide, strategy_v2rs.ladder

        def decide(brief, spreads):
            day = pd.Timestamp(brief["delivery_day"]).normalize()
            lv = _levels(brief, archive)
            if lv is not None:
                seen[day] = lv
            refs = [seen.get(day - pd.Timedelta(days=k)) for k in (7, 14)]
            if lv is None or any(r is None for r in refs):
                shift["s"] = 0.0
            else:
                z = ((lv[0] - (refs[0][0] + refs[1][0]) / 2) / LOAD_SCALE_MW
                     - (lv[1] - (refs[0][1] + refs[1][1]) / 2) / SOLAR_SCALE_MW)
                shift["s"] = c * float(np.clip(z, -Z_CLIP, Z_CLIP))
            try:
                return base_decide(brief, spreads)
            finally:
                shift["s"] = 0.0

        def ladder(s_hat, d_hat, cap_mw, n, lo, hi):
            return base_ladder(s_hat + shift["s"] if np.isfinite(s_hat) else s_hat, d_hat, cap_mw, n, lo, hi)

        with patch.object(active, "decide", decide), patch.object(strategy_v2rs, "ladder", ladder):
            return super().fit_predict(split, params)


strategy = LoadSolarAnom()
