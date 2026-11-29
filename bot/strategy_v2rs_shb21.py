"""Live strategy candidate: v2rs + SHB21 (per-UTC-hour 21-day causal spread − Ŝ residual bias).

Rollback: set SHAT_HOUR_BIAS_DAYS = 0 (or SHAT_HOUR_BIAS_K = 0.0) for bit-for-bit parity with v2rs-b0.05.

v2's fallback is v1, and v1's last resort calls bot.strategy.decide, which is this function. The guard sends that
re-entry to v0 instead of recursing back into v2rs.
"""

from datetime import datetime, timezone
import importlib
import json
from pathlib import Path
import sys
from typing import Any

import numpy as np
import pandas as pd

from bot import fuel_live, strategy_v0, strategy_v2rb, strategy_v2rd, strategy_v2rs, thermal_merit, wind_level

# The running process imported strategy_v2rs before H13 existed; reload it once so the hot-reloaded selector gets it.
# Safe between rounds: v2rs only holds constants and captures v2.ladder, which decide() always restores.
if not hasattr(strategy_v2rs, "WEAK_S"):
    strategy_v2rs = importlib.reload(strategy_v2rs)
# HB14 (research/sf_r8_hf): price each product off its own UTC hour's 14-day mean DA − D̂ instead of one global bias.
# Live re-clear 60 MW 222 d +2.35k EUR/day (t 3.9), history +40 (t 0.28); 35 later days proxy +1.47k (t 1.05).
# Same in-place reload as above (v2rd reloads its D̂ cache from runs/live/v2rd_dhat.jsonl). Rollback: 0.
HOUR_BIAS_DAYS = 14
if not hasattr(strategy_v2rd, "HOUR_DAYS"):
    strategy_v2rd = importlib.reload(strategy_v2rd)
strategy_v2rd.HOUR_DAYS = HOUR_BIAS_DAYS

FUEL_LIMITS = False
WIND_LEVEL = False
THERMAL_MERIT = True
# No orders for delivery hours 00-05 UTC, at any cap. On live 60 MW data to sim 02-10 the block lost in 5 of 7
# months (full book - night off: about -2k EUR/day, t -2.2..-2.4) and the loss scales with the cap; the 550-day
# history without a crowd says the opposite. Details: research/sf180_search/REPORT.md. Rollback: frozenset().
NIGHT_OFF_UTC = frozenset(range(6))
# Upper bound on q per product, applied under the game cap. At 180 MW the R2 re-clear (253 days, 07-31..04-25)
# gives the full-cap book +0.6k EUR/day over 60 MW (t 0.18), ex-top-5 −596k, and −10k EUR/day vs −1.3k if the
# crowd doubles; worst day about −400k vs −130k. Details: research/deep_audit/r2verify_R2V3.md. Rollback: None.
QMAX_MW: float | None = None
# Conviction sizing: q = min(cap, SIZE_BETA·|Ŝ|/(2·K_REAL)) instead of |Ŝ|/(2·K_REAL); prices and tranche split as v2rs.
# 2026-11-29: 0.10 -> 0.05 after the first 10 settled 180 MW days (logged -23.7k EUR/day, corr(S_hat, spread) -0.47;
# proxy beta 0.05 vs 0.10 +5.3k/day t 1.46). research/sf_r6_180/out_180_n10_1123_1202.txt. Rollback: 0.10.
SIZE_BETA: float | None = 0.05
# Saturday UTC weak buys keep the same book sizes and use zero extra offset. Rollback: False.
SATURDAY_WEAK_BUY_NO_EXTRA = True

# SHB21 (research/r3_180_triage/REPORT.md): per-UTC-hour 21-day causal mean(spread − Ŝ_base) residual bias on Ŝ.
# Full live 782 d (2025-01-01..2027-02-21, K_self=0.02): +368 EUR/day (t +2.47, ex-top-5 +191k, MaxDD -172k -> -148k);
# fresh R3 180 MW 91 d: +1,773 EUR/day (t +2.42, ex-top-5 +79.6k, 4/0 months +, midday -103k -> +26k). Rollback: 0.
SHAT_HOUR_BIAS_DAYS = 21
SHAT_HOUR_BIAS_K = 0.50
SHAT_HOUR_BIAS_CLIP = 30.0  # EUR/MWh max raw per-hour bias before scaling by K
SHAT_HOUR_BIAS_MIN = 5

# A selector hot-reload can precede loading its dependencies from the new checkout.
_sat_weak_buy_supported = (hasattr(strategy_v2rs, "aggressive_offset")
                          and hasattr(strategy_v2rs.v2, "ladder_for_product"))
