"""Pure-Python Oracle ceiling & component decomposition for live + historical markets.

Zero numpy/pandas dependency so it runs identically inside the slim Strategy Lab Docker image
(`python:3.13-slim` + `pyarrow`) AND inside `bot/oracle.py` / CLI scripts on the VM.

Physics (calibrated on 17,544 historical hours and verified at R^2=0.932 on live rounds):
  - Linear imbalance spread decomposition:
      s_solar   = -0.0195 * (solar_mw - solar_da)
      s_wind    = -0.0191 * (wind_mw  - wind_da)
      s_load    = +0.0211 * (demand_mw - load_da)
      s_thermal = -0.0100 * (thermal_available_mw - thermal_announced_mw)
      s_resid   = spread - (s_solar + s_wind + s_load + s_thermal)
    where DA provider weights are:
      solar: (0.366, 0.069, 0.377, 0.188)
      wind:  (0.664, 0.212, 0.054, 0.070)
      load:  (0.250, 0.250, 0.250, 0.250)
  - Price impact per MW:
      k_da_mean    = 0.0086 EUR/MWh/MW (mean DA step-curve impact)
      k_realised   = 0.0195 EUR/MWh/MW (realised imbalance self-impact)
      k_total      = 0.0281 EUR/MWh/MW
    For an hour with spread `s` and per-side MW cap `cap_mw` (and optional exact DA slope `k_da`):
      v*   = min(cap_mw, |s| / (2 * k_eff))
      pnl* = v* * (|s| - k_eff * v*)     (hindsight-optimal single-team virtual bid)
      pnl0 = cap_mw * |s|                (frictionless ceiling, zero self-impact)
  - Component attribution (exact additive Shapley / directional decomposition of `pnl*`):
      Since `s = s_solar + s_wind + s_load + s_thermal + s_resid`, multiplying each component by
      `net_mw = sign(s) * v*` distributes gross PnL `|s| * v*` across the 5 sources:
        `gross_pnl = sum_c (net_mw * s_c)`
      while `impact_tax = -k_eff * v*^2` is the unavoidable self-impact cost.
      Standalone component ceiling (max earnable if you ONLY knew component `c` perfectly):
        `v_c = min(cap_mw, |s_c| / (2 * k_eff))`
        `pnl_c = (sign(s_c) * v_c) * (s - k_eff * sign(s_c) * v_c)`
"""

from __future__ import annotations

import math
from typing import Any

DA_WEIGHTS: dict[str, tuple[float, float, float, float]] = {
    "solar": (0.366, 0.069, 0.377, 0.188),
    "wind": (0.664, 0.212, 0.054, 0.070),
    "load": (0.250, 0.250, 0.250, 0.250),
}

SPREAD_PER_MW: dict[str, float] = {
    "solar": -0.0195,
    "wind": -0.0191,
    "load": 0.0211,
    "thermal": -0.0100,
}

K_DA_MEAN = 0.0086
K_REALISED = 0.0195
K_TOTAL_DEFAULT = K_DA_MEAN + K_REALISED  # 0.0281 EUR/MWh per MW

DEFAULT_ARCHIVE_CAP_MW = 180.0
DEFAULT_LIVE_CAP_MW = 20.0

COMPONENTS = ("wind", "solar", "load", "thermal", "residual")


def _finite(value: Any) -> float | None:
    if value is None:
        return None
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def da_blend(outlook_row: dict[str, Any], kind: str) -> float | None:
    """Compute the DA auction's fixed provider blend for solar/wind/load."""
    weights = DA_WEIGHTS[kind]
    total = 0.0
    for idx, w in enumerate(weights, start=1):
        val = _finite(outlook_row.get(f"{kind}_forecaster_{idx}"))
        if val is None:
            return None
        total += w * val
    return total


def decompose_fundamentals(
    spread: float | None,
    outlook_row: dict[str, Any] | None,
    realised_row: dict[str, Any] | None,
) -> dict[str, float] | None:
    """Decompose an hourly spread into (wind, solar, load, thermal, residual) in EUR/MWh."""
    sp = _finite(spread)
    if sp is None or not outlook_row or not realised_row:
        return None

    s_da = da_blend(outlook_row, "solar")
    w_da = da_blend(outlook_row, "wind")
    l_da = da_blend(outlook_row, "load")
    th_da = _finite(outlook_row.get("thermal_announced_mw"))

    s_real = _finite(realised_row.get("solar_mw"))
    w_real = _finite(realised_row.get("wind_mw"))
    l_real = _finite(realised_row.get("demand_mw"))
    th_real = _finite(realised_row.get("thermal_available_mw"))

    if None in (s_da, w_da, l_da, th_da, s_real, w_real, l_real, th_real):
        return None

    s_solar = SPREAD_PER_MW["solar"] * (s_real - s_da)  # type: ignore[operator]
    s_wind = SPREAD_PER_MW["wind"] * (w_real - w_da)    # type: ignore[operator]
    s_load = SPREAD_PER_MW["load"] * (l_real - l_da)    # type: ignore[operator]
    s_thermal = SPREAD_PER_MW["thermal"] * (th_real - th_da)  # type: ignore[operator]
    s_resid = sp - (s_solar + s_wind + s_load + s_thermal)

    return {
        "wind": s_wind,
        "solar": s_solar,
        "load": s_load,
        "thermal": s_thermal,
        "residual": s_resid,
    }


