"""Historical Oracle Bot & Reusable Component Diagnostic Evaluator.

Provides:
1. **Oracle Bot (`decide`, `OracleBot`)**: hindsight-optimal virtual bidder on the exact historical
   DA step-curve + realised imbalance-impact physics (`bot/impact.py`, `bot/_v2_backtest.py`).
   Supports clean ablation modes so any strategy can be compared against exact ceilings:
     - `full`         : true spread + optimal curve-aware sizing (L2 ceiling)
     - `no_impact`    : frictionless ceiling (`cap_mw * |spread|`)
     - `da_only`      : DA curve impact only (no realised imbalance self-impact)
     - `sign_only`    : true sign at fixed `cap_mw` (isolates pure direction vs sizing)
     - `da_exact`     : strategy's `s_hat` with exact `DA` clearing price (isolates DA forecast error
                        in limit ladders / market making!)
     - `spread_exact` : exact `spread` passed through the strategy's own execution (`ladder` / sizing)
                        (L1: isolates signal loss vs execution loss!)
     - `vol_exact`    : strategy's `s_hat` + oracle volatility/magnitude scaling (isolates volatility
                        sizing / regime filtering value!)
     - `mm_optimal`   : two-sided market-making / liquidity-provision ladder oracle under synthetic
                        crowd flow (`crowd_mw` / `crowd_noise_mw`), testing limit-book protection &
                        contrarian capture vs taker / single-sided books!
     - `fund_solar` / `fund_wind` / `fund_load` / `fund_thermal`: single-fundamental oracle swaps
       (replace only one component of `s_hat` with the true imbalance contribution).

2. **Reusable Evaluator (`evaluate_bot`, `compare_suite`, `format_report`)**:
   Runs any bot (`module:decide` or callable) alongside the oracle suite on identical historical
   days, DA curves, and settlement physics (`clear_book` + `REALISED_K_IMBALANCE`, plus optional
   synthetic crowd flow `crowd_mw` for multi-player / market-making stress tests).
   Outputs structured per-hour & per-day metrics plus a diagnostic breakdown across:
     - **Ceiling Waterfall (L0 -> L1 -> L2)**: signal gap vs execution/sizing gap vs DA-limit gap
     - **Market Making & Execution**: fill rate, adverse selection, DA slippage, realised impact,
       limit-order edge (limit vs taker), 1-order vs 10-order ladder value, two-sided MM capture
     - **Volatility Regimes**: PnL, capture %, hit rate, and sizing across `|spread|` quartiles,
       15m intra-hour volatility quartiles, DA curve steepness (`k_da`), and hour-of-day blocks
     - **Fundamental Attribution**: marginal oracle value of solar, wind, load, and thermal signals

Usage (CLI):
  uv run python -m bot.oracle --strategy bot.strategy_v2:decide --limit-mw 180 --max-orders 10
  uv run python -m bot.oracle --strategy bot.strategy_v2:decide --limit-mw 20 --max-orders 1 --start 2024-07-01
  uv run python -m bot.oracle --strategy bot.strategy_v2:decide --limit-mw 180 --max-orders 10 --crowd-std 600
  uv run python -m bot.oracle --strategy bot.strategy_v0:decide bot.strategy_v2:decide --limit-mw 60 --max-orders 10
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bot import backtest as bk  # noqa: E402
from bot import features as ft  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot._v2_backtest import clear_book  # noqa: E402
from bot.impact import REALISED_K_IMBALANCE, impact_taker  # noqa: E402
from bot.run import clip  # noqa: E402
from sf_harness.oracle_core import (  # noqa: E402
    COMPONENTS,
    DEFAULT_LIVE_CAP_MW,
    K_TOTAL_DEFAULT,
    decompose_fundamentals,
    oracle_hour_result,
    summarize_oracle_window,
)


# ---------------------------------------------------------------------------
# Historical market context (cached in memory so repeated evals are fast)
# ---------------------------------------------------------------------------

@dataclass
class HistoricalMarket:
    """Preloaded historical market archive for fast repeatable evaluations."""

    archive: Path
    tz: str
    prices: pd.DataFrame          # from bot.backtest.load_prices
    curves: dict[pd.Timestamp, tuple[np.ndarray, np.ndarray, np.ndarray]]
    gate_df: pd.DataFrame         # indexed by delivery_utc (UTC)
    vol_15m: pd.Series            # intra-hour realised 15m price std, indexed by delivery_utc
    k_da_ref: pd.Series           # local DA curve slope (EUR/MWh per MW at 180 MW), indexed by delivery_utc
    truth_by_t: dict[pd.Timestamp, tuple[float, float, float]]  # delivery_utc -> (da, realised, spread)
    fund_spreads: pd.DataFrame    # columns: s_solar, s_wind, s_load, s_thermal, s_fund, s_resid
    days_grouped: list[tuple[str, pd.DataFrame]]

    def slice_days(self, start: str | pd.Timestamp, end: str | pd.Timestamp | None = None) -> list[tuple[str, pd.DataFrame]]:
        t0 = pd.Timestamp(start, tz="UTC") if pd.Timestamp(start).tzinfo is None else pd.Timestamp(start).tz_convert("UTC")
        t1 = None
        if end is not None:
            t1 = pd.Timestamp(end, tz="UTC") if pd.Timestamp(end).tzinfo is None else pd.Timestamp(end).tz_convert("UTC")
        out = []
        for day_str, day in self.days_grouped:
            dt = day["delivery_utc"].iloc[0]
            if dt < t0:
                continue
            if t1 is not None and dt >= t1:
                continue
            if day["realised"].isna().all():
                continue
            out.append((day_str, day))
        return out


_MARKET_CACHE: dict[Path, HistoricalMarket] = {}


def load_market(history_dir: Path | None = None) -> HistoricalMarket:
    """Load and cache the historical dataset (prices, curves, gate_frame, 15m vol, DA slopes)."""
    arch = bk.newest_archive(history_dir or bk.DEFAULT_HISTORY)
    if arch in _MARKET_CACHE:
        return _MARKET_CACHE[arch]

    tz = json.loads((arch / "manifest.json").read_text()).get("market_tz", "UTC")
    prices = bk.load_prices(arch)
    curves = load_curves(arch)
    gate_df = ft.gate_frame(arch)

    # 15-minute intra-hour realised volatility
    p15 = ft.load_category(arch, "prices_15m")
    p15["delivery_utc"] = pd.to_datetime(p15["delivery_utc"], utc=True)
    p15["hour_utc"] = p15["delivery_utc"].dt.floor("h")
    vol_15m = p15.groupby("hour_utc")["realised_price_eur_mwh"].std().rename("vol_15m")

    # Local DA curve slope (average of buy & sell 180 MW impact per MW)
    k_vals: dict[pd.Timestamp, float] = {}
    probe = np.array([180.0])
    for t, cv in curves.items():
        ib = float(impact_taker(*cv, "buy", probe)[0]) / 180.0
        is_ = -float(impact_taker(*cv, "sell", probe)[0]) / 180.0
        k_vals[t] = 0.5 * (ib + is_)
    k_da_ref = pd.Series(k_vals, name="k_da_180").sort_index()

    # Exact fundamental spread decomposition
    c = ft.SPREAD_PER_MW
    fund = pd.DataFrame(index=gate_df.index)
    fund["s_solar"] = c["solar"] * (gate_df["solar_mw"] - gate_df["solar_da"])
    fund["s_wind"] = c["wind"] * (gate_df["wind_mw"] - gate_df["wind_da"])
    fund["s_load"] = c["load"] * (gate_df["demand_mw"] - gate_df["load_da"])
    fund["s_thermal"] = c["thermal"] * (gate_df["thermal_available_mw"] - gate_df["thermal_announced_mw"])
    fund["s_fund"] = fund[["s_solar", "s_wind", "s_load", "s_thermal"]].sum(axis=1)
    fund["s_resid"] = gate_df["spread_eur_mwh"] - fund["s_fund"]

    truth_by_t = {
        r.delivery_utc: (float(r.da), float(r.realised), float(r.spread))
        for r in prices.itertuples(index=False)
        if np.isfinite(r.realised) and np.isfinite(r.da)
    }
    days_grouped = list(prices.groupby("delivery_day", sort=True))

    mkt = HistoricalMarket(
        archive=arch,
        tz=tz,
        prices=prices,
        curves=curves,
        gate_df=gate_df,
        vol_15m=vol_15m,
        k_da_ref=k_da_ref,
        truth_by_t=truth_by_t,
        fund_spreads=fund,
        days_grouped=days_grouped,
    )
    _MARKET_CACHE[arch] = mkt
    return mkt


# ---------------------------------------------------------------------------
# Crowd flow simulator (optional synthetic other-teams flow for MM testing)
# ---------------------------------------------------------------------------

def make_crowd_flow(
    hours: pd.DatetimeIndex,
    *,
    crowd_std_mw: float = 0.0,
    crowd_herd_beta: float = 0.0,
    spreads_by_t: dict[pd.Timestamp, tuple[float, float, float]] | None = None,
    seed: int = 42,
) -> dict[pd.Timestamp, float]:
    """Generate deterministic signed net MW of other teams per hour (+buy, -sell).

    - `crowd_std_mw`: Gaussian noise flow of other teams (e.g., 500 MW std at 180 MW phase).
    - `crowd_herd_beta`: MW of crowd chasing the sign of the fundamental/true spread (e.g. 600 MW).
    Zero by default (pure zero-team historical market).
    """
    if crowd_std_mw == 0.0 and crowd_herd_beta == 0.0:
        return {}
    rng = np.random.default_rng(seed)
    noise = rng.normal(0.0, crowd_std_mw, size=len(hours)) if crowd_std_mw > 0 else np.zeros(len(hours))
    out: dict[pd.Timestamp, float] = {}
    for t, eps in zip(hours, noise):
        herd = 0.0
        if crowd_herd_beta != 0.0 and spreads_by_t and t in spreads_by_t:
            s = spreads_by_t[t][2]
            herd = crowd_herd_beta * np.tanh(s / 30.0)
        out[t] = float(eps + herd)
    return out


def settle_hour(
    curve: tuple[np.ndarray, np.ndarray, np.ndarray],
    da_base: float,
    realised_base: float,
    orders: list[tuple[str, float, float]],
    *,
    crowd_mw: float = 0.0,
    k_real: float = REALISED_K_IMBALANCE,
    floor: float = -500.0,
    cap: float = 4000.0,
) -> dict[str, float]:
    """Settle one hour with exact DA step-curve re-clearing + realised imbalance impact.

    When `crowd_mw != 0`, injects an exogenous price-taker crowd order (`buy` at `cap` if >0,
    `sell` at `floor` if <0) into the DA book AND into the realised imbalance (`realised_base - k_real * (net + crowd_mw)`).
    Our orders are cleared jointly with the crowd order so limit ladders react authentically to crowd DA impact!
    """
    all_orders = list(orders)
    has_crowd = abs(crowd_mw) > 1e-9
    if has_crowd:
        c_side = "buy" if crowd_mw > 0 else "sell"
        c_px = cap if crowd_mw > 0 else floor
        all_orders.append((c_side, c_px, abs(crowd_mw)))

    if not all_orders:
        return {
            "da_base": da_base,
            "da_clear": da_base,
            "da_crowd": da_base,
            "realised_base": realised_base,
            "realised_clear": realised_base,
            "realised_crowd": realised_base,
            "net_mw": 0.0,
            "gross_fill_mw": 0.0,
            "req_buy_mw": 0.0,
            "req_sell_mw": 0.0,
            "fill_buy_mw": 0.0,
            "fill_sell_mw": 0.0,
            "da_slippage_eur": 0.0,
            "real_impact_eur": 0.0,
            "pnl_no_self_impact": 0.0,
            "pnl": 0.0,
        }

    base, p_all, fills_all = clear_book(*curve, all_orders)
    own_fills = fills_all[: len(orders)]
    crowd_fill = float(fills_all[-1]) * (1.0 if crowd_mw > 0 else -1.0) if has_crowd else 0.0

    # Counterfactual clearing with crowd only (no own orders), to isolate OUR self-impact vs crowd impact
    if has_crowd:
        _, p_crowd, _ = clear_book(*curve, [all_orders[-1]])
    else:
        p_crowd = base

    req_buy = sum(v for s, _, v in orders if s == "buy")
    req_sell = sum(v for s, _, v in orders if s == "sell")
    fill_buy = float(sum(f for (s, _, _), f in zip(orders, own_fills) if s == "buy"))
    fill_sell = float(sum(f for (s, _, _), f in zip(orders, own_fills) if s == "sell"))
    net = fill_buy - fill_sell

    da_crowd = da_base + (p_crowd - base)
    da_clear = da_base + (p_all - base)
    realised_crowd = realised_base - k_real * crowd_fill
    realised_clear = realised_base - k_real * (crowd_fill + net)

    spread_crowd = realised_crowd - da_crowd
    spread_clear = realised_clear - da_clear
    da_self_move = da_clear - da_crowd       # adverse if buy (>0) or sell (<0)
    real_self_move = realised_clear - realised_crowd  # = -k_real * net

    pnl_no_self = net * spread_crowd
    da_slippage_eur = -net * da_self_move    # <= 0 typically
    real_impact_eur = net * real_self_move   # = -k_real * net^2 <= 0
    pnl = net * spread_clear

    return {
        "da_base": da_base,
        "da_clear": da_clear,
        "da_crowd": da_crowd,
        "realised_base": realised_base,
        "realised_clear": realised_clear,
        "realised_crowd": realised_crowd,
        "net_mw": net,
        "gross_fill_mw": fill_buy + fill_sell,
        "req_buy_mw": req_buy,
        "req_sell_mw": req_sell,
        "fill_buy_mw": fill_buy,
        "fill_sell_mw": fill_sell,
        "da_slippage_eur": da_slippage_eur,
        "real_impact_eur": real_impact_eur,
        "pnl_no_self_impact": pnl_no_self,
        "pnl": pnl,
    }


# ---------------------------------------------------------------------------
# Oracle Bot (hindsight optimal bidder + component ablation modes)
# ---------------------------------------------------------------------------

def optimal_oracle_order(
    curve: tuple[np.ndarray, np.ndarray, np.ndarray],
    da_base: float,
    realised_base: float,
    cap_buy: float,
    cap_sell: float,
    lo: float,
    hi: float,
    *,
    mode: str = "full",
    crowd_mw: float = 0.0,
    k_real: float = REALISED_K_IMBALANCE,
    grid_steps: int = 91,
) -> list[tuple[str, float, float]]:
    """Compute hindsight-optimal order(s) for one hour given exact DA curve & realised price.

    Modes:
      - `full`: maximize `v * (|s_eff| - adverse_da(v) - k_real * v)` over `v in [0, cap]`
      - `da_only`: maximize `v * (|s_eff| - adverse_da(v))` (ignores realised self-impact)
      - `no_impact`: full `cap` on the sign of `s_eff` (price taker)
      - `sign_only`: full `cap` on the sign of `s_eff` (same orders as `no_impact`, scored with full impact)
    """
    # Compute effective spread after exogenous crowd (if any)
    if abs(crowd_mw) > 1e-9:
        c_side = "buy" if crowd_mw > 0 else "sell"
        c_px = hi if crowd_mw > 0 else lo
        base, p_c, _ = clear_book(*curve, [(c_side, c_px, abs(crowd_mw))])
        da_eff = da_base + (p_c - base)
        real_eff = realised_base - k_real * crowd_mw
        # Shift the curve to include crowd for marginal DA impact calculation
        p_arr, s_arr, d_arr = (np.asarray(a, float) for a in curve)
        if crowd_mw > 0:
            d_arr = d_arr + abs(crowd_mw)
        else:
            s_arr = s_arr + abs(crowd_mw)
        eff_curve = (p_arr, s_arr, d_arr)
    else:
        da_eff = da_base
        real_eff = realised_base
        eff_curve = curve

    s_eff = real_eff - da_eff
    if not np.isfinite(s_eff) or abs(s_eff) < 1e-9:
        return []

    side = "buy" if s_eff > 0 else "sell"
    sgn = 1.0 if s_eff > 0 else -1.0
    cap_mw = cap_buy if side == "buy" else cap_sell
    if cap_mw <= 0:
        return []
    px = hi if side == "buy" else lo

    if mode in ("no_impact", "sign_only"):
        return [(side, px, round(cap_mw, 3))]

    # Exact 1D optimization over volume grid on the true step curve
    grid = np.linspace(0.0, cap_mw, max(2, grid_steps))
    imp = impact_taker(*eff_curve, side, grid)
    adverse_da = sgn * imp
    k_r = k_real if mode == "full" else 0.0
    pnl_grid = grid * (abs(s_eff) - adverse_da - k_r * grid)
    best_idx = int(np.argmax(pnl_grid))
    if pnl_grid[best_idx] <= 0.0 or grid[best_idx] <= 1e-6:
        return []
    return [(side, px, round(float(grid[best_idx]), 3))]


def make_oracle_decide(
    market: HistoricalMarket,
    *,
    mode: str = "full",
    crowd_flow: dict[pd.Timestamp, float] | None = None,
    k_real: float = REALISED_K_IMBALANCE,
    grid_steps: int = 91,
) -> Callable[[dict[str, Any], pd.DataFrame], list[dict[str, Any]]]:
    """Return a `decide(brief, spreads)` function for the Historical Oracle Bot."""
    crowd = crowd_flow or {}

    def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
        lim = brief["order_constraints"]
        lo, hi = float(lim["price_floor_eur_mwh"]), float(lim["price_cap_eur_mwh"])
        cap_buy = float(lim.get("max_buy_mw_per_product") or 0.0)
        cap_sell = float(lim.get("max_sell_mw_per_product") or 0.0)
        orders: list[dict[str, Any]] = []
        for prod in brief["products"]:
            t = pd.Timestamp(prod).tz_convert("UTC")
            truth = market.truth_by_t.get(t)
            cv = market.curves.get(t)
            if truth is None or cv is None:
                continue
            da_b, real_b, _ = truth
            for side, px, vol in optimal_oracle_order(
                cv, da_b, real_b, cap_buy, cap_sell, lo, hi,
                mode=mode, crowd_mw=crowd.get(t, 0.0), k_real=k_real, grid_steps=grid_steps,
            ):
                orders.append({"delivery_utc": prod, "side": side, "price_eur_mwh": px, "volume_mw": vol})
        return orders

    decide._needs_known_spreads = False  # type: ignore[attr-defined]
    return decide


def make_mm_oracle_decide(
    market: HistoricalMarket,
    *,
    k_real: float = REALISED_K_IMBALANCE,
    crowd_slope: float = 0.0281,
    n_levels: int | None = None,
    use_true_fair: bool = True,
    fair_fn: Callable[[dict[str, Any], pd.DataFrame], pd.DataFrame | None] | None = None,
) -> Callable[[dict[str, Any], pd.DataFrame], list[dict[str, Any]]]:
    """Two-sided Market-Making / Supply-Function Oracle in a uniform-price auction.

    In a uniform-price auction, placing BUY limits below fair value `R_fair` and SELL limits above
    `R_fair` never fills both sides simultaneously; it automatically captures liquidity whenever DA
    deviates from `R_fair` (e.g., due to crowd herding or merit-order jumps).

    For a given fair realised price `R_fair` (oracle = true zero-team realised price, or strategy
    `d_hat + s_hat`), if clearing occurs at DA price `p`:
      - Buy volume at `p < R_fair` earns `(R_fair - p) - k_real * v`, optimal `v*(p) = (R_fair - p) / (2 * k_real)`
      - Sell volume at `p > R_fair` earns `(p - R_fair) - k_real * v`, optimal `v*(p) = (p - R_fair) / (2 * k_real)`
    Note: when crowd moves DA by `Δp_DA` AND moves realised by `Δp_real = -(k_real/k_da)*Δp_DA`, the
    true realised price moves EVEN FURTHER in the liquidity provider's favor (mean-reverting crowd!),
    making a two-sided ladder strictly dominate single-sided takers under crowd flow.
    """
    def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
        lim = brief["order_constraints"]
        lo, hi = float(lim["price_floor_eur_mwh"]), float(lim["price_cap_eur_mwh"])
        cap_buy = float(lim.get("max_buy_mw_per_product") or 0.0)
        cap_sell = float(lim.get("max_sell_mw_per_product") or 0.0)
        max_ord = int(lim.get("max_orders_per_side_per_product") or 1)
        m = min(max_ord, n_levels) if n_levels is not None else max_ord

        pred_map: dict[pd.Timestamp, tuple[float, float]] = {}
        if not use_true_fair and fair_fn is not None:
            pdf = fair_fn(brief, spreads)
            if pdf is not None:
                for r in pdf.itertuples(index=False):
                    pred_map[pd.Timestamp(r.delivery_utc).tz_convert("UTC")] = (float(r.s_hat), float(r.d_hat))

        orders: list[dict[str, Any]] = []
        for prod in brief["products"]:
            t = pd.Timestamp(prod).tz_convert("UTC")
            if use_true_fair:
                truth = market.truth_by_t.get(t)
                if truth is None:
                    continue
                r_fair = truth[1]  # true zero-team realised price
            else:
                pr = pred_map.get(t)
                if pr is None or not (np.isfinite(pr[0]) and np.isfinite(pr[1])):
                    continue
                r_fair = pr[1] + pr[0]

            # Build symmetric supply/demand function centered at r_fair:
            # Tranche i of m (cumulative midpoint V_i = (i - 0.5) * cap / m) fills iff
            # |R_fair - p| >= 2 * k_real * V_i  (exact marginal optimality condition)
            for side, cap_mw, sgn in (("buy", cap_buy, 1.0), ("sell", cap_sell, -1.0)):
                if cap_mw <= 0 or m <= 0:
                    continue
                vol = np.floor((cap_mw / m) * 1000.0) / 1000.0
                if vol <= 0:
                    continue
                for i in range(1, m + 1):
                    v_mid = (i - 0.5) * (cap_mw / m)
                    offset = 2.0 * k_real * v_mid
                    # buy below r_fair, sell above r_fair
                    px = r_fair - sgn * offset
                    orders.append({
                        "delivery_utc": prod,
                        "side": side,
                        "price_eur_mwh": round(float(min(hi, max(lo, px))), 2),
                        "volume_mw": float(vol),
                    })
        return orders

    decide._needs_known_spreads = not use_true_fair  # type: ignore[attr-defined]
    return decide


# ---------------------------------------------------------------------------
# Component-swap diagnostic bots (swap ONE piece of a strategy with oracle truth)
# ---------------------------------------------------------------------------

def _load_module_and_fn(spec: str) -> tuple[Any, Callable]:
    mod_name, _, fn_name = spec.partition(":")
    mod = importlib.import_module(mod_name)
    return mod, getattr(mod, fn_name or "decide")


def _extract_predictions(
    strategy_mod: Any,
    market: HistoricalMarket,
    days: list[tuple[str, pd.DataFrame]],
    limit_mw: float,
    max_orders: int,
    floor: float = -500.0,
    cap: float = 4000.0,
) -> pd.DataFrame | None:
    """If strategy module exposes `predict(brief, spreads)` returning `(delivery_utc, s_hat, d_hat)`,
    collect predictions across all days once so component ablations are instant!"""
    pred_fn = getattr(strategy_mod, "predict", None)
    if pred_fn is None:
        return None
    parts = []
    # Precompute prices arrays for fast known_spreads slicing
    p_df = market.prices
    for _, day in days:
        gate = day["gate_utc"].iloc[0]
        brief = bk.make_brief(day, market.tz, limit_mw, floor, cap, max_orders)
        ks = bk.known_spreads(p_df, gate)
        res = pred_fn(brief, ks)
        if res is not None and {"delivery_utc", "s_hat"}.issubset(res.columns):
            parts.append(res.copy())
    if not parts:
        return None
    out = pd.concat(parts, ignore_index=True)
    out["delivery_utc"] = pd.to_datetime(out["delivery_utc"], utc=True)
    return out.drop_duplicates("delivery_utc", keep="last").set_index("delivery_utc").sort_index()


def make_ablation_decide(
    strategy_mod: Any,
    preds: pd.DataFrame,
    market: HistoricalMarket,
    *,
    kind: str,
    crowd_flow: dict[pd.Timestamp, float] | None = None,
    k_real: float = REALISED_K_IMBALANCE,
) -> Callable[[dict[str, Any], pd.DataFrame], list[dict[str, Any]]]:
    """Build a diagnostic strategy that keeps `strategy_mod`'s execution/ladder (or modifies one piece)
    while swapping ONE component with oracle truth:
      - `baseline_pred`: replays `preds` through `strategy_mod.ladder` (sanity check = L0)
      - `taker_same_size`: same `s_hat` & sizing as strategy, but cap/floor taker prices (measures limit-order / MM edge!)
      - `oracle_da`: strategy `s_hat`, but TRUE `DA` price (measures DA-price forecast error cost in limit book!)
      - `oracle_spread_L1`: TRUE `spread` + strategy `d_hat` through strategy's `ladder` (L1: signal vs execution!)
      - `oracle_spread_and_da`: TRUE `spread` + TRUE `DA` through strategy's `ladder` (pure sizing/ladder gap vs L2!)
      - `oracle_sign_strat_size`: TRUE sign of `spread`, magnitude `|s_hat|` (isolates direction accuracy vs sizing!)
      - `oracle_vol_size`: strategy's `sign(s_hat)`, but oracle `|spread|` magnitude for sizing (isolates volatility/magnitude sizing!)
      - `oracle_mm_two_sided`: strategy's `d_hat + s_hat` used as fair value in a two-sided MM ladder!
      - `swap_solar` / `swap_wind` / `swap_load` / `swap_thermal`: add true single-fundamental residual to `s_hat`
        (or replace that fundamental piece with oracle truth).
    """
    ladder_fn = getattr(strategy_mod, "ladder", None)
    if ladder_fn is None and hasattr(strategy_mod, "v2") and hasattr(strategy_mod.v2, "ladder"):
        ladder_fn = strategy_mod.v2.ladder
    crowd = crowd_flow or {}

    def _default_ladder(s_hat: float, d_hat: float, cap_mw: float, n: int, lo: float, hi: float):
        if ladder_fn is not None:
            return ladder_fn(s_hat, d_hat, cap_mw, n, lo, hi)
        if not np.isfinite(s_hat) or s_hat == 0 or cap_mw <= 0:
            return []
        side = "buy" if s_hat > 0 else "sell"
        q = min(cap_mw, abs(s_hat) / (2.0 * k_real))
        px = hi if side == "buy" else lo
        return [(side, px, round(q, 3))]

    # Precompute structural per-component prediction error for fundamental swaps if needed
    def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
        lim = brief["order_constraints"]
        lo, hi = float(lim["price_floor_eur_mwh"]), float(lim["price_cap_eur_mwh"])
        cap_buy = float(lim.get("max_buy_mw_per_product") or 0.0)
        cap_sell = float(lim.get("max_sell_mw_per_product") or 0.0)
        n = int(lim.get("max_orders_per_side_per_product") or 1)
        orders: list[dict[str, Any]] = []

        for prod in brief["products"]:
            t = pd.Timestamp(prod).tz_convert("UTC")
            if t not in preds.index or t not in market.truth_by_t:
                continue
            row = preds.loc[t]
            s_hat = float(row["s_hat"])
            d_hat = float(row["d_hat"]) if "d_hat" in row and np.isfinite(row["d_hat"]) else market.truth_by_t[t][0]
            da_true, real_true, sp_true = market.truth_by_t[t]

            if kind == "baseline_pred":
                s_use, d_use = s_hat, d_hat
            elif kind == "taker_same_size":
                if not np.isfinite(s_hat) or s_hat == 0:
                    continue
                side = "buy" if s_hat > 0 else "sell"
                cap_mw = cap_buy if side == "buy" else cap_sell
                q = round(min(cap_mw, abs(s_hat) / (2.0 * k_real)), 3)
                if q > 0:
                    orders.append({"delivery_utc": prod, "side": side,
                                   "price_eur_mwh": hi if side == "buy" else lo, "volume_mw": q})
                continue
            elif kind == "oracle_da":
                s_use, d_use = s_hat, da_true
            elif kind == "oracle_spread_L1":
                s_use, d_use = sp_true, d_hat
            elif kind == "oracle_spread_and_da":
                s_use, d_use = sp_true, da_true
            elif kind == "oracle_sign_strat_size":
                s_use = (1.0 if sp_true > 0 else -1.0) * abs(s_hat) if sp_true != 0 else 0.0
                d_use = d_hat
            elif kind == "oracle_vol_size":
                # Keep strategy's predicted direction, replace sizing magnitude with true |spread|
                # (shows whether volatility/magnitude prediction helps even without better direction!)
                s_use = (1.0 if s_hat > 0 else -1.0) * abs(sp_true) if s_hat != 0 else 0.0
                d_use = d_hat
            elif kind == "oracle_mm_two_sided":
                # Two-sided MM ladder centered on strategy's fair realised price r_hat = d_hat + s_hat
                if not (np.isfinite(s_hat) and np.isfinite(d_hat)):
                    continue
                r_fair = d_hat + s_hat
                for side, cap_mw, sgn in (("buy", cap_buy, 1.0), ("sell", cap_sell, -1.0)):
                    if cap_mw <= 0 or n <= 0:
                        continue
                    vol = np.floor((cap_mw / n) * 1000.0) / 1000.0
                    if vol <= 0:
                        continue
                    for i in range(1, n + 1):
                        v_mid = (i - 0.5) * (cap_mw / n)
                        px = r_fair - sgn * (2.0 * k_real * v_mid)
                        orders.append({"delivery_utc": prod, "side": side,
                                       "price_eur_mwh": round(float(min(hi, max(lo, px))), 2),
                                       "volume_mw": float(vol)})
                continue
            elif kind.startswith("swap_"):
                tech = kind.split("_", 1)[1]
                col = f"s_{tech}"
                if t in market.fund_spreads.index and col in market.fund_spreads.columns:
                    # Add true fundamental innovation (truth - zero-mean proxy) to strategy prediction:
                    # Wait: better -> project out only the component's surprise! Since s_hat already
                    # predicts part of it, replacing the residual error `s_tech - E[s_tech]` gives exact
                    # upper bound on mastering `tech`. We approximate cleanly by adding `s_tech - mean(s_tech)`
                    # Wait: even cleaner -> precompute OLS projection of `s_hat` onto `s_tech`? No,
                    # in linear imbalance space, true spread = s_solar + s_wind + s_load + s_thermal + s_resid.
                    # Adding `s_tech_true` when we only know `s_hat` double-counts the predictable part of `tech`.
                    # Handled cleanly via `swap_fund_oracle` below; here use pure `s_tech` oracle signal!
                    s_use = float(market.fund_spreads.at[t, col])
                    d_use = d_hat
                else:
                    continue
            else:
                raise ValueError(f"Unknown ablation kind: {kind}")

            side_k = "buy" if s_use > 0 else "sell"
            cap_mw = cap_buy if side_k == "buy" else cap_sell
            for sd, price, vol in _default_ladder(s_use, d_use, cap_mw, n, lo, hi):
                orders.append({"delivery_utc": prod, "side": sd, "price_eur_mwh": price, "volume_mw": vol})
        return orders

    decide._needs_known_spreads = False  # type: ignore[attr-defined]
    return decide


# ---------------------------------------------------------------------------
# Fast evaluation engine (returns rich hourly + daily tables)
# ---------------------------------------------------------------------------

@dataclass
class EvalResult:
    name: str
    hourly: pd.DataFrame
    daily: pd.DataFrame
    errors: int = 0
    elapsed_s: float = 0.0
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def total_pnl(self) -> float:
        return float(self.daily["pnl"].sum())

    @property
    def mean_daily_pnl(self) -> float:
        return float(self.daily["pnl"].mean()) if len(self.daily) else 0.0

    @property
    def sharpe_annual(self) -> float:
        sd = float(self.daily["pnl"].std(ddof=1)) if len(self.daily) > 1 else 0.0
        return float(self.daily["pnl"].mean() / sd * np.sqrt(365.0)) if sd > 0 else 0.0

    @property
    def t_stat(self) -> float:
        n = len(self.daily)
        sd = float(self.daily["pnl"].std(ddof=1)) if n > 1 else 0.0
        return float(self.daily["pnl"].mean() / (sd / np.sqrt(n))) if sd > 0 else 0.0


def evaluate_bot(
    name: str,
    decide: Callable[[dict[str, Any], pd.DataFrame], list[dict[str, Any]]],
    market: HistoricalMarket,
    *,
    start: str | pd.Timestamp = "2023-07-01",
    end: str | pd.Timestamp | None = None,
    limit_mw: float = 180.0,
    max_orders: int = 10,
    floor: float = -500.0,
    cap: float = 4000.0,
    crowd_flow: dict[pd.Timestamp, float] | None = None,
    k_real: float = REALISED_K_IMBALANCE,
) -> EvalResult:
    """Evaluate any `decide(brief, spreads)` on historical DA curves + realised imbalance physics."""
    # Pre-index prices by gate cutoff once so known_spreads isn't recomputed linearly on every ablation
    p_df = market.prices
    t0 = time.perf_counter()
    days = market.slice_days(start, end)
    crowd = crowd_flow or {}

    # Check whether `decide` actually inspects `spreads` or is a precomputed/oracle callable
    is_fast = getattr(decide, "_needs_known_spreads", True) is False
    empty_sp = p_df.iloc[:0][["delivery_utc", "spread"]]

    hourly_rows: list[dict[str, Any]] = []
    daily_rows: list[dict[str, Any]] = []
    errors = 0

    for day_str, day in days:
        gate = day["gate_utc"].iloc[0]
        brief = bk.make_brief(day, market.tz, limit_mw, floor, cap, max_orders)
        ks = empty_sp if is_fast else bk.known_spreads(p_df, gate)
        err = ""
        try:
            raw_orders = decide(brief, ks)
            orders = clip(raw_orders, brief["order_constraints"], set(brief["products"]))
        except Exception as exc:
            err = f"{type(exc).__name__}: {exc}"
            errors += 1
            orders = []

        book: dict[pd.Timestamp, list[tuple[str, float, float]]] = {}
        for o in orders:
            book.setdefault(pd.Timestamp(o.delivery_utc).tz_convert("UTC"), []).append(
                (o.side, float(o.price_eur_mwh), float(o.volume_mw))
            )

        day_pnl = 0.0
        day_no_self = 0.0
        day_da_slip = 0.0
        day_real_imp = 0.0
        day_filled_hrs = 0
        day_req_hrs = 0
        day_net_abs = 0.0

        for r in day.itertuples(index=False):
            t = r.delivery_utc
            cv = market.curves.get(t)
            if cv is None or not np.isfinite(r.realised):
                continue
            ob = book.get(t, [])
            cmw = crowd.get(t, 0.0)
            st = settle_hour(
                cv, float(r.da), float(r.realised), ob,
                crowd_mw=cmw, k_real=k_real, floor=floor, cap=cap,
            )
            spread_mkt = st["realised_crowd"] - st["da_crowd"]
            req_tot = st["req_buy_mw"] + st["req_sell_mw"]
            two_sided = (st["req_buy_mw"] > 0) and (st["req_sell_mw"] > 0)
            filled = abs(st["net_mw"]) > 1e-9
            dir_hit = int((st["net_mw"] * spread_mkt) > 0) if filled else -1

            hourly_rows.append({
                "delivery_utc": t,
                "day": day_str,
                "hour": t.hour,
                "spread_base": float(r.spread),
                "spread_mkt": spread_mkt,
                "da_base": float(r.da),
                "da_clear": st["da_clear"],
                "realised_clear": st["realised_clear"],
                "crowd_mw": cmw,
                "n_orders": len(ob),
                "two_sided": two_sided,
                "req_mw": req_tot,
                "net_mw": st["net_mw"],
                "abs_fill_mw": abs(st["net_mw"]),
                "filled": filled,
                "dir_hit": dir_hit,
                "pnl_no_self": st["pnl_no_self_impact"],
                "da_slippage_eur": st["da_slippage_eur"],
                "real_impact_eur": st["real_impact_eur"],
                "pnl": st["pnl"],
            })
            day_pnl += st["pnl"]
            day_no_self += st["pnl_no_self_impact"]
            day_da_slip += st["da_slippage_eur"]
            day_real_imp += st["real_impact_eur"]
            day_filled_hrs += int(filled)
            day_req_hrs += int(req_tot > 0)
            day_net_abs += abs(st["net_mw"])

        daily_rows.append({
            "day": day_str,
            "pnl": day_pnl,
            "pnl_no_self": day_no_self,
            "da_slippage_eur": day_da_slip,
            "real_impact_eur": day_real_imp,
            "filled_hours": day_filled_hrs,
            "requested_hours": day_req_hrs,
            "filled_mwh": day_net_abs,
            "n_orders": len(orders),
            "error": err,
        })

    hourly = pd.DataFrame(hourly_rows)
    if len(hourly):
        hourly["vol_15m"] = market.vol_15m.reindex(hourly["delivery_utc"]).to_numpy()
        hourly["k_da_180"] = market.k_da_ref.reindex(hourly["delivery_utc"]).to_numpy()
    daily = pd.DataFrame(daily_rows)
    return EvalResult(name=name, hourly=hourly, daily=daily, errors=errors, elapsed_s=time.perf_counter() - t0)


# ---------------------------------------------------------------------------
# Diagnostic breakdowns: Waterfall, Market Making, Volatility, Fundamentals
# ---------------------------------------------------------------------------

def paired_t(a: pd.Series, b: pd.Series) -> tuple[float, float]:
    """Paired daily mean difference (a - b) and t-stat."""
    diff = (a.to_numpy(float) - b.to_numpy(float))
    if len(diff) < 2:
        return float(np.mean(diff)) if len(diff) else 0.0, 0.0
    sd = float(np.std(diff, ddof=1))
    mean = float(np.mean(diff))
    t = mean / (sd / np.sqrt(len(diff))) if sd > 0 else 0.0
    return mean, t


def market_making_diagnostics(bot_res: EvalResult, oracle_res: EvalResult, limit_mw: float) -> dict[str, float]:
    """Execution, fill quality, adverse selection, impact and limit-book metrics."""
    h = bot_res.hourly
    ho = oracle_res.hourly
    if h.empty:
        return {}
    req_mask = h["req_mw"] > 0
    fill_mask = h["filled"]
    unfill_mask = req_mask & (~fill_mask)

    # Signed requested direction on single-sided hours to inspect unfilled opportunity cost vs saved loss
    filled_h = h[fill_mask]
    hit_rate = float((filled_h["dir_hit"] == 1).mean()) if len(filled_h) else 0.0
    fill_rate_hrs = float(fill_mask.sum() / req_mask.sum()) if req_mask.sum() else 0.0
    fill_rate_mw = float(h["abs_fill_mw"].sum() / h["req_mw"].sum()) if h["req_mw"].sum() > 0 else 0.0

    # Adverse selection check: compare |spread_mkt| & sign hit on filled vs requested hours
    pnl_per_mwh = float(h["pnl"].sum() / h["abs_fill_mw"].sum()) if h["abs_fill_mw"].sum() > 0 else 0.0
    gross_per_mwh = float(h["pnl_no_self"].sum() / h["abs_fill_mw"].sum()) if h["abs_fill_mw"].sum() > 0 else 0.0
    da_slip_per_mwh = float(h["da_slippage_eur"].sum() / h["abs_fill_mw"].sum()) if h["abs_fill_mw"].sum() > 0 else 0.0
    real_imp_per_mwh = float(h["real_impact_eur"].sum() / h["abs_fill_mw"].sum()) if h["abs_fill_mw"].sum() > 0 else 0.0

    # Conditional PnL on wins vs losses (asymmetry / tail risk)
    wins = filled_h[filled_h["pnl"] > 0]["pnl"]
    losses = filled_h[filled_h["pnl"] < 0]["pnl"]
    avg_win = float(wins.mean()) if len(wins) else 0.0
    avg_loss = float(losses.mean()) if len(losses) else 0.0

    oracle_pnl = float(ho["pnl"].sum())
    capture = float(h["pnl"].sum() / oracle_pnl) if oracle_pnl > 0 else 0.0

    return {
        "total_pnl": float(h["pnl"].sum()),
        "daily_pnl": bot_res.mean_daily_pnl,
        "oracle_capture_pct": 100.0 * capture,
        "sharpe_d": bot_res.sharpe_annual,
        "t_stat": bot_res.t_stat,
        "req_hours_pct": 100.0 * float(req_mask.mean()),
        "fill_rate_hrs_pct": 100.0 * fill_rate_hrs,
        "fill_rate_mw_pct": 100.0 * fill_rate_mw,
        "two_sided_hrs_pct": 100.0 * float(h["two_sided"].mean()),
        "mean_fill_mw": float(filled_h["abs_fill_mw"].mean()) if len(filled_h) else 0.0,
        "cap_util_pct": 100.0 * (float(filled_h["abs_fill_mw"].mean()) / limit_mw) if len(filled_h) and limit_mw > 0 else 0.0,
        "hit_rate_pct": 100.0 * hit_rate,
        "gross_eur_mwh": gross_per_mwh,
        "da_slip_eur_mwh": da_slip_per_mwh,
        "real_imp_eur_mwh": real_imp_per_mwh,
        "net_eur_mwh": pnl_per_mwh,
        "da_slip_total_eur": float(h["da_slippage_eur"].sum()),
        "real_imp_total_eur": float(h["real_impact_eur"].sum()),
        "avg_win_eur_h": avg_win,
        "avg_loss_eur_h": avg_loss,
        "unfilled_hrs": int(unfill_mask.sum()),
    }


def regime_breakdown(
    bot_res: EvalResult,
    oracle_res: EvalResult,
    *,
    by: str = "abs_spread_q",
) -> pd.DataFrame:
    """Compare bot vs oracle across volatility / liquidity / hour-of-day regimes."""
    hb = bot_res.hourly.copy()
    ho = oracle_res.hourly[["delivery_utc", "pnl", "abs_fill_mw"]].rename(
        columns={"pnl": "oracle_pnl", "abs_fill_mw": "oracle_mw"}
    )
    m = hb.merge(ho, on="delivery_utc", how="inner")
    if m.empty:
        return pd.DataFrame()

    if by == "abs_spread_q":
        m["bucket"] = pd.qcut(m["spread_mkt"].abs(), q=4, labels=["Q1_calm", "Q2_low", "Q3_high", "Q4_extreme"])
    elif by == "vol_15m_q":
        m["bucket"] = pd.qcut(m["vol_15m"].fillna(m["vol_15m"].median()), q=4,
                              labels=["Q1_low15m", "Q2_med15m", "Q3_hi15m", "Q4_spike15m"])
    elif by == "k_da_q":
        m["bucket"] = pd.qcut(m["k_da_180"].rank(method="first"), q=4,
                              labels=["Q1_liquid", "Q2_norm", "Q3_thin", "Q4_steep"])
    elif by == "hour_block":
        bins = [-1, 5, 11, 17, 23]
        labels = ["00-05_night", "06-11_morn", "12-17_solar", "18-23_eve"]
        m["bucket"] = pd.cut(m["hour"], bins=bins, labels=labels)
    elif by == "crowd_abs_q" and m["crowd_mw"].abs().max() > 0:
        m["bucket"] = pd.qcut(m["crowd_mw"].abs(), q=4, labels=["Q1_quiet", "Q2_mod", "Q3_busy", "Q4_herd"])
    else:
        return pd.DataFrame()

    rows = []
    for grp, g in m.groupby("bucket", observed=False):
        n_hrs = len(g)
        bot_pnl = float(g["pnl"].sum())
        orc_pnl = float(g["oracle_pnl"].sum())
        req = g["req_mw"] > 0
        filled = g["filled"]
        hit = float((g.loc[filled, "dir_hit"] == 1).mean()) if filled.any() else 0.0
        rows.append({
            "regime": str(grp),
            "hours": n_hrs,
            "avg_|sp|": round(float(g["spread_mkt"].abs().mean()), 1),
            "bot_pnl": round(bot_pnl),
            "oracle_pnl": round(orc_pnl),
            "capture%": round(100.0 * bot_pnl / orc_pnl, 1) if orc_pnl > 0 else 0.0,
            "gap_eur": round(orc_pnl - bot_pnl),
            "fill%": round(100.0 * float(filled.sum() / req.sum()), 1) if req.sum() else 0.0,
            "avg_mw": round(float(g.loc[filled, "abs_fill_mw"].mean()), 1) if filled.any() else 0.0,
            "orc_mw": round(float(g["oracle_mw"].mean()), 1),
            "hit%": round(100.0 * hit, 1),
            "slip/MWh": round(float((g["da_slippage_eur"] + g["real_impact_eur"]).sum() / g["abs_fill_mw"].sum()), 2)
            if g["abs_fill_mw"].sum() > 0 else 0.0,
        })
    return pd.DataFrame(rows)


def fundamental_attribution(
    market: HistoricalMarket,
    bot_res: EvalResult,
    preds: pd.DataFrame | None,
    *,
    start: str | pd.Timestamp,
    end: str | pd.Timestamp | None,
    limit_mw: float,
    max_orders: int,
    crowd_flow: dict[pd.Timestamp, float] | None,
    k_real: float,
) -> pd.DataFrame:
    """Measure how much each fundamental (solar, wind, load, thermal, residual) contributes to
    the oracle ceiling and how well the bot's `s_hat` correlates with each."""
    h = bot_res.hourly.set_index("delivery_utc")
    f = market.fund_spreads.reindex(h.index)
    rows = []
    for name, col in [
        ("solar", "s_solar"),
        ("wind", "s_wind"),
        ("load", "s_load"),
        ("thermal", "s_thermal"),
        ("residual", "s_resid"),
    ]:
        s_true = f[col]
        # Pure single-component oracle (optimal sizing on `s_true` alone, settled on true spread)
        corr_net = float(h["net_mw"].corr(s_true)) if h["net_mw"].std() > 0 else 0.0
        corr_shat = float(preds["s_hat"].reindex(h.index).corr(s_true)) if preds is not None else float("nan")
        # Value of perfect single component traded alone via simple v* = clip(|s_c|/(2k), cap)
        sgn = np.sign(s_true.to_numpy(float))
        q = np.clip(np.abs(s_true.to_numpy(float)) / (2.0 * k_real), 0.0, limit_mw)
        # Approximate standalone PnL against true spread (exact realised impact, mean DA impact 0.0086)
        sp = h["spread_mkt"].to_numpy(float)
        est_pnl = float(np.sum((sgn * q) * (sp - (0.0086 + k_real) * (sgn * q))))
        rows.append({
            "component": name,
            "mean_eur": round(float(s_true.mean()), 2),
            "std_eur": round(float(s_true.std()), 2),
            "corr_with_spread": round(float(s_true.corr(h["spread_mkt"])), 3),
            "corr_bot_s_hat": round(corr_shat, 3) if np.isfinite(corr_shat) else None,
            "corr_bot_net_mw": round(corr_net, 3),
            "standalone_oracle_pnl": round(est_pnl),
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Full diagnostic suite: Bot vs Oracle + Waterfall + MM + Volatility
# ---------------------------------------------------------------------------

def run_diagnostic_suite(
    strategy_spec: str,
    market: HistoricalMarket,
    *,
    start: str | pd.Timestamp = "2023-07-01",
    end: str | pd.Timestamp | None = None,
    limit_mw: float = 180.0,
    max_orders: int = 10,
    crowd_std_mw: float = 0.0,
    crowd_herd_beta: float = 0.0,
    k_real: float = REALISED_K_IMBALANCE,
    include_ablations: bool = True,
) -> dict[str, Any]:
    """Run a complete reusable evaluation of `strategy_spec` vs the Historical Oracle Bot."""
    days = market.slice_days(start, end)
    all_hours = pd.DatetimeIndex(pd.concat([d["delivery_utc"] for _, d in days]))
    crowd_flow = make_crowd_flow(
        all_hours,
        crowd_std_mw=crowd_std_mw,
        crowd_herd_beta=crowd_herd_beta,
        spreads_by_t=market.truth_by_t,
    )

    mod, decide_fn = _load_module_and_fn(strategy_spec)
    kw = dict(start=start, end=end, limit_mw=limit_mw, max_orders=max_orders,
              crowd_flow=crowd_flow, k_real=k_real)

    # 1. Core runs: if strategy exposes `predict`, extract predictions ONCE and replay for L0 & all ablations
    #    (avoids refitting the strategy twice — cuts runtime in half while keeping exact L0 parity!)
    preds = _extract_predictions(mod, market, days, limit_mw, max_orders) if include_ablations else None
    if preds is not None and getattr(mod, "ladder", None) is not None:
        # Exact replay of strategy's own predict() + ladder() without refitting a second time
        bot_res = evaluate_bot(
            strategy_spec,
            make_ablation_decide(mod, preds, market, kind="baseline_pred", crowd_flow=crowd_flow, k_real=k_real),
            market,
            **kw,
        )
    else:
        bot_res = evaluate_bot(strategy_spec, decide_fn, market, **kw)
    oracle_full = evaluate_bot("oracle:full (L2)", make_oracle_decide(market, mode="full", crowd_flow=crowd_flow, k_real=k_real), market, **kw)
    oracle_sign = evaluate_bot("oracle:sign_cap", make_oracle_decide(market, mode="sign_only", crowd_flow=crowd_flow, k_real=k_real), market, **kw)
    oracle_mm = evaluate_bot("oracle:mm_2sided", make_mm_oracle_decide(market, k_real=k_real, use_true_fair=True), market, **kw)

    # Frictionless ceiling (zero self-impact) from oracle_full hourly
    # Exact no_impact = sum(cap * |spread_mkt|)
    no_imp_daily = oracle_full.hourly.assign(ni=limit_mw * oracle_full.hourly["spread_mkt"].abs()).groupby("day")["ni"].sum()

    # 2. Component ablations (when strategy exposes `predict(brief, spreads)`)
    ablations: dict[str, EvalResult] = {}
    if preds is not None:
        ablation_specs = [
            ("L0_taker_same_size", "taker_same_size"),
            ("L0_2sided_MM_book", "oracle_mm_two_sided"),
            ("swap:oracle_DA_price", "oracle_da"),
            ("swap:oracle_vol_sizing", "oracle_vol_size"),
            ("swap:oracle_sign_only", "oracle_sign_strat_size"),
            ("L1:oracle_spread+strat_DA", "oracle_spread_L1"),
            ("L1+:oracle_spread+oracle_DA", "oracle_spread_and_da"),
        ]
        for label, kind in ablation_specs:
            ab_dec = make_ablation_decide(mod, preds, market, kind=kind, crowd_flow=crowd_flow, k_real=k_real)
            ablations[label] = evaluate_bot(label, ab_dec, market, **kw)

    # 3. Diagnostics
    mm_bot = market_making_diagnostics(bot_res, oracle_full, limit_mw)
    mm_oracle = market_making_diagnostics(oracle_full, oracle_full, limit_mw)
    mm_oracle_2s = market_making_diagnostics(oracle_mm, oracle_full, limit_mw)

    regimes = {
        "abs_spread": regime_breakdown(bot_res, oracle_full, by="abs_spread_q"),
        "vol_15m": regime_breakdown(bot_res, oracle_full, by="vol_15m_q"),
        "da_steepness": regime_breakdown(bot_res, oracle_full, by="k_da_q"),
        "hour_block": regime_breakdown(bot_res, oracle_full, by="hour_block"),
    }
    if crowd_std_mw > 0 or crowd_herd_beta != 0:
        regimes["crowd_flow"] = regime_breakdown(bot_res, oracle_full, by="crowd_abs_q")

    fund_tbl = fundamental_attribution(
        market, bot_res, preds, start=start, end=end,
        limit_mw=limit_mw, max_orders=max_orders, crowd_flow=crowd_flow, k_real=k_real,
    )

    return {
        "meta": {
            "strategy": strategy_spec,
            "start": str(start),
            "end": str(end) if end else str(days[-1][0]),
            "n_days": len(days),
            "limit_mw": limit_mw,
            "max_orders": max_orders,
            "crowd_std_mw": crowd_std_mw,
            "crowd_herd_beta": crowd_herd_beta,
            "k_real": k_real,
        },
        "bot": bot_res,
        "oracle_full": oracle_full,
        "oracle_sign": oracle_sign,
        "oracle_mm": oracle_mm,
        "no_impact_total": float(no_imp_daily.sum()),
        "no_impact_daily": float(no_imp_daily.mean()),
        "ablations": ablations,
        "mm_bot": mm_bot,
        "mm_oracle": mm_oracle,
        "mm_oracle_2s": mm_oracle_2s,
        "regimes": regimes,
        "fundamentals": fund_tbl,
        "preds": preds,
    }


def format_report(suite: dict[str, Any]) -> str:
    """Format the full diagnostic suite into a crisp, readable terminal/markdown report."""
    meta = suite["meta"]
    bot: EvalResult = suite["bot"]
    orc: EvalResult = suite["oracle_full"]
    orc_sign: EvalResult = suite["oracle_sign"]
    orc_mm: EvalResult = suite["oracle_mm"]
    abl: dict[str, EvalResult] = suite["ablations"]

    lines: list[str] = []
    crowd_note = (
        f", crowd_std={meta['crowd_std_mw']:g}MW, herd={meta['crowd_herd_beta']:g}MW"
        if (meta["crowd_std_mw"] or meta["crowd_herd_beta"]) else ", zero-team"
    )
    lines.append("=" * 98)
    lines.append(
        f"ORACLE DIAGNOSTIC REPORT | {meta['strategy']} | {meta['n_days']}d ({meta['start']}..{meta['end']}) "
        f"| {meta['limit_mw']:g} MW, {meta['max_orders']} ord/side{crowd_note}"
    )
    lines.append("=" * 98)

    # 1. Waterfall table
    lines.append("\n1) CEILING WATERFALL (L0 -> Component Swaps -> L1 -> L2 Oracle)")
    ceiling = orc.mean_daily_pnl
    rows = []

    def _add_row(label: str, res: EvalResult):
        d_mean, t_val = paired_t(res.daily["pnl"], bot.daily["pnl"])
        cap_pct = 100.0 * res.mean_daily_pnl / ceiling if ceiling > 0 else 0.0
        rows.append({
            "variant": label,
            "total_EUR": f"{res.total_pnl:>11,.0f}",
            "EUR/day": f"{res.mean_daily_pnl:>9,.0f}",
            "d_vs_L0/d": f"{d_mean:>+9,.0f}",
            "t_vs_L0": f"{t_val:>+6.2f}",
            "sharpe": f"{res.sharpe_annual:>5.2f}",
            "cap%": f"{cap_pct:>5.1f}%",
            "fill%": f"{100*res.hourly['filled'].sum()/max(1, (res.hourly['req_mw']>0).sum()):>5.1f}%",
        })

    _add_row("L0  current bot", bot)
    for k, v in abl.items():
        _add_row(f"    {k}", v)
    _add_row("L2  oracle:mm_2sided", orc_mm)
    _add_row("L2  oracle:sign_cap", orc_sign)
    _add_row("L2  oracle:full (opt MW)", orc)
    lines.append(pd.DataFrame(rows).to_string(index=False))
    lines.append(
        f"  Frictionless ceiling (no DA/realised impact): {suite['no_impact_total']:,.0f} EUR "
        f"({suite['no_impact_daily']:,.0f}/day) -> irreducible impact tax = "
        f"{suite['no_impact_daily'] - orc.mean_daily_pnl:,.0f}/day "
        f"({100*(1 - orc.mean_daily_pnl / max(1e-9, suite['no_impact_daily'])):.1f}%)"
    )

    # Key diagnostic deltas if ablations exist
    if abl:
        l0 = bot.mean_daily_pnl
        l1 = abl["L1:oracle_spread+strat_DA"].mean_daily_pnl
        l1_da = abl["L1+:oracle_spread+oracle_DA"].mean_daily_pnl
        l2 = orc.mean_daily_pnl
        taker = abl["L0_taker_same_size"].mean_daily_pnl
        mm2 = abl["L0_2sided_MM_book"].mean_daily_pnl
        da_swap = abl["swap:oracle_DA_price"].mean_daily_pnl
        vol_swap = abl["swap:oracle_vol_sizing"].mean_daily_pnl
        sign_swap = abl["swap:oracle_sign_only"].mean_daily_pnl
        lines.append("\n  DIAGNOSTIC DECOMPOSITION (EUR/day):")
        lines.append(f"    • Signal gap (L1 - L0)             : {l1 - l0:+9,.0f}/d  (perfect spread through bot's book)")
        lines.append(f"    • DA-price forecast cost at L0     : {da_swap - l0:+9,.0f}/d  (bot s_hat + TRUE DA price)")
        lines.append(f"    • DA-price forecast cost at L1     : {l1_da - l1:+9,.0f}/d  (true spread + TRUE DA vs bot DA)")
        lines.append(f"    • Book/sizing gap (L2 - L1+)       : {l2 - l1_da:+9,.0f}/d  (curve-optimal MW vs bot ladder)")
        lines.append(f"    • Current limit-ladder vs taker    : {l0 - taker:+9,.0f}/d  (positive = limit ladder beats taker)")
        lines.append(f"    • Two-sided MM book vs current     : {mm2 - l0:+9,.0f}/d  (same fair price, 2-sided MM ladder)")
        lines.append(f"    • Pure direction gap (oracle sign) : {sign_swap - l0:+9,.0f}/d  (true sign + bot |s_hat| sizing)")
        lines.append(f"    • Pure volatility/size gap         : {vol_swap - l0:+9,.0f}/d  (bot sign + true |spread| sizing)")

    # 2. Market-Making & Execution Comparison
    lines.append("\n2) MARKET MAKING & EXECUTION METRICS (Bot vs Oracles)")
    mm_rows = []
    for lbl, d in [
        ("current bot", suite["mm_bot"]),
        ("oracle:mm_2sided", suite["mm_oracle_2s"]),
        ("oracle:full", suite["mm_oracle"]),
    ]:
        mm_rows.append({
            "bot": lbl,
            "EUR/d": f"{d['daily_pnl']:>8,.0f}",
            "cap%": f"{d['oracle_capture_pct']:>5.1f}%",
            "reqH%": f"{d['req_hours_pct']:>5.1f}%",
            "fillH%": f"{d['fill_rate_hrs_pct']:>5.1f}%",
            "fillMW%": f"{d['fill_rate_mw_pct']:>5.1f}%",
            "avgMW": f"{d['mean_fill_mw']:>5.1f}",
            "hit%": f"{d['hit_rate_pct']:>5.1f}%",
            "gross/MWh": f"{d['gross_eur_mwh']:>+7.2f}",
            "DA_slp": f"{d['da_slip_eur_mwh']:>+6.2f}",
            "real_imp": f"{d['real_imp_eur_mwh']:>+6.2f}",
            "net/MWh": f"{d['net_eur_mwh']:>+7.2f}",
        })
    lines.append(pd.DataFrame(mm_rows).to_string(index=False))

    # 3. Volatility & Liquidity Regimes
    lines.append("\n3) VOLATILITY, LIQUIDITY & TIME-OF-DAY REGIMES")
    for title, key in [
        ("A. By Realised |Spread| Quartile (Spread Volatility)", "abs_spread"),
        ("B. By 15m Intra-Hour Realised Volatility Quartile", "vol_15m"),
        ("C. By DA Curve Steepness k_DA Quartile (Orderbook Liquidity)", "da_steepness"),
        ("D. By UTC Hour-of-Day Block", "hour_block"),
        ("E. By Exogenous Crowd Flow Quartile", "crowd_flow"),
    ]:
        df = suite["regimes"].get(key)
        if df is not None and len(df):
            lines.append(f"\n  {title}:")
            lines.append("  " + df.to_string(index=False).replace("\n", "\n  "))

    # 4. Fundamental Attribution
    lines.append("\n4) FUNDAMENTAL SIGNAL ATTRIBUTION (Where the Spread Comes From)")
    lines.append(suite["fundamentals"].to_string(index=False))
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Live VM SQLite Oracle Evaluator (works directly on /srv/hackathon/apps/market-index/data/live.sqlite3)
# ---------------------------------------------------------------------------

DEFAULT_VM_MARKET_DB = Path("/srv/hackathon/apps/market-index/data/live.sqlite3")


def evaluate_live_db(
    db_path: Path | str = DEFAULT_VM_MARKET_DB,
    *,
    start: str | None = None,
    end: str | None = None,
    k_eff: float = K_TOTAL_DEFAULT,
) -> dict[str, Any]:
    """Run the Oracle ceiling & component decomposition across ALL settled live rounds in SQLite.

    Reads the exact per-day `order_constraints` from `briefs`, hourly market prices from `hourly`,
    and `outlook`, `realised_fundamentals`, `own_results` from `releases.payload_json`.
    """
    from datetime import date, timedelta
    from sf_harness.market_index import connect, latest_market, latest_oracle_context, latest_own_results

    p = Path(db_path).expanduser().resolve()
    if not p.exists():
        raise FileNotFoundError(f"Live market DB not found at {p}")

    with connect(p) as db:
        db.execute("BEGIN")
        game_row = db.execute("SELECT game_id, history_revision FROM games LIMIT 1").fetchone()
        if game_row is None:
            raise ValueError(f"No games found in {p}")
        game_id = str(game_row["game_id"])
        bounds_row = db.execute(
            "SELECT MIN(delivery_day), MAX(delivery_day) FROM releases"
            " WHERE game_id = ? AND available = 1 AND voided_by IS NULL AND source_round_id IS NOT NULL",
            (game_id,),
        ).fetchone()
        if not bounds_row or not bounds_row[0]:
            return {"meta": {"game_id": game_id, "settled_hours": 0}, "rows": [], "summary": {"settled_hours": 0}}
        d0 = date.fromisoformat(start) if start else date.fromisoformat(bounds_row[0])
        d1 = date.fromisoformat(end) if end else (date.fromisoformat(bounds_row[1]) + timedelta(days=1))

        mkt_rows = latest_market(db, game_id, d0, d1)
        own = latest_own_results(db, game_id, d0, d1)
        ctx = latest_oracle_context(db, game_id, d0, d1)

    enriched: list[dict[str, Any]] = []
    hourly_records: list[dict[str, Any]] = []
    for row in mkt_rows:
        ts = row["delivery_utc"]
        spread = row["spread_eur_mwh"] if row["realised_available"] else None
        entry: dict[str, Any] = {
            "delivery_utc": ts,
            "day_ahead_price_eur_mwh": row["day_ahead_price_eur_mwh"],
            "realised_price_eur_mwh": row["realised_price_eur_mwh"] if row["realised_available"] else None,
            "spread_eur_mwh": spread,
            "day_ahead_volume_mw": row["day_ahead_volume_mw"],
        }
        if ts in own:
            entry["team_result"] = own[ts]
        if spread is not None:
            cap_buy, cap_sell = ctx["caps_by_day"].get(ts[:10], (DEFAULT_LIVE_CAP_MW, DEFAULT_LIVE_CAP_MW))
            fund = decompose_fundamentals(spread, ctx["outlook"].get(ts), ctx["realised"].get(ts))
            orc = oracle_hour_result(spread, cap_buy_mw=cap_buy, cap_sell_mw=cap_sell, k_eff=k_eff, fundamentals=fund)
            if orc is not None:
                entry["oracle_result"] = orc
                team = own.get(ts) or {}
                rec = {
                    "delivery_utc": ts,
                    "day": ts[:10],
                    "hour": int(ts[11:13]),
                    "cap_mw": orc["cap_mw"],
                    "spread": float(spread),
                    "oracle_pnl": orc["pnl_eur"],
                    "oracle_mw": orc["net_energy_mwh"],
                    "frictionless_pnl": orc["frictionless_pnl_eur"],
                    "team_pnl": team.get("pnl_eur"),
                    "team_mw": team.get("net_energy_mwh"),
                }
                if fund:
                    for c in COMPONENTS:
                        rec[f"s_{c}"] = fund[c]
                hourly_records.append(rec)
        enriched.append(entry)

    summary = summarize_oracle_window(enriched)
    hdf = pd.DataFrame(hourly_records)
    # Extra live team vs fundamental correlations
    fund_corr: dict[str, dict[str, float | None]] = {}
    if len(hdf) and "s_wind" in hdf.columns:
        valid_team = hdf["team_mw"].notna()
        for c in COMPONENTS:
            col = f"s_{c}"
            s_c = hdf[col]
            fund_corr[c] = {
                "std_eur": round(float(s_c.std()), 2) if len(s_c) > 1 else 0.0,
                "corr_spread": round(float(s_c.corr(hdf["spread"])), 3) if s_c.std() > 0 else 0.0,
                "corr_team_mw": round(float(s_c[valid_team].corr(hdf.loc[valid_team, "team_mw"])), 3)
                if valid_team.sum() > 2 and s_c[valid_team].std() > 0 and hdf.loc[valid_team, "team_mw"].std() > 0
                else None,
            }

    return {
        "meta": {
            "source": "live",
            "db_path": str(p),
            "game_id": game_id,
            "start": d0.isoformat(),
            "end": (d1 - timedelta(days=1)).isoformat(),
            "settled_hours": summary.get("settled_hours", 0),
        },
        "rows": enriched,
        "hourly": hdf,
        "summary": summary,
        "fund_corr": fund_corr,
    }


def format_live_report(live_eval: dict[str, Any]) -> str:
    """Format the live market Oracle vs Team diagnostic report."""
    meta = live_eval["meta"]
    s = live_eval["summary"]
    fc = live_eval.get("fund_corr", {})
    lines: list[str] = []
    lines.append("=" * 98)
    lines.append(
        f"LIVE ORACLE BASELINE REPORT | game={meta['game_id'][:12]}… | {meta['start']}..{meta['end']} "
        f"| {s.get('settled_hours', 0)} settled hours | cap={s.get('cap_mw_values', [])} MW"
    )
    lines.append("=" * 98)
    if not s.get("settled_hours"):
        lines.append("No settled live hours yet.")
        return "\n".join(lines)

    lines.append("\n1) LIVE SUMMARY (Our Live Bot vs Oracle Ceiling)")
    lines.append(f"  • Oracle ceiling (with impact) : {s['oracle_pnl_eur']:>12,.2f} EUR  ({s['oracle_mwh']:,.1f} MWh)")
    lines.append(f"  • Frictionless ceiling         : {s['frictionless_pnl_eur']:>12,.2f} EUR  (impact tax {s['impact_tax_eur']:,.2f} EUR)")
    if s.get("team_pnl_eur") is not None:
        lines.append(
            f"  • Our live team (own_results)  : {s['team_pnl_eur']:>12,.2f} EUR  "
            f"({s['capture_pct']:.1f}% of Oracle | gap {s['gap_eur']:,.2f} EUR)"
        )
        lines.append(
            f"  • Live execution               : {s['team_filled_hours']}/{s['team_hours']} filled hours, "
            f"{s['team_mwh']:,.1f} MWh, win rate {s.get('team_win_rate_pct') or 0:.1f}%"
        )

    if s.get("components"):
        lines.append("\n2) FUNDAMENTAL COMPONENT CEILINGS (Max Earnable Per Signal Source)")
        comp_rows = []
        for row in s["components"]:
            c = row["component"]
            info = fc.get(c, {})
            comp_rows.append({
                "component": c,
                "share%": f"{row['share_pct']:>5.1f}%",
                "contrib_EUR": f"{row['contribution_eur']:>+11,.0f}",
                "standalone_EUR": f"{row['standalone_eur']:>+11,.0f}",
                "std_EUR/MWh": f"{info.get('std_eur', 0.0):>6.2f}",
                "corr_spread": f"{info.get('corr_spread', 0.0):>+6.3f}",
                "corr_team_mw": f"{info['corr_team_mw']:>+6.3f}" if info.get("corr_team_mw") is not None else "   n/a",
            })
        lines.append(pd.DataFrame(comp_rows).to_string(index=False))

    if s.get("vol_regimes"):
        lines.append("\n3) VOLATILITY REGIMES (By |Spread| Quartile)")
        lines.append(pd.DataFrame(s["vol_regimes"]).to_string(index=False))

    if s.get("hour_blocks"):
        lines.append("\n4) UTC HOUR-OF-DAY BLOCKS")
        lines.append(pd.DataFrame(s["hour_blocks"]).to_string(index=False))

    lines.append("")
    return "\n".join(lines)


def export_dashboard_bot_json(res: EvalResult, path: Path, name: str | None = None) -> None:
    """Export any EvalResult to the Strategy Lab MarketBots JSON schema for direct upload."""
    hours = [
        {
            "delivery_utc": pd.Timestamp(r.delivery_utc).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ"),
            "pnl_eur": round(float(r.pnl), 2),
            "net_energy_mwh": round(float(r.net_mw), 3),
        }
        for r in res.hourly.itertuples(index=False)
    ]
    payload = {"name": name or res.name, "hours": hours}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# Module-level `decide` so `bot.oracle:decide` works directly in `bot/_v2_backtest.py`!
# ---------------------------------------------------------------------------

_DEFAULT_ORACLE_DECIDE: Callable | None = None


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    """Plug-in `decide` compatible with `bot/_v2_backtest.py --strategy bot.oracle:decide`."""
    global _DEFAULT_ORACLE_DECIDE
    if _DEFAULT_ORACLE_DECIDE is None:
        _DEFAULT_ORACLE_DECIDE = make_oracle_decide(load_market(), mode="full")
    return _DEFAULT_ORACLE_DECIDE(brief, spreads)


def main() -> None:
    ap = argparse.ArgumentParser(description="Historical & Live Oracle Bot + Component Diagnostic Evaluator")
    ap.add_argument("--source", choices=("historical", "live", "all"), default="historical",
                    help="Evaluate on historical archive, live VM SQLite DB, or both ('all')")
    ap.add_argument("--market-db", type=Path, default=DEFAULT_VM_MARKET_DB,
                    help="Path to live market-index SQLite DB (default: VM live.sqlite3)")
    ap.add_argument("--strategy", nargs="+", default=["bot.strategy_v2:decide"],
                    help="One or more strategy specs (module:fn) for historical evaluation")
    ap.add_argument("--limit-mw", type=float, default=180.0, help="Max MW per hour per side (20, 60, 180)")
    ap.add_argument("--max-orders", type=int, default=10, help="Max orders per side per product (1 or 10)")
    ap.add_argument("--start", default=None, help="Start date YYYY-MM-DD (UTC); default 2023-07-01 for historical, earliest for live")
    ap.add_argument("--end", default=None, help="Optional exclusive end date YYYY-MM-DD (UTC)")
    ap.add_argument("--crowd-std", type=float, default=0.0, help="Synthetic Gaussian crowd flow std (MW)")
    ap.add_argument("--crowd-herd", type=float, default=0.0, help="Synthetic herding crowd flow scale (MW)")
    ap.add_argument("--no-ablations", action="store_true", help="Skip component-swap ablations (faster)")
    ap.add_argument("--json-out", type=Path, default=None, help="Optional path to save summary metrics JSON")
    ap.add_argument("--export-bot-json", type=Path, default=None,
                    help="Export evaluated strategy's hourly PnL JSON compatible with Strategy Lab upload")
    args = ap.parse_args()

    out_payload: dict[str, Any] = {}

    if args.source in ("live", "all"):
        live_eval = evaluate_live_db(args.market_db, start=args.start, end=args.end)
        print(format_live_report(live_eval))
        out_payload["live"] = {
            "meta": live_eval["meta"],
            "summary": live_eval["summary"],
            "fund_corr": live_eval["fund_corr"],
        }

    if args.source in ("historical", "all"):
        t0 = time.time()
        mkt = load_market()
        print(f"Loaded historical archive {mkt.archive.name[:12]}… ({len(mkt.prices)} hours) in {time.time()-t0:.1f}s")
        hist_start = args.start or "2023-07-01"
        hist_summaries = []
        for spec in args.strategy:
            suite = run_diagnostic_suite(
                spec,
                mkt,
                start=hist_start,
                end=args.end,
                limit_mw=args.limit_mw,
                max_orders=args.max_orders,
                crowd_std_mw=args.crowd_std,
                crowd_herd_beta=args.crowd_herd,
                include_ablations=not args.no_ablations,
            )
            print(format_report(suite))
            if args.export_bot_json:
                export_dashboard_bot_json(suite["bot"], args.export_bot_json, name=spec)
                print(f"Exported Strategy Lab bot JSON to {args.export_bot_json}")
            hist_summaries.append({
                "meta": suite["meta"],
                "mm_bot": suite["mm_bot"],
                "mm_oracle": suite["mm_oracle"],
                "mm_oracle_2s": suite["mm_oracle_2s"],
                "ablations": {
                    k: {"total_pnl": v.total_pnl, "daily_pnl": v.mean_daily_pnl, "sharpe": v.sharpe_annual}
                    for k, v in suite["ablations"].items()
                },
            })
        out_payload["historical"] = hist_summaries

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(out_payload, indent=2), encoding="utf-8")
        print(f"Saved JSON summary to {args.json_out}")


if __name__ == "__main__":
    main()
