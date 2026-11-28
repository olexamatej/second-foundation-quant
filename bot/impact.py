"""Day-ahead price impact of our own orders, and volume sizing against it.

Pure functions, no I/O. Two entry points:

- With a curve snapshot (price, supply, demand arrays of one hourly product, as in
  `day_ahead_curves` or `GET /api/game/day-ahead-curves`): `clear`, `clear_with_order`, `impact`.
- Without one (the target day's curves are released only after it settles): `impact_mw(hour, side, volume)`
  reads the historical hour profile `PROFILE`, and `optimal_volume` sizes an order against it.

Signs: `impact` is the change of the clearing price, so a buy gives >= 0 and a sell <= 0.
`impact_mw` returns the adverse move in EUR/MWh (>= 0 for both sides).

Clearing rule (kit/05_data-reference.md), reproduces all 17,544 historical hours exactly:
first price index i where supply >= demand; if supply[i-1] >= demand[i] the crossing falls on a
buyer's step and the price is price[i-1], volume min(supply[i-1], demand[i-1]); otherwise price[i],
volume min(supply[i], demand[i]).

PROFILE comes from the zero-team history (2023-2024). Live curves also carry the other teams'
orders, which mostly add volume on the same side as ours, so these numbers are a LOWER bound on
live impact. See research/impact.md.
"""

from __future__ import annotations

from typing import Literal

import numpy as np

Side = Literal["buy", "sell"]


def clear(price: np.ndarray, supply: np.ndarray, demand: np.ndarray) -> tuple[float, float]:
    """Clearing (price, volume) of one product's step curves sorted by ascending price."""
    ok = supply >= demand
    if not ok.any():
        return float("nan"), float("nan")
    i = int(np.argmax(ok))
    if i > 0 and supply[i - 1] >= demand[i]:
        return float(price[i - 1]), float(min(supply[i - 1], demand[i - 1]))
    return float(price[i]), float(min(supply[i], demand[i]))


def _insert_level(price, supply, demand, level):
    """Add `level` as a breakpoint without changing the curves (no-op if it already exists)."""
    j = int(np.searchsorted(price, level))
    if j < len(price) and price[j] == level:
        return price, supply, demand
    s = supply[j - 1] if j > 0 else 0.0  # MW offered at or below `level`
    d = demand[j] if j < len(price) else 0.0  # MW bid at or above `level`
    return np.insert(price, j, level), np.insert(supply, j, s), np.insert(demand, j, d)


def clear_with_order(
    price: np.ndarray,
    supply: np.ndarray,
    demand: np.ndarray,
    side: Side,
    volume: float,
    limit: float | None = None,
) -> tuple[float, float]:
    """Clearing price and our filled MW after adding one limit order (limit=None: price taker).

    A marginal order (limit == clearing price) is filled pro rata with the rest of that step.
    """
    price = np.asarray(price, float)
    supply = np.asarray(supply, float)
    demand = np.asarray(demand, float)
    if volume <= 0:
        return clear(price, supply, demand)[0], 0.0
    if limit is None:
        limit = np.inf if side == "buy" else -np.inf
    if np.isfinite(limit):
        price, supply, demand = _insert_level(price, supply, demand, float(limit))
    if side == "buy":
        ours = np.where(price <= limit, volume, 0.0)
        p, q = clear(price, supply, demand + ours)
        if not np.isfinite(p) or limit < p:
            return p, 0.0
        if limit > p:
            return p, float(volume)
        # Marginal: bids strictly above p are filled first, the step at p shares the rest.
        k = int(np.searchsorted(price, p))
        above = demand[k + 1] if k + 1 < len(price) else 0.0
        at_step = demand[k] + volume - above
        return p, float(volume * np.clip((q - above) / at_step, 0.0, 1.0)) if at_step > 0 else 0.0
    ours = np.where(price >= limit, volume, 0.0)
    p, q = clear(price, supply + ours, demand)
    if not np.isfinite(p) or limit > p:
        return p, 0.0
    if limit < p:
        return p, float(volume)
    k = int(np.searchsorted(price, p))
    below = supply[k - 1] if k > 0 else 0.0
    at_step = supply[k] + volume - below
    return p, float(volume * np.clip((q - below) / at_step, 0.0, 1.0)) if at_step > 0 else 0.0


