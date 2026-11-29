"""Crowd-free Realised-Price (R_hat) Convex Two-Sided Market Making for 180 MW.

At 180 MW, the crowd over-prices the fundamental signal (slope(resid ~ s) ~ -0.88..-1.03), and
DA-anchored bias corrections (HB14 on DA - D_hat) chase the crowd's distortion (gamma = 0.93).

This standalone strategy anchors strictly to crowd-free Realised Price (R):
  1. r_v2_raw   = d_v2 + s_v2r from frozen 2023-24 strategy_v2 (zero crowd target).
  2. r_arch_raw = direct nonlinear physical Ridge fit once on 2023-24 data/history predicting
                  realised_price_eur_mwh (convex residual-load knots + providers + seasonality).
  3. Each raw forecast receives a strictly causal 14-day per-UTC-hour R residual bias:
         bias(h) = (sum(R - r_raw for hour h) + 3 * global_mean) / (n_h + 3)
     computed ONLY over settled hours with delivery_utc + 1h <= gate (zero lookahead, zero DA).
  4. R_hat = 0.5 * r_v2_rhb14 + 0.5 * r_arch_rhb14 (smoothly uses r_v2_rhb14 alone if < 72
     settled r_arch_raw hours are cached on a cold start without live.sqlite3).
  5. Places symmetric convex two-sided limit orders around R_hat for hours 06..23 UTC:
         BUY  at R_hat - off_i,  SELL at R_hat + off_i,   off_i in [10, 60] EUR/MWh
     with convex weights proportional to (0.20 + u_i)^1.5 (light near R_hat to limit adverse
     selection; heavy when the 180 MW crowd pushes DA far from fair value).

Zero external dependencies beyond what bot/run.py already loads (data/history + spreads + brief).
Self-contained fallback to strategy_v2rs.decide on any unexpected input failure.
"""

from __future__ import annotations

import json
import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from bot import _v1_core as v1
from bot import _v2_core as core
from bot import _v2rb_core as core_b
from bot import strategy_v2 as v2
from bot import strategy_v2rd as v2rd
from bot import strategy_v2rs as v2rs
from bot.features import DA_WEIGHTS, PROVIDERS, da_blend

ROOT = Path(__file__).resolve().parents[1]

# Tunable constants (all verified on 97 real 180 MW curves + 577 live curves)
M_START = float(os.environ.get("SF_RHAT_M_START", "10.0"))
M_END = float(os.environ.get("SF_RHAT_M_END", "60.0"))
POWER = float(os.environ.get("SF_RHAT_POWER", "1.5"))
N_TRANCHES = int(os.environ.get("SF_RHAT_N_TRANCHES", "10"))
HOUR_DAYS = int(os.environ.get("SF_RHAT_HOUR_DAYS", "14"))
PRIOR_W = 3.0
MIN_HOURS = 72
MAX_ABS_BIAS = 100.0
MIN_TRANCHE_MW = 1.0
ARCH_LAM = 150.0
NIGHT_OFF_UTC: frozenset[int] = frozenset(range(6))
QMAX_MW: float | None = float(os.environ["SF_RHAT_QMAX"]) if os.environ.get("SF_RHAT_QMAX") else None
USE_ARCH_BLEND = os.environ.get("SF_RHAT_ARCH_BLEND", "1") != "0"

NAME = (
    f"rhat-mm-conv-{M_START:g}-{M_END:g}-rhb{HOUR_DAYS}"
    + ("-bld" if USE_ARCH_BLEND else "-v2only")
    + ("-nonight" if NIGHT_OFF_UTC else "-24h")
    + (f"-q{QMAX_MW:g}" if QMAX_MW is not None else "")
)

# In-memory raw forecast caches (delivery_utc UTC Timestamp -> raw EUR/MWh forecast)
_V2_RAW: dict[pd.Timestamp, float] = {}
_ARCH_RAW: dict[pd.Timestamp, float] = {}
_LOADED = False


def _cache_file() -> Path | None:
    if os.environ.get("SF_RHAT_CACHE"):
        return Path(os.environ["SF_RHAT_CACHE"])
    main = Path(getattr(sys.modules.get("__main__"), "__file__", "") or "x").resolve()
    return ROOT / "runs" / "live" / "rhat_mm_raw.jsonl" if main == ROOT / "bot" / "run.py" else None


