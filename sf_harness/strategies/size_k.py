"""Deployed bot (`bot.strategy`, v2rs) with the sizing constant of bot/strategy_v2rs_size.py: q = min(cap, |Ŝ|/2·size_k).

Flag `size_k` (EUR/MWh per MW). The default K_REAL = 0.0195 reproduces `live_bots:active` exactly; only the size
of each book changes, the ladder spacing stays K_REAL. The harness fills at fixed prices with no impact, so its
Δ is not decision evidence for sizing; the gate is the curve re-clear in research/size_k (FINDINGS `size-k-180`).

`dump_books` (diagnostic, not a mechanic): print one `SIZEK|day|s,d;...` line per decided day with the (Ŝ, D̂)
that reached the ladder, so research/size_k/reclear.py can rebuild and re-clear the book on DA curves.
Run it with --no-causality-check, or the forked probes print too.
"""

from __future__ import annotations

from unittest.mock import patch

import numpy as np
import pandas as pd

from bot import strategy_v2 as v2
from bot import strategy_v2rs as rs
from bot import strategy_v2rs_size as sized
from sf_harness.strategies.live_bots import BotOrders


class SizeK(BotOrders):
    DEFAULTS = {"size_k": v2.K_REAL, "dump_books": False}

    def __init__(self) -> None:
        super().__init__("active")
        self.name = "size_k"

    def fit_predict(self, split, params):
        import bot.strategy as live

        p = {**self.DEFAULTS, **params}
        calls: list[tuple[float, float]] = []

        def ladder(s_hat, d_hat, cap_mw, n, lo, hi):
            calls.append((float(s_hat), float(d_hat)))
            return sized.ladder(s_hat, d_hat, cap_mw, n, lo, hi)

        decide = live.decide

        def dumped(brief, spreads):
            calls.clear()
            orders = decide(brief, spreads)
            day = pd.Timestamp(min(brief["products"])).tz_convert("UTC").strftime("%Y-%m-%d")
            if len(calls) == len(brief["products"]):
                body = ";".join(f"{s:.3f},{d:.3f}" if np.isfinite(s) else "nan,nan" for s, d in calls)
                print(f"SIZEK|{day}|{body}", flush=True)
            return orders

        with (
            patch.object(sized, "SIZE_K", float(p["size_k"])),
            patch.object(rs, "ladder", ladder),
            patch.object(live, "decide", dumped if p["dump_books"] else decide),
        ):
            return super().fit_predict(split, params)


strategy = SizeK()