def impact(
    price: np.ndarray,
    supply: np.ndarray,
    demand: np.ndarray,
    side: Side,
    volume: float,
    limit: float | None = None,
) -> float:
    """Signed change of the clearing price (EUR/MWh) caused by our order."""
    base = clear(np.asarray(price, float), np.asarray(supply, float), np.asarray(demand, float))[0]
    return clear_with_order(price, supply, demand, side, volume, limit)[0] - base


def impact_taker(price: np.ndarray, supply: np.ndarray, demand: np.ndarray, side: Side, volumes) -> np.ndarray:
    """Signed price-taker impact for several volumes at once (vectorised)."""
    price = np.asarray(price, float)
    supply = np.asarray(supply, float)
    demand = np.asarray(demand, float)
    v = np.asarray(volumes, float)[:, None]
    zero = np.zeros_like(v)
    S = supply + (v if side == "sell" else zero)
    D = demand + (v if side == "buy" else zero)
    ok = S >= D
    i = np.argmax(ok, axis=1)
    prev = np.maximum(i - 1, 0)
    rows = np.arange(len(v))
    buyer = (i > 0) & (S[rows, prev] >= D[rows, i])
    p = np.where(buyer, price[prev], price[i])
    p = np.where(ok.any(axis=1), p, np.nan)
    return p - clear(price, supply, demand)[0]