def oracle_hour_result(
    spread: float | None,
    *,
    cap_buy_mw: float = DEFAULT_ARCHIVE_CAP_MW,
    cap_sell_mw: float | None = None,
    k_eff: float = K_TOTAL_DEFAULT,
    fundamentals: dict[str, float] | None = None,
) -> dict[str, Any] | None:
    """Compute exact impact-aware oracle PnL, net MW, frictionless ceiling, and component breakdown."""
    sp = _finite(spread)
    if sp is None:
        return None
    sell_cap = cap_buy_mw if cap_sell_mw is None else cap_sell_mw
    cap_mw = cap_buy_mw if sp >= 0.0 else sell_cap
    if cap_mw <= 0.0 or abs(sp) < 1e-12:
        return {
            "pnl_eur": 0.0,
            "net_energy_mwh": 0.0,
            "frictionless_pnl_eur": 0.0,
            "impact_tax_eur": 0.0,
            "cap_mw": cap_mw,
        }

    sgn = 1.0 if sp > 0.0 else -1.0
    abs_sp = abs(sp)
    v_opt = min(cap_mw, abs_sp / (2.0 * k_eff)) if k_eff > 0.0 else cap_mw
    net_mw = sgn * v_opt
    gross_pnl = v_opt * abs_sp
    impact_tax = k_eff * v_opt * v_opt
    pnl = max(0.0, gross_pnl - impact_tax)
    frictionless = cap_mw * abs_sp

    result: dict[str, Any] = {
        "pnl_eur": round(pnl, 2),
        "net_energy_mwh": round(net_mw, 3),
        "frictionless_pnl_eur": round(frictionless, 2),
        "impact_tax_eur": round(impact_tax, 2),
        "cap_mw": round(cap_mw, 3),
    }

    if fundamentals:
        # Exact additive contribution to oracle gross PnL: net_mw * s_c sums to gross_pnl.
        contrib = {c: round(net_mw * fundamentals[c], 2) for c in COMPONENTS}
        # Standalone earnable PnL if a bot ONLY had perfect oracle knowledge of component c:
        standalone: dict[str, float] = {}
        for c in COMPONENTS:
            sc = fundamentals[c]
            if abs(sc) < 1e-12:
                standalone[c] = 0.0
                continue
            sc_sgn = 1.0 if sc > 0.0 else -1.0
            c_cap = cap_buy_mw if sc_sgn > 0 else sell_cap
            vc = min(c_cap, abs(sc) / (2.0 * k_eff)) if k_eff > 0.0 else c_cap
            q_c = sc_sgn * vc
            standalone[c] = round(q_c * (sp - k_eff * q_c), 2)
        result["components_eur"] = contrib
        result["standalone_eur"] = standalone

    return result