# The old process can reload this selector while its imported modules await restart.
_wind_active = WIND_LEVEL and hasattr(strategy_v2rb, "wind_level") and strategy_v2rb.K != 0.0
_thermal_active = THERMAL_MERIT and hasattr(strategy_v2rb, "thermal_merit") and strategy_v2rb.K != 0.0
_shb_active = SHAT_HOUR_BIAS_DAYS > 0 and SHAT_HOUR_BIAS_K != 0.0
# -kguard: strategy_v2rb honours SF_V2RB_K=0 as a kill switch again (85af36f, research/drift_fix/parity.py),
# so a round logged under this name had a working brake on the drift shift and the solar term.
# Derived from the flags themselves, so a log row can never claim an overlay the book did not get.
NAME = (("v2rs-fuel-trailing" if FUEL_LIMITS else "v2rs") + "-kguard"
        + ("" if strategy_v2rb.SOLAR else "-nosolar")
        + ("-wind-level" if _wind_active else "")
        + ("-thermal-nuc" if _thermal_active else "")
        + (f"-h{strategy_v2rs.WEAK_S:g}" if strategy_v2rs.WEAK_S > 0 else "")
        + ("-nonight" if NIGHT_OFF_UTC else "")
        + (f"-q{QMAX_MW:g}" if QMAX_MW is not None else "")
        + (f"-b{SIZE_BETA:g}" if SIZE_BETA is not None else "")
        + (f"-hb{strategy_v2rd.HOUR_DAYS:g}" if strategy_v2rd.HOUR_DAYS > 0 else "")
        + ("-sat-weak-buy0" if SATURDAY_WEAK_BUY_NO_EXTRA and _sat_weak_buy_supported else "")
        + (f"-shb{SHAT_HOUR_BIAS_DAYS:g}" if _shb_active else ""))
_active = False


# Only the single market writer publishes forecast telemetry.
_runner = getattr(sys.modules.get("__main__"), "__file__", None)
_live_writer = bool(_runner and Path(_runner).resolve() == Path(__file__).with_name("run.py").resolve())


def _record_day_ahead_forecast(brief: dict[str, Any], spreads: pd.DataFrame) -> None:
    if not _live_writer:
        return
    try:
        from bot.nuclear_forecast_shadow import enqueue

        enqueue(brief, spreads)
    except Exception as error:
        print(f"nuclear price forecast queue: {type(error).__name__}", flush=True)


SHAT_LOG = Path(__file__).resolve().parent.parent / "runs" / "live" / "shat_final.jsonl"
SHAT_BASE_LOG = Path(__file__).resolve().parent.parent / "runs" / "live" / "shat_hb21_base.jsonl"
_SHAT_BASE: dict[pd.Timestamp, float] = {}
_shat_base_loaded = False


def _load_shat_base() -> None:
    """Seed _SHAT_BASE on live startup/hot-reload from historical unadjusted shat_final rows + shat_hb21_base."""
    global _shat_base_loaded
    _shat_base_loaded = True
    if not _live_writer:
        return
    # 1. Bootstrap from pre-SHB rows in shat_final.jsonl so hot-reload starts immediately warm (no 5-day cold start).
    if SHAT_LOG.exists():
        try:
            for line in SHAT_LOG.read_text().splitlines():
                try:
                    r = json.loads(line)
                    if "-shb" in str(r.get("strategy") or "") or not r.get("aligned", True):
                        continue
                    for p, s in zip(r.get("products") or [], r.get("s_hat") or []):
                        fv = float(s)
                        if np.isfinite(fv):
                            _SHAT_BASE[pd.Timestamp(p).tz_convert("UTC")] = fv
                except Exception:
                    continue
        except OSError:
            pass
    # 2. Overlay dedicated base-Ŝ log written by SHB rounds (keeps base Ŝ clean of feedback across restarts).
    if SHAT_BASE_LOG.exists():
        try:
            for line in SHAT_BASE_LOG.read_text().splitlines():
                try:
                    r = json.loads(line)
                    for p, s in zip(r.get("products") or [], r.get("s_hat_base") or []):
                        fv = float(s)
                        if np.isfinite(fv):
                            _SHAT_BASE[pd.Timestamp(p).tz_convert("UTC")] = fv
                except Exception:
                    continue
        except OSError:
            pass


