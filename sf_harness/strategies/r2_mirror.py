"""Independent R2 wrong-side overlays on the current live bot; no production selector changes.

Every enabled mechanic adjusts prediction['s_hat'] before strategy_v2rd.book, so the side and
quantity use the same corrected forecast. All flags off delegates exactly to live_bots:active.
Only gate-known outlooks and products settled by the gate are used. R2 here means the latest
complete live block, not the public endpoint's historical window.

Remote dev eval:
  scripts/remote_eval.py eval --dataset full --start 2026-05-23 --stop 2026-07-24 \
    --strategy sf_harness.strategies.r2_mirror:strategy --params '{"anom_c": 3}'
"""
from __future__ import annotations

from unittest.mock import patch

import numpy as np
import pandas as pd

from sf_harness.strategies.load_solar_anom import _levels
from sf_harness.strategies.live_bots import BotOrders


def trailing_level(brief, spreads) -> float | None:
    """Mean settlement of D-2..D-4; D-1 is not a complete day at the D-1 noon gate."""
    if not len(spreads) or "spread" not in spreads:
        return None
    gate = pd.Timestamp(brief.get("simulated_gate_at")).tz_convert("UTC")
    times = pd.DatetimeIndex(pd.to_datetime(spreads["delivery_utc"], utc=True))
    keep = (times >= (gate - pd.Timedelta(days=4)).normalize()) & (times + pd.Timedelta(hours=1) <= gate)
    known = spreads.loc[keep, "spread"].set_axis(times[keep]).dropna()
    known = known[np.isfinite(known) & (known.index == known.index.floor("h"))]
    days = known.groupby(known.index.normalize()).agg(["size", "mean"])
    days = days.loc[days["size"] == 24, "mean"].sort_index().tail(3)
    return float(days.mean()) if len(days) == 3 else None


class R2Mirror(BotOrders):
    DEFAULTS = {
        "anom_c": 0.0,
        "weak_cap": 0.0,
        "conflict_cap": 0.0,
        "conflict_shift": 0.0,
    }

    def __init__(self):
        super().__init__("active")
        self.name = "r2_mirror"

    def fit_predict(self, split, params):
        p = {key: float(params.get(key, default)) for key, default in self.DEFAULTS.items()}
        if not any(p.values()):
            return super().fit_predict(split, {})

        import bot.strategy as active
        from bot import _v1_core as v1, strategy_v2rb as v2rb, strategy_v2rd as v2rd

        try:
            archive = v1.history_outlook()
        except (ValueError, OSError):
            archive = None
        seen = {}
        base_decide, base_book = active.decide, v2rd.book

        def decide(brief, spreads):
            day = pd.Timestamp(brief["delivery_day"]).normalize()
            levels = _levels(brief, archive)
            if levels is not None:
                seen[day] = levels
            anomaly = 0.0
            refs = [seen.get(day - pd.Timedelta(days=k)) for k in (7, 14)]
            if levels is not None and all(ref is not None for ref in refs):
                z = ((levels[0] - (refs[0][0] + refs[1][0]) / 2) / 1500.0
                     - (levels[1] - (refs[0][1] + refs[1][1]) / 2) / 500.0)
                anomaly = p["anom_c"] * float(np.clip(z, -2.0, 2.0))
            trailing = trailing_level(brief, spreads) if p["conflict_cap"] or p["conflict_shift"] else None
            def book(context, prediction, bias):
                edge = prediction["s_hat"].astype(float).to_numpy() + anomaly
                mean = float(np.nanmean(edge)) if np.isfinite(edge).any() else np.nan
                if trailing is not None and np.isfinite(mean):
                    direction = 1.0 if mean >= 0.0 else -1.0
                    opposite = trailing * direction < 0.0
                    if opposite and p["conflict_cap"]:
                        edge = np.clip(edge, -2 * p["conflict_cap"] * v2rb.K_REAL,
                                       2 * p["conflict_cap"] * v2rb.K_REAL)
                    if opposite and p["conflict_shift"]:
                        disagreement = float(np.clip((trailing - mean) / 40.0, -1.0, 1.0))
                        edge += p["conflict_shift"] * disagreement
                return base_book(context, prediction.assign(s_hat=edge), bias)

            # Only the already-successful v2rb prediction path is overlaid; fallbacks stay untouched.
            with patch.object(v2rd, "book", book):
                return base_decide(brief, spreads)

        with patch.object(active, "decide", decide):
            return super().fit_predict(split, {})


strategy = R2Mirror()