def summarize_oracle_window(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate oracle ceiling, team capture, volatility regimes, and fundamental attribution
    over a list of hourly market rows (each optionally carrying `oracle_result` and `team_result`).
    """
    settled = [r for r in rows if r.get("oracle_result") is not None and _finite(r.get("spread_eur_mwh")) is not None]
    if not settled:
        return {"settled_hours": 0}

    oracle_pnl = 0.0
    frictionless_pnl = 0.0
    impact_tax = 0.0
    team_pnl = 0.0
    team_hours = 0
    team_wins = 0
    team_filled_hours = 0
    team_mwh = 0.0
    oracle_mwh = 0.0
    caps: set[float] = set()

    comp_contrib = {c: 0.0 for c in COMPONENTS}
    comp_standalone = {c: 0.0 for c in COMPONENTS}
    comp_hours = 0

    for row in settled:
        orc = row["oracle_result"]
        oracle_pnl += orc["pnl_eur"]
        frictionless_pnl += orc.get("frictionless_pnl_eur", orc["pnl_eur"])
        impact_tax += orc.get("impact_tax_eur", 0.0)
        oracle_mwh += abs(orc.get("net_energy_mwh") or 0.0)
        if orc.get("cap_mw") is not None:
            caps.add(float(orc["cap_mw"]))

        if "components_eur" in orc:
            comp_hours += 1
            for c in COMPONENTS:
                comp_contrib[c] += orc["components_eur"].get(c, 0.0)
                comp_standalone[c] += orc.get("standalone_eur", {}).get(c, 0.0)

        team = row.get("team_result")
        if team is not None:
            team_hours += 1
            tp = float(team["pnl_eur"])
            team_pnl += tp
            if tp > 0:
                team_wins += 1
            ne = abs(float(team.get("net_energy_mwh") or 0.0))
            if ne > 1e-9:
                team_filled_hours += 1
                team_mwh += ne

    # Volatility regime breakdown by |spread| quartiles
    ordered = sorted(settled, key=lambda r: abs(float(r["spread_eur_mwh"])))
    n = len(ordered)
    regime_labels = ("Q1 calm", "Q2 low", "Q3 high", "Q4 extreme")
    vol_regimes = []
    if n >= 4:
        for qi, label in enumerate(regime_labels):
            lo = (qi * n) // 4
            hi = ((qi + 1) * n) // 4
            chunk = ordered[lo:hi]
            if not chunk:
                continue
            o_sum = sum(r["oracle_result"]["pnl_eur"] for r in chunk)
            t_rows = [r for r in chunk if r.get("team_result") is not None]
            t_sum = sum(float(r["team_result"]["pnl_eur"]) for r in t_rows) if t_rows else None
            avg_abs_sp = sum(abs(float(r["spread_eur_mwh"])) for r in chunk) / len(chunk)
            vol_regimes.append({
                "regime": label,
                "hours": len(chunk),
                "avg_abs_spread": round(avg_abs_sp, 2),
                "oracle_pnl_eur": round(o_sum, 2),
                "team_pnl_eur": round(t_sum, 2) if t_sum is not None else None,
                "capture_pct": round(100.0 * t_sum / o_sum, 1) if (t_sum is not None and o_sum > 0) else None,
            })

    # Time-of-day UTC blocks
    blocks = [
        ("00–05", range(0, 6)),
        ("06–11", range(6, 12)),
        ("12–17", range(12, 18)),
        ("18–23", range(18, 24)),
    ]
    hour_blocks = []
    for label, hrs in blocks:
        chunk = [r for r in settled if int(r["delivery_utc"][11:13]) in hrs]
        if not chunk:
            continue
        o_sum = sum(r["oracle_result"]["pnl_eur"] for r in chunk)
        t_rows = [r for r in chunk if r.get("team_result") is not None]
        t_sum = sum(float(r["team_result"]["pnl_eur"]) for r in t_rows) if t_rows else None
        hour_blocks.append({
            "block": label,
            "hours": len(chunk),
            "oracle_pnl_eur": round(o_sum, 2),
            "team_pnl_eur": round(t_sum, 2) if t_sum is not None else None,
            "capture_pct": round(100.0 * t_sum / o_sum, 1) if (t_sum is not None and o_sum > 0) else None,
        })

    components_list = []
    if comp_hours > 0:
        gross_total = sum(comp_contrib.values())
        for c in COMPONENTS:
            components_list.append({
                "component": c,
                "contribution_eur": round(comp_contrib[c], 2),
                "share_pct": round(100.0 * comp_contrib[c] / gross_total, 1) if gross_total > 0 else 0.0,
                "standalone_eur": round(comp_standalone[c], 2),
            })

    return {
        "settled_hours": len(settled),
        "cap_mw_values": sorted(caps),
        "oracle_pnl_eur": round(oracle_pnl, 2),
        "frictionless_pnl_eur": round(frictionless_pnl, 2),
        "impact_tax_eur": round(impact_tax, 2),
        "oracle_mwh": round(oracle_mwh, 1),
        "team_hours": team_hours,
        "team_pnl_eur": round(team_pnl, 2) if team_hours else None,
        "team_mwh": round(team_mwh, 1) if team_hours else None,
        "team_filled_hours": team_filled_hours if team_hours else None,
        "team_win_rate_pct": round(100.0 * team_wins / team_filled_hours, 1) if team_filled_hours else None,
        "capture_pct": round(100.0 * team_pnl / oracle_pnl, 1) if (team_hours and oracle_pnl > 0) else None,
        "gap_eur": round(oracle_pnl - team_pnl, 2) if team_hours else None,
        "components": components_list,
        "vol_regimes": vol_regimes,
        "hour_blocks": hour_blocks,
    }