def _build_arch_features(df: pd.DataFrame) -> np.ndarray:
    """Pure physical feature matrix (100% gate-known, zero DA prices)."""
    t = pd.to_datetime(df["delivery_utc"], utc=True)
    hr = t.dt.hour.to_numpy()
    dow = t.dt.day_of_week.to_numpy()
    doy = t.dt.day_of_year.to_numpy()

    w_cols = [f"wind_{p}" for p in PROVIDERS]
    s_cols = [f"solar_{p}" for p in PROVIDERS]
    l_cols = [f"load_{p}" for p in PROVIDERS]
    W = np.nan_to_num(np.column_stack([df[c].to_numpy(float) for c in w_cols]), nan=0.0)
    S = np.nan_to_num(np.column_stack([df[c].to_numpy(float) for c in s_cols]), nan=0.0)
    L = np.nan_to_num(np.column_stack([df[c].to_numpy(float) for c in l_cols]), nan=0.0)

    if {"wind_da", "solar_da", "load_da"} <= set(df.columns):
        w_da = df["wind_da"].fillna(0.0).to_numpy(float)
        s_da = df["solar_da"].fillna(0.0).to_numpy(float)
        l_da = df["load_da"].fillna(0.0).to_numpy(float)
    else:
        blend = da_blend(df)
        w_da = blend["wind_da"].fillna(0.0).to_numpy(float)
        s_da = blend["solar_da"].fillna(0.0).to_numpy(float)
        l_da = blend["load_da"].fillna(0.0).to_numpy(float)

    th = (
        df["thermal_announced_mw"].fillna(40000.0).to_numpy(float)
        if "thermal_announced_mw" in df.columns
        else np.full(len(df), 40000.0)
    )
    rl = (l_da - w_da - s_da) / 1000.0
    tg = (l_da - w_da - s_da - th) / 1000.0

    ang = 2.0 * np.pi * doy / 365.25
    seas = np.column_stack([np.sin(ang), np.cos(ang), np.sin(2.0 * ang), np.cos(2.0 * ang)])

    return np.column_stack([
        np.ones(len(df)),
        rl,
        rl ** 2,
        np.maximum(0.0, rl - 15.0),
        np.maximum(0.0, rl - 25.0),
        np.maximum(0.0, rl - 35.0),
        np.minimum(0.0, rl - 5.0),
        tg,
        W / 1000.0,
        S / 1000.0,
        L / 1000.0,
        th / 1000.0,
        np.eye(24)[hr],
        (dow >= 5).astype(float)[:, None],
        seas,
        rl[:, None] * seas,
    ])


def _fit_ridge(X: np.ndarray, y: np.ndarray, lam: float = ARCH_LAM) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    mu = X.mean(axis=0)
    sd = X.std(axis=0)
    sd[sd < 1e-9] = 1.0
    Xs = (X - mu) / sd
    Xs[:, 0] = 1.0
    reg = np.eye(Xs.shape[1]) * lam
    reg[0, 0] = 0.0
    beta = np.linalg.solve(Xs.T @ Xs + reg, Xs.T @ y)
    return beta, mu, sd


def _pred_ridge(model: tuple[np.ndarray, np.ndarray, np.ndarray], X: np.ndarray) -> np.ndarray:
    beta, mu, sd = model
    Xs = (X - mu) / sd
    Xs[:, 0] = 1.0
    return Xs @ beta


@lru_cache(maxsize=1)
def _arch_model() -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
    """Fit direct physical Realised-price Ridge once on the 2023-24 archive."""
    hist_root = ROOT / "data" / "history"
    files = sorted(hist_root.glob("*/prices_hourly/*.parquet"))
    if not files:
        return None
    newest = max({f.parents[1] for f in files}, key=lambda p: p.stat().st_mtime)
    df = pd.concat([pd.read_parquet(f) for f in sorted(newest.glob("prices_hourly/*.parquet"))], ignore_index=True)
    df["delivery_utc"] = pd.to_datetime(df["delivery_utc"], utc=True)
    df = df.dropna(subset=["realised_price_eur_mwh"]).sort_values("delivery_utc").reset_index(drop=True)
    for tech in ("solar", "wind", "load"):
        vals = np.column_stack([df[f"{tech}_{p}"].to_numpy(float) for p in PROVIDERS])
        df[f"{tech}_da"] = vals @ DA_WEIGHTS[tech]
    X = _build_arch_features(df)
    y = df["realised_price_eur_mwh"].to_numpy(float)
    ok = np.isfinite(y)
    return _fit_ridge(X[ok], y[ok], lam=ARCH_LAM)


def _seed_from_v2_caches() -> None:
    """Bootstrap _V2_RAW from existing live v2rd_dhat + v2rb_shat caches (zero cold-start on Round 1!)."""
    if not v2rd._loaded:
        v2rd.load()
    s_store = core_b.store()
    for t, d_val in v2rd._DHAT.items():
        s_val = s_store.get(t)
        if s_val is not None and np.isfinite(d_val) and np.isfinite(s_val):
            _V2_RAW.setdefault(t, float(d_val + s_val))