def _remember_shat_base(brief: dict[str, Any], base_calls: list[tuple[pd.Timestamp, float]], gate: pd.Timestamp) -> None:
    """Update in-memory _SHAT_BASE and append to SHAT_BASE_LOG in the live writer."""
    if not base_calls:
        return
    for t, s in base_calls:
        if np.isfinite(s):
            _SHAT_BASE[t] = float(s)
    keep_after = gate - pd.Timedelta(days=max(SHAT_HOUR_BIAS_DAYS, 21) + 5)
    for k in [k for k in _SHAT_BASE if k < keep_after]:
        del _SHAT_BASE[k]
    if not _live_writer:
        return
    try:
        row = {"utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "day": str(brief.get("delivery_day")),
               "gate": gate.isoformat(), "products": [t.isoformat() for t, _ in base_calls],
               "s_hat_base": [round(s, 4) for _, s in base_calls]}
        with SHAT_BASE_LOG.open("a") as fh:
            fh.write(json.dumps(row) + "\n")
    except Exception:
        pass


def _shat_hour_shifts(spreads: pd.DataFrame, gate: pd.Timestamp) -> dict[int, float]:
    """Strictly causal {UTC hour: K * clip(mean(spread − Ŝ_base))} over delivery_end <= gate in last DAYS."""
    if not _shb_active or spreads is None or len(spreads) == 0 or "spread" not in spreads.columns:
        return {}
    if not _shat_base_loaded:
        _load_shat_base()
    if not _SHAT_BASE:
        return {}
    try:
        s = spreads[["delivery_utc", "spread"]].dropna()
        t = pd.to_datetime(s["delivery_utc"], utc=True)
        win = pd.Timedelta(days=SHAT_HOUR_BIAS_DAYS)
        keep = (t + pd.Timedelta(hours=1) <= gate) & (t + pd.Timedelta(hours=1) > gate - win)
        s = s[keep.to_numpy()].assign(t=t[keep]).drop_duplicates("t", keep="last")
        if len(s) == 0:
            return {}
        res = s["spread"].astype(float) - s["t"].map(_SHAT_BASE)
        s = s.assign(res=res).dropna(subset=["res"])
        if len(s) == 0:
            return {}
        g = s.groupby(s["t"].dt.hour)["res"].agg(["mean", "size"])
        out: dict[int, float] = {}
        for h, m, n in zip(g.index, g["mean"], g["size"]):
            if int(n) >= SHAT_HOUR_BIAS_MIN and np.isfinite(m):
                raw = float(np.clip(float(m), -SHAT_HOUR_BIAS_CLIP, SHAT_HOUR_BIAS_CLIP)) if SHAT_HOUR_BIAS_CLIP > 0 else float(m)
                out[int(h)] = SHAT_HOUR_BIAS_K * raw
        return out
    except Exception:
        return {}


def _log_traded_shat(brief: dict[str, Any], calls: list[tuple[float, float, float]]) -> None:
    """Append the cap and the Ŝ/D̂ each product's ladder was actually built from (research/sf_r6_180 check kit)."""
    if not _live_writer:
        return
    try:
        lim = brief.get("order_constraints") or {}
        products = [str(p) for p in brief.get("products") or []]
        row = {"utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "day": str(brief.get("delivery_day")),
               "round": str(brief.get("round_id") or brief.get("id") or ""), "strategy": NAME,
               "cap_buy": lim.get("max_buy_mw_per_product"), "cap_sell": lim.get("max_sell_mw_per_product"),
               "n_per_side": lim.get("max_orders_per_side_per_product"),
               "aligned": len(calls) == len(products), "products": products,
               "s_hat": [round(c[0], 4) for c in calls], "d_hat": [round(c[1], 4) for c in calls]}
        with SHAT_LOG.open("a") as fh:
            fh.write(json.dumps(row) + "\n")
    except Exception as error:
        print(f"shat log: {type(error).__name__}", flush=True)


def drop_hours(orders: list[dict[str, Any]], hours_utc: frozenset[int]) -> list[dict[str, Any]]:
    """Orders without the products whose delivery starts in one of the given UTC hours."""
    if not hours_utc:
        return orders
    return [o for o in orders if pd.Timestamp(o["delivery_utc"]).tz_convert("UTC").hour not in hours_utc]