# --- Hour profile from the zero-team history ----------------------------------------------------
# MEAN adverse price-taker impact (EUR/MWh, >= 0) by UTC hour (market_tz is UTC) at PROFILE_VOLUMES,
# 2023-2024, 730 days per hour. Mean, not median: PnL is linear in the impact, and the median is 0 up
# to 60 MW while rare merit-order jumps (p99 at 180 MW: 19 EUR/MWh) carry the cost.
# The mean is linear, about 8.6 EUR/MWh per GW for every hour and side; hour differences are noise.
# Volumes above 180 MW stand for the other teams' same-side flow (`others_mw`).
# ZERO-TEAM: live curves carry other teams' orders, so live impact is at least this.
PROFILE_VOLUMES = (0.0, 20.0, 60.0, 120.0, 180.0, 500.0, 1000.0, 2000.0, 3000.0)
PROFILE: dict[str, dict[int, tuple[float, ...]]] = {
    "buy": {
        0: (0.0, 0.19, 0.56, 0.98, 1.46, 4.12, 8.63, 18.40, 28.18),
        1: (0.0, 0.13, 0.42, 0.85, 1.33, 4.07, 8.56, 17.95, 28.03),
        2: (0.0, 0.21, 0.47, 0.91, 1.36, 3.54, 7.51, 16.93, 27.02),
        3: (0.0, 0.13, 0.47, 0.92, 1.41, 3.73, 7.58, 16.35, 26.94),
        4: (0.0, 0.13, 0.38, 0.81, 1.25, 3.47, 7.63, 16.71, 26.75),
        5: (0.0, 0.18, 0.47, 1.01, 1.51, 4.23, 8.28, 17.75, 26.70),
        6: (0.0, 0.16, 0.51, 1.04, 1.55, 4.64, 9.49, 18.10, 26.59),
        7: (0.0, 0.18, 0.51, 1.00, 1.50, 4.40, 9.11, 18.46, 27.70),
        8: (0.0, 0.23, 0.62, 1.18, 1.82, 4.69, 9.06, 18.35, 27.41),
        9: (0.0, 0.17, 0.53, 1.10, 1.61, 4.66, 9.46, 18.23, 27.65),
        10: (0.0, 0.15, 0.59, 1.10, 1.67, 4.53, 8.72, 17.67, 25.88),
        11: (0.0, 0.17, 0.50, 0.97, 1.54, 4.20, 8.04, 16.44, 25.68),
        12: (0.0, 0.20, 0.52, 1.09, 1.66, 4.49, 9.00, 17.12, 25.99),
        13: (0.0, 0.17, 0.53, 1.08, 1.61, 4.68, 9.42, 17.90, 26.19),
        14: (0.0, 0.14, 0.53, 1.04, 1.69, 4.19, 8.39, 17.01, 25.80),
        15: (0.0, 0.18, 0.56, 1.10, 1.66, 4.19, 8.08, 17.40, 26.86),
        16: (0.0, 0.19, 0.53, 1.24, 1.87, 4.72, 9.45, 19.29, 29.43),
        17: (0.0, 0.21, 0.50, 1.05, 1.56, 4.30, 8.90, 18.50, 28.78),
        18: (0.0, 0.16, 0.52, 1.07, 1.61, 4.38, 8.79, 18.85, 29.53),
        19: (0.0, 0.14, 0.39, 0.87, 1.34, 3.75, 7.94, 17.53, 28.21),
        20: (0.0, 0.15, 0.47, 0.99, 1.44, 3.76, 7.80, 15.71, 24.51),
        21: (0.0, 0.19, 0.59, 1.12, 1.63, 4.31, 8.77, 16.68, 24.04),
        22: (0.0, 0.22, 0.64, 1.20, 1.80, 4.83, 9.63, 19.12, 27.75),
        23: (0.0, 0.17, 0.54, 1.06, 1.64, 4.58, 9.30, 18.24, 27.68),
    },
    "sell": {
        0: (0.0, 0.20, 0.56, 1.02, 1.57, 4.27, 8.15, 15.56, 23.78),
        1: (0.0, 0.14, 0.42, 0.87, 1.31, 3.45, 7.20, 15.59, 23.90),
        2: (0.0, 0.17, 0.45, 0.88, 1.34, 3.63, 7.54, 15.36, 24.11),
        3: (0.0, 0.12, 0.42, 0.93, 1.37, 3.69, 7.75, 16.09, 25.46),
        4: (0.0, 0.16, 0.42, 0.87, 1.27, 3.93, 8.15, 17.01, 25.53),
        5: (0.0, 0.18, 0.51, 0.91, 1.42, 3.87, 8.10, 16.20, 25.20),
        6: (0.0, 0.17, 0.48, 1.00, 1.42, 4.03, 8.03, 16.50, 24.82),
        7: (0.0, 0.15, 0.48, 0.98, 1.61, 4.52, 8.52, 17.42, 26.57),
        8: (0.0, 0.18, 0.58, 1.13, 1.74, 4.53, 8.84, 17.54, 27.51),
        9: (0.0, 0.19, 0.60, 1.12, 1.68, 4.55, 9.03, 17.59, 26.52),
        10: (0.0, 0.14, 0.51, 1.09, 1.59, 4.31, 8.69, 18.19, 26.48),
        11: (0.0, 0.18, 0.52, 0.98, 1.54, 4.39, 9.31, 17.75, 26.70),
        12: (0.0, 0.20, 0.61, 1.20, 1.80, 4.66, 9.18, 17.22, 26.01),
        13: (0.0, 0.19, 0.57, 1.12, 1.62, 4.41, 8.95, 17.38, 26.09),
        14: (0.0, 0.15, 0.52, 0.98, 1.48, 4.42, 8.76, 18.07, 26.75),
        15: (0.0, 0.19, 0.53, 1.06, 1.63, 4.35, 8.02, 16.50, 25.82),
        16: (0.0, 0.15, 0.51, 1.03, 1.57, 4.66, 8.82, 17.30, 25.47),
        17: (0.0, 0.18, 0.52, 1.09, 1.52, 4.23, 8.98, 17.98, 26.67),
        18: (0.0, 0.15, 0.44, 0.87, 1.34, 4.07, 8.36, 16.70, 25.38),
        19: (0.0, 0.14, 0.50, 0.94, 1.45, 4.06, 8.11, 16.79, 25.49),
        20: (0.0, 0.15, 0.57, 1.05, 1.56, 4.20, 8.36, 17.63, 26.82),
        21: (0.0, 0.19, 0.58, 1.18, 1.75, 4.75, 9.50, 19.31, 28.37),
        22: (0.0, 0.18, 0.57, 1.15, 1.69, 4.61, 9.25, 17.48, 25.11),
        23: (0.0, 0.18, 0.48, 0.93, 1.42, 3.94, 7.82, 15.39, 23.10),
    },
}
K_EUR_PER_MWH_PER_MW = 0.0086  # linear fit of the mean impact, both sides
# Inferred, not measured: realised moves ~0.0195 EUR/MWh per MW of undelivered DA position against
# us (research/discovery.md imbalance regression). Pass as `realised_k` to `optimal_volume`.
REALISED_K_IMBALANCE = 0.0195