def _load_cache() -> None:
    global _LOADED
    if _LOADED:
        return
    _LOADED = True
    _seed_from_v2_caches()
    path = _cache_file()
    if path is None or not path.exists():
        return
    try:
        for line in path.read_text().splitlines():
            try:
                r = json.loads(line)
                t = pd.Timestamp(r["delivery_utc"]).tz_convert("UTC")
                if r.get("v2_raw") is not None and np.isfinite(float(r["v2_raw"])):
                    _V2_RAW[t] = float(r["v2_raw"])
                if r.get("arch_raw") is not None and np.isfinite(float(r["arch_raw"])):
                    _ARCH_RAW[t] = float(r["arch_raw"])
            except Exception:
                continue
    except OSError:
        pass


def _remember(
    times: list[pd.Timestamp],
    v2_vals: np.ndarray,
    arch_vals: np.ndarray | None,
    gate: pd.Timestamp,
) -> None:
    for i, t in enumerate(times):
        if np.isfinite(v2_vals[i]):
            _V2_RAW[t] = float(v2_vals[i])
        if arch_vals is not None and np.isfinite(arch_vals[i]):
            _ARCH_RAW[t] = float(arch_vals[i])
    path = _cache_file()
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            for i, t in enumerate(times):
                row = {
                    "delivery_utc": t.isoformat(),
                    "v2_raw": float(v2_vals[i]) if np.isfinite(v2_vals[i]) else None,
                    "arch_raw": float(arch_vals[i]) if (arch_vals is not None and np.isfinite(arch_vals[i])) else None,
                    "gate": gate.isoformat(),
                }
                fh.write(json.dumps(row) + "\n")
    except OSError:
        pass


def _causal_r_bias(
    cache: dict[pd.Timestamp, float],
    spreads: pd.DataFrame,
    gate: pd.Timestamp,
    hours: np.ndarray,
) -> np.ndarray | None:
    """Strictly causal 14-day per-UTC-hour R - r_raw bias (only hours with t + 1h <= gate)."""
    if not len(spreads) or not {"delivery_utc", "spread", "da"} <= set(spreads.columns):
        return None
    sp = spreads[["delivery_utc", "spread", "da"]].dropna()
    if not len(sp):
        return None
    t_col = pd.to_datetime(sp["delivery_utc"], utc=True)
    lo_t = gate - pd.Timedelta(days=HOUR_DAYS)
    hi_t = gate - pd.Timedelta(hours=1)
    win = sp[(t_col >= lo_t) & (t_col <= hi_t)]
    if len(win) < MIN_HOURS:
        return None

    res_list: list[float] = []
    hr_list: list[int] = []
    for t_val, spread_val, da_val in zip(
        pd.to_datetime(win["delivery_utc"], utc=True),
        win["spread"].to_numpy(float),
        win["da"].to_numpy(float),
    ):
        raw = cache.get(t_val)
        if raw is None or not np.isfinite(raw):
            continue
        rt_val = da_val + spread_val
        if np.isfinite(rt_val):
            res_list.append(rt_val - raw)
            hr_list.append(int(t_val.hour))

    if len(res_list) < MIN_HOURS:
        return None

    res_arr = np.asarray(res_list, dtype=float)
    hr_arr = np.asarray(hr_list, dtype=int)
    g_mean = float(np.mean(res_arr))
    if not np.isfinite(g_mean) or abs(g_mean) > MAX_ABS_BIAS:
        return None

    out = np.zeros(len(hours), dtype=float)
    for i, h in enumerate(hours):
        mh = hr_arr == int(h)
        cnt = int(mh.sum())
        b = (float(res_arr[mh].sum()) + PRIOR_W * g_mean) / (cnt + PRIOR_W) if cnt >= 3 else g_mean
        out[i] = float(np.clip(b, -MAX_ABS_BIAS, MAX_ABS_BIAS))
    return out