def beta_ladder(s_hat, d_hat, cap_mw, n, lo, hi, fallback):
    """strategy_v2rs.ladder with q scaled by SIZE_BETA; any case v2rs does not ladder goes to fallback unchanged."""
    rs = strategy_v2rs
    if n < 2 or rs.OFF == 0 or rs.FRAC <= 0 or rs.v2.BETA != 1.0:
        return fallback(s_hat, d_hat, cap_mw, n, lo, hi)
    if not (np.isfinite(s_hat) and np.isfinite(d_hat)) or s_hat == 0 or cap_mw <= 0:
        return []
    q = min(cap_mw, SIZE_BETA * abs(s_hat) / (2 * rs.v2.K_REAL))
    na = min(n, max(1, round(n * rs.FRAC)))
    if _sat_weak_buy_supported:
        off = rs.aggressive_offset(s_hat)
    else:
        off = rs.WEAK_OFF if abs(s_hat) < rs.WEAK_S else rs.OFF
    out = rs._tranches(s_hat, d_hat, q * rs.FRAC, na, lo, hi, off)
    if na < n and rs.FRAC < 1:
        out += rs._tranches(s_hat, d_hat, q * (1 - rs.FRAC), n - na, lo, hi, 0.0)
    return out


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    global _active
    if _active:
        return strategy_v0.decide(brief, spreads)
    _active = True
    try:
        kw: dict[str, bool] = {}
        if _wind_active:
            kw["wind"] = True
        if _thermal_active:
            kw["thermal"] = True
        calls: list[tuple[float, float, float]] = []
        base_calls: list[tuple[pd.Timestamp, float]] = []
        products = [pd.Timestamp(p).tz_convert("UTC") for p in brief.get("products") or []]
        lim = brief.get("order_constraints") or {}
        try:
            gate = strategy_v2rs.v2._gate(brief)
        except Exception:
            gate = None
        hour_shifts = _shat_hour_shifts(spreads, gate) if gate is not None else {}
        base_ladder = strategy_v2rs.ladder

        def recording_ladder(s_hat, d_hat, cap_mw, n, lo, hi):
            s_raw = float(s_hat)
            s_use = s_raw
            try:
                if len(calls) >= len(products) and products:  # a fallback re-run starts a fresh pass
                    calls.clear()
                    base_calls.clear()
                prod_ts = None
                if hasattr(strategy_v2rs.v2, "ladder_delivery"):
                    cur = strategy_v2rs.v2.ladder_delivery.get()
                    if cur is not None:
                        prod_ts = pd.Timestamp(cur).tz_convert("UTC")
                if prod_ts is None and len(calls) < len(products):
                    prod_ts = products[len(calls)]
                if prod_ts is not None:
                    base_calls.append((prod_ts, s_raw))
                    shift = hour_shifts.get(prod_ts.hour, 0.0)
                    if shift != 0.0 and np.isfinite(s_raw):
                        s_use = s_raw + shift
                        if (s_use > 0) != (s_raw > 0):
                            side_cap = lim.get("max_buy_mw_per_product" if s_use > 0 else "max_sell_mw_per_product")
                            if side_cap is not None:
                                cap_mw = float(side_cap)
            except Exception:
                s_use = s_raw
            if QMAX_MW is not None:
                cap_mw = min(cap_mw, QMAX_MW)
            try:
                calls.append((float(s_use), float(d_hat), float(cap_mw)))
            except Exception:
                pass
            if SIZE_BETA is not None:
                return beta_ladder(s_use, d_hat, cap_mw, n, lo, hi, base_ladder)
            return base_ladder(s_use, d_hat, cap_mw, n, lo, hi)

        strategy_v2rs.ladder = recording_ladder
        old_sat_weak_buy = False
        if _sat_weak_buy_supported:
            old_sat_weak_buy = strategy_v2rs.SATURDAY_WEAK_BUY_NO_EXTRA
            strategy_v2rs.SATURDAY_WEAK_BUY_NO_EXTRA = SATURDAY_WEAK_BUY_NO_EXTRA
        try:
            orders = drop_hours(strategy_v2rs.decide(brief, spreads, **kw), NIGHT_OFF_UTC)
        finally:
            strategy_v2rs.ladder = base_ladder
            if _sat_weak_buy_supported:
                strategy_v2rs.SATURDAY_WEAK_BUY_NO_EXTRA = old_sat_weak_buy
        if gate is not None and _shb_active:
            _remember_shat_base(brief, base_calls, gate)
        _log_traded_shat(brief, calls)
        _record_day_ahead_forecast(brief, spreads)
        return orders
    finally:
        _active = False


def warm() -> str:
    """Warm the active strategy's caches (called by run.warm_model). Returns its name for the log."""
    strategy_v2rs.warm()
    if FUEL_LIMITS:
        fuel_live.warm()
    if _wind_active:
        wind_level.warm()
    if _thermal_active:
        thermal_merit.warm()
    if _shb_active and not _shat_base_loaded:
        _load_shat_base()
    return NAME
