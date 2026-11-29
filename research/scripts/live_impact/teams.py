"""Extract team orders from live day-ahead curves (pure functions + small CLI).

Zero-team market structure (history 2024-10..12, verified):
- market demand steps are all on the 0.1 EUR price grid; inflexible load bids 1200 (= cap);
- market supply on the 0.1 grid only in [-18.8, -0.4] (renewables); thermal steps are off-grid,
  >= 9.25 MW, and their prices repeat in >= 5 hours of the day (sizes shrink with outages).
Team orders (<= 20 MW, 1 per side per team-product, price in [-500, 1200]) are therefore:
- supply steps below -89.85 or an off-grid price seen in <= 4 hours with a step <= 20 MW (one team; bigger = thermal unit) of the day, or on-grid outside [-18.8,-0.4];
- demand steps at off-grid prices, or on-grid prices outside the market's daily demand price set;
- buys at the 1200 cap: estimated as D(1200) - mean(load forecasts) + 13.6 (history bias), sd 49 MW.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from bot.impact import clear  # noqa: E402

CACHE = Path(__file__).parent / "cache"
CAP = 1200.0
LOAD_BIAS = 13.6  # default: -mean of D(1200) - load blend in zero-team history (2024 Q4)


def _ongrid(p: np.ndarray) -> np.ndarray:
    return np.abs(p * 10 - np.round(p * 10)) < 1e-6


def steps(prod: dict) -> pd.DataFrame:
    p = np.asarray(prod["price_eur_mwh"], float)
    S = np.asarray(prod["cumulative_supply_mw"], float)
    D = np.asarray(prod["cumulative_demand_mw"], float)
    dS = np.diff(S, prepend=0.0)
    dD = D - np.r_[D[1:], 0.0]
    return pd.DataFrame({"p": p, "dS": dS, "dD": dD})


def team_orders(day_products: list[dict], load_blend: dict[str, float], cap_bias: dict[int, float] | None = None,
                max_step: float = 20.001) -> pd.DataFrame:
    """Rows: hour_start, side, price, mw, plus 'cap_buy_est' rows for the 1200 bucket."""
    per = {pr["delivery_start"]: steps(pr) for pr in day_products}
    sprice = Counter()
    dprice = Counter()
    for st in per.values():
        for r in st[st.dS > 1e-6].itertuples():
            sprice[round(r.p, 4)] += 1
        for r in st[(st.dD > 1e-6) & (st.p < CAP)].itertuples():
            dprice[round(r.p, 4)] += 1
    nh = len(per)
    out = []
    for t, st in per.items():
        on = _ongrid(st.p.values)
        for (r, o) in zip(st.itertuples(), on):
            if r.dS > 1e-6:
                team = (r.p < -89.85) or (o and not (-18.85 <= r.p <= -0.35)) or \
                       ((not o) and sprice[round(r.p, 4)] <= 4 and r.dS <= max_step)
                if team:
                    out.append((t, "sell", r.p, r.dS))
            if r.dD > 1e-6 and r.p < CAP:
                # market demand is on-grid and its price set repeats in (almost) every hour
                team = (not o) or dprice[round(r.p, 4)] <= nh // 2
                if team:
                    out.append((t, "buy", r.p, r.dD))
        dcap = float(st.loc[st.p >= CAP - 1e-9, "dD"].sum())
        bias = cap_bias[pd.Timestamp(t).hour] if cap_bias else -LOAD_BIAS
        out.append((t, "buy_cap_est", CAP, dcap - load_blend[t] - bias))
    return pd.DataFrame(out, columns=["delivery_start", "side", "price", "mw"])


def flows(day_products: list[dict], orders: pd.DataFrame) -> pd.DataFrame:
    """Filled team net flow per hour given the live clearing price (ties counted at 50 %)."""
    rows = []
    for pr in day_products:
        t = pr["delivery_start"]
        P, V = clear(np.asarray(pr["price_eur_mwh"], float), np.asarray(pr["cumulative_supply_mw"], float),
                     np.asarray(pr["cumulative_demand_mw"], float))
        o = orders[orders.delivery_start == t]
        b = o[o.side == "buy"]; s = o[o.side == "sell"]; cap = o[o.side == "buy_cap_est"].mw.sum()
        fb = b.mw[b.price > P + 1e-9].sum() + 0.5 * b.mw[np.isclose(b.price, P)].sum()
        fs = s.mw[s.price < P - 1e-9].sum() + 0.5 * s.mw[np.isclose(s.price, P)].sum()
        rows.append(dict(delivery_start=t, da_curve=P, vol_curve=V, buy_lim_total=b.mw.sum(),
                         sell_total=s.mw.sum(), buy_filled=fb, sell_filled=fs, buy_cap_est=cap,
                         n_buy=len(b), n_sell=len(s)))
    return pd.DataFrame(rows)