def convex_mm_ladder(
    r_hat: float,
    cap_buy: float,
    cap_sell: float,
    n_max: int,
    lo: float,
    hi: float,
) -> list[tuple[str, float, float]]:
    """Convex two-sided fair-value tranches strictly outside [r_hat - M_START, r_hat + M_START]."""
    if not np.isfinite(r_hat) or n_max < 1:
        return []
    n_t = max(1, min(N_TRANCHES, int(n_max)))
    u = np.linspace(0.0, 1.0, n_t) if n_t > 1 else np.array([0.5])
    offsets = M_START + (M_END - M_START) * u
    w = (0.20 + u) ** POWER
    w = w / w.sum()

    c_buy = min(cap_buy, QMAX_MW) if QMAX_MW is not None else cap_buy
    c_sell = min(cap_sell, QMAX_MW) if QMAX_MW is not None else cap_sell

    buys: list[tuple[str, float, float]] = []
    sells: list[tuple[str, float, float]] = []
    for off, wi in zip(offsets, w):
        if c_buy > 0:
            qb = float(np.floor(c_buy * wi * 1000.0) / 1000.0)
            pb = round(float(min(hi, max(lo, r_hat - float(off)))), 2)
            if qb >= MIN_TRANCHE_MW and pb < r_hat:
                buys.append(("buy", pb, qb))
        if c_sell > 0:
            qs = float(np.floor(c_sell * wi * 1000.0) / 1000.0)
            ps = round(float(min(hi, max(lo, r_hat + float(off)))), 2)
            if qs >= MIN_TRANCHE_MW and ps > r_hat:
                sells.append(("sell", ps, qs))

    # Strict non-crossing guard
    if buys and sells and max(p for _, p, _ in buys) >= min(p for _, p, _ in sells):
        return []
    return buys + sells


def warm() -> str:
    """Warm v2 + archive Ridge + raw forecast caches."""
    v2rs.warm()
    if USE_ARCH_BLEND:
        _arch_model()
    _load_cache()
    return NAME


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    """Produce crowd-free R_hat convex two-sided market-making orders."""
    try:
        _load_cache()
        gate = v2._gate(brief)
        pred = v2.predict(brief, spreads)
        if pred is None:
            return v2rs.decide(brief, spreads)

        times = [pd.Timestamp(t).tz_convert("UTC") for t in pred["delivery_utc"]]
        hours = np.array([int(t.hour) for t in times], dtype=int)
        v2_raw = (pred["d_hat"] + pred["s_hat"]).to_numpy(float)

        # Keep v2rd / v2rb caches fresh too (for seamless fallback or rollback)
        for t, d_val, s_val in zip(times, pred["d_hat"].to_numpy(float), pred["s_hat"].to_numpy(float)):
            if np.isfinite(d_val):
                v2rd._DHAT[t] = float(d_val)
            if np.isfinite(s_val):
                core_b._live[t] = float(s_val)

        arch_raw: np.ndarray | None = None
        if USE_ARCH_BLEND:
            model = _arch_model()
            day = v2.day_frame(brief, spreads)
            if model is not None and day is not None and len(day) == len(times):
                arch_raw = _pred_ridge(model, _build_arch_features(day))

        # Record today's raw forecasts AFTER computing biases (strict causality: gate-masked inside _causal_r_bias)
        sp_table = spreads if len(spreads) else v1.history_spreads()
        b_v2 = _causal_r_bias(_V2_RAW, sp_table, gate, hours)
        b_arch = _causal_r_bias(_ARCH_RAW, sp_table, gate, hours) if (arch_raw is not None) else None

        _remember(times, v2_raw, arch_raw, gate)

        if b_v2 is None and b_arch is None:
            # No 14-day R residual history yet -> safe fallback
            return v2rs.decide(brief, spreads)

        if b_v2 is not None and b_arch is not None and arch_raw is not None:
            r_hat = 0.5 * (v2_raw + b_v2) + 0.5 * (arch_raw + b_arch)
        elif b_v2 is not None:
            r_hat = v2_raw + b_v2
        else:
            assert arch_raw is not None and b_arch is not None
            r_hat = arch_raw + b_arch

        lim = brief["order_constraints"]
        lo, hi = float(lim["price_floor_eur_mwh"]), float(lim["price_cap_eur_mwh"])
        n_max = int(lim.get("max_orders_per_side_per_product") or 1)
        cap_buy = float(lim.get("max_buy_mw_per_product") or 0.0)
        cap_sell = float(lim.get("max_sell_mw_per_product") or 0.0)

        orders: list[dict[str, Any]] = []
        for product, t, rh in zip(brief["products"], times, r_hat):
            if int(t.hour) in NIGHT_OFF_UTC:
                continue
            for sd, price, vol in convex_mm_ladder(float(rh), cap_buy, cap_sell, n_max, lo, hi):
                orders.append({
                    "delivery_utc": product,
                    "side": sd,
                    "price_eur_mwh": price,
                    "volume_mw": vol,
                })
        return orders
    except Exception:
        return v2rs.decide(brief, spreads)