def impact_mw(hour: int, side: Side, volume: float, others_mw: float = 0.0, scale: float = 1.0) -> float:
    """Expected adverse DA move (EUR/MWh, >= 0) when our `volume` joins `others_mw` of same-side flow.

    `scale` multiplies the historical profile (use > 1 when live curves look steeper than history).
    Beyond 3000 MW the profile extrapolates linearly with the last segment's slope.
    """
    prof = PROFILE[side][int(hour) % 24]
    x = float(volume) + float(others_mw)
    if x > PROFILE_VOLUMES[-1]:
        slope = (prof[-1] - prof[-2]) / (PROFILE_VOLUMES[-1] - PROFILE_VOLUMES[-2])
        return scale * (prof[-1] + slope * (x - PROFILE_VOLUMES[-1]))
    return scale * float(np.interp(x, PROFILE_VOLUMES, prof))


def optimal_volume(
    expected_spread: float,
    hour: int,
    cap: float,
    side: Side | None = None,
    others_mw: float = 0.0,
    scale: float = 1.0,
    realised_k: float = 0.0,
    step: float = 1.0,
) -> float:
    """Volume (MW) on [0, cap] maximising v * (edge - impact(others + v)), edge = signed expected spread.

    expected_spread = E[realised - DA] without our order; side defaults to its sign (buy if > 0).
    Same-side flow of other teams (`others_mw`) moves the DA we all get, so it eats the edge too.
    `realised_k` (EUR/MWh per MW) adds the adverse move of the REALISED price from the undelivered
    position (system imbalance). Not measurable in zero-team history; research/discovery.md infers
    REALISED_K_IMBALANCE = 0.0195 from the imbalance-price regression. Default 0 = measured part only.
    Returns 0 when no volume has a positive expected PnL.
    With linear costs k = k_da + realised_k: v* = (|s| - k*others) / (2k), so the full cap is optimal
    once |s| >= k * (2*cap + others): 3.1 EUR/MWh (k_da only) or 10 EUR/MWh (with 0.0195), cap 180.
    """
    side = side or ("buy" if expected_spread > 0 else "sell")
    edge = expected_spread if side == "buy" else -expected_spread
    if edge <= 0 or cap <= 0:
        return 0.0
    prof = PROFILE[side][int(hour) % 24]
    v = np.append(np.arange(0.0, cap, step), cap)
    x = v + others_mw
    imp = np.interp(x, PROFILE_VOLUMES, prof)
    over = x > PROFILE_VOLUMES[-1]
    if over.any():
        slope = (prof[-1] - prof[-2]) / (PROFILE_VOLUMES[-1] - PROFILE_VOLUMES[-2])
        imp[over] = prof[-1] + slope * (x[over] - PROFILE_VOLUMES[-1])
    pnl = v * (edge - scale * imp - realised_k * x)
    i = int(np.argmax(pnl))
    return float(v[i]) if pnl[i] > 0 else 0.0


def limit_price(expected_da: float, expected_spread: float, frac: float = 0.25) -> float:
    """Limit price instead of the cap/floor: expected DA moved by `frac` of the expected spread.

    Buy (s > 0): highest DA we accept = DA_hat + frac*s. Sell (s < 0): lowest = DA_hat + frac*s.
    frac = 0.25 was best in research/impact.md (also against a 3 EUR fixed offset and 0.5, 1.0).
    """
    return float(expected_da + frac * expected_spread)
