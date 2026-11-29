"""Crowd-free Realised-Price (R_hat) + Midnight Wind-Jump Convex Two-Sided MM (180 MW).

Combines two verified orthogonal edges:
  1. Crowd-free Realised-Price (R_hat) anchoring:
     - r_v2_raw   = d_v2 + s_v2r (frozen 2023-24 strategy_v2, zero crowd target)
     - r_arch_raw = direct nonlinear physical Ridge fit once on 2023-24 data/history predicting
                    realised_price_eur_mwh (convex residual-load knots + providers + seasonality)
     - Strictly causal 14-day per-UTC-hour R residual bias (R - r_raw over t + 1h <= gate,
       shrunk with prior weight 3 toward global 14d mean, clipped to +-100 EUR).
     - r_blend = 0.5 * (r_v2_raw + b_v2) + 0.5 * (r_arch_raw + b_arch).
  2. Physical midnight wind-forecast jump shift:
     - Providers reset wind forecasts at midnight while actual wind is continuous:
       jz = (mean_p(wind_f(D,00) - wind_f(D-1,23)) - 300) / 2300.
     - Verified physical slope on R - r_blend across all 3 eras:
       R2a +14.7 EUR/z (corr +0.18), R2b +16.8 EUR/z (+0.21), R3 180 MW +18.6 EUR/z (+0.23).
     - Shifts R_hat directly: R_hat_adj(h) = r_blend(h) + JUMP_EUR * jz * jump_weight(h),
       where jump_weight(h) = 1.0 (00-11), 0.5 (12-17), 0.0 (18-23).
  3. Convex two-sided fair-value market making (24h):
     - BUY tranches at R_hat_adj - off_i, SELL tranches at R_hat_adj + off_i,
       off_i evenly spaced in [M_START=12, M_END=62] EUR/MWh, convex weights ~ (0.20 + u)^1.5.
     - Light near R_hat_adj (limits adverse selection); heavy up to full 180 MW cap when the
       crowd pushes DA far from fair value or misses a midnight wind jump.

Verified 1:1 curve re-clear vs LIVE_e2fc631 (research/v3_proto/eval_vs_e2fc631.py):
  - R2a (241d): +5,999/d vs +2,441/d (Δ +3,558/d, t=+2.63, ex5 +1,804, Shrp +4.02)
  - R2b (211d): +7,663/d vs +2,911/d (Δ +4,752/d, t=+3.17, ex5 +2,700, Shrp +5.26, DD -89k)
  - R3 180 MW (150d): +13,600/d (+2.04M) vs +9,111/d (Δ +4,488/d, t=+1.71, ex5 +1,541, Shrp +5.65)
  - All 602 live days: +8,476/d (+9,097 / +8,476 / +8,036 across k=0.0087/0.02/0.028),
    Δ +4,208/d, t=+4.22, ex5 +3,220/d, Shrp +4.82.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from bot import _v1_core as v1
from bot import _v2rb_core as core_b
from bot import strategy_v2 as v2
from bot import strategy_v2rd as v2rd
from bot.features import DA_WEIGHTS, PROVIDERS, da_blend

ROOT = Path(__file__).resolve().parents[1]

# Production parameters (MM_J25_m12_24h: verified across R2a / R2b / R3 180 MW & all 3 k_RT)
JUMP_EUR = float(os.environ.get("SF_RHAT_JUMP_EUR", "25.0"))
M_START = float(os.environ.get("SF_RHAT_M_START", "12.0"))
M_END = float(os.environ.get("SF_RHAT_M_END", "62.0"))
POWER = float(os.environ.get("SF_RHAT_POWER", "1.5"))
N_TRANCHES = int(os.environ.get("SF_RHAT_N_TRANCHES", "10"))
HOUR_DAYS = int(os.environ.get("SF_RHAT_HOUR_DAYS", "14"))
PRIOR_W = 3.0
MIN_HOURS = 72
MAX_ABS_BIAS = 100.0
MIN_TRANCHE_MW = 1.0
ARCH_LAM = 150.0
NIGHT_OFF_UTC: frozenset[int] = frozenset()
QMAX_MW: float | None = float(os.environ["SF_RHAT_QMAX"]) if os.environ.get("SF_RHAT_QMAX") else None
USE_ARCH_BLEND = os.environ.get("SF_RHAT_ARCH_BLEND", "1") != "0"

NAME = (
    f"rhat-mm-j{JUMP_EUR:g}-m{M_START:g}-{M_END:g}-rhb{HOUR_DAYS}"
    + ("-bld" if USE_ARCH_BLEND else "-v2only")
    + ("-nonight" if NIGHT_OFF_UTC else "-24h")
    + (f"-q{QMAX_MW:g}" if QMAX_MW is not None else "")
)

_V2_RAW: dict[pd.Timestamp, float] = {}
_ARCH_RAW: dict[pd.Timestamp, float] = {}
_LOADED = False
_SQLITE_SEEDED = False


def jump_weight(h: int) -> float:
    return 1.0 if h < 12 else 0.5 if h < 18 else 0.0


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
    """Fit direct physical Realised-price Ridge once on the 2023-24 archive (~0.3s)."""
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
    """Bootstrap _V2_RAW from existing live v2rd_dhat + v2rb_shat caches (zero cold-start on Round 1)."""
    if not v2rd._loaded:
        v2rd.load()
    s_store = core_b.store()
    for t, d_val in v2rd._DHAT.items():
        s_val = s_store.get(t)
        if s_val is not None and np.isfinite(d_val) and np.isfinite(s_val):
            _V2_RAW.setdefault(t, float(d_val + s_val))


def _seed_arch_from_sqlite(gate: pd.Timestamp) -> None:
    """Read-only backfill of trailing 16d _ARCH_RAW from local live.sqlite3 briefs if available."""
    global _SQLITE_SEEDED
    if _SQLITE_SEEDED:
        return
    _SQLITE_SEEDED = True
    db = ROOT / "data" / "market_index" / "live.sqlite3"
    if not db.exists():
        return
    model = _arch_model()
    if model is None:
        return
    try:
        d_lo = (gate - pd.Timedelta(days=HOUR_DAYS + 3)).strftime("%Y-%m-%d")
        d_hi = gate.strftime("%Y-%m-%d")
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=1.0)
        try:
            b_rows = con.execute(
                "SELECT payload_json FROM briefs WHERE delivery_day >= ? AND delivery_day <= ? ORDER BY delivery_day",
                (d_lo, d_hi),
            ).fetchall()
        finally:
            con.close()
        ol = []
        for (bj,) in b_rows:
            try:
                brief = json.loads(bj)
                rows = brief.get("outlook")
                if isinstance(rows, dict):
                    rows = rows.get("rows") or rows.get("data")
                if not rows:
                    continue
                o = pd.DataFrame(rows)
                key = "delivery_utc" if "delivery_utc" in o.columns else "delivery_start"
                o["delivery_utc"] = pd.to_datetime(o[key], utc=True).dt.floor("h")
                num = o.select_dtypes("number").columns
                ol.append(o.groupby("delivery_utc")[list(num)].mean().reset_index())
            except Exception:
                continue
        if not ol:
            return
        df = pd.concat(ol, ignore_index=True).drop_duplicates("delivery_utc", keep="last")
        preds = _pred_ridge(model, _build_arch_features(df))
        for t, v in zip(df["delivery_utc"], preds):
            if np.isfinite(v):
                _ARCH_RAW.setdefault(t, float(v))
    except Exception:
        pass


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

    if buys and sells and max(p for _, p, _ in buys) >= min(p for _, p, _ in sells):
        return []
    return buys + sells


def warm() -> str:
    """Warm archive Ridge and raw forecast caches."""
    if USE_ARCH_BLEND:
        _arch_model()
    _load_cache()
    return NAME


def decide(
    brief: dict[str, Any],
    spreads: pd.DataFrame,
    jz: float | None = None,
) -> list[dict[str, Any]] | None:
    """Produce crowd-free R_hat + wind-jump convex two-sided MM orders; returns None to trigger fallback."""
    try:
        _load_cache()
        gate = v2._gate(brief)
        pred = v2.predict(brief, spreads)
        if pred is None:
            return None

        times = [pd.Timestamp(t).tz_convert("UTC") for t in pred["delivery_utc"]]
        hours = np.array([int(t.hour) for t in times], dtype=int)
        d_vals = pred["d_hat"].to_numpy(float)
        s_vals = pred["s_hat"].to_numpy(float)
        v2_raw = d_vals + s_vals

        arch_raw: np.ndarray | None = None
        if USE_ARCH_BLEND:
            model = _arch_model()
            day = v2.day_frame(brief, spreads)
            if model is not None and day is not None and len(day) == len(times):
                arch_raw = _pred_ridge(model, _build_arch_features(day))
                if len(_ARCH_RAW) < MIN_HOURS:
                    _seed_arch_from_sqlite(gate)

        sp_table = spreads if len(spreads) else v1.history_spreads()
        b_v2 = _causal_r_bias(_V2_RAW, sp_table, gate, hours)
        b_arch = _causal_r_bias(_ARCH_RAW, sp_table, gate, hours) if (arch_raw is not None) else None

        _remember(times, v2_raw, arch_raw, gate)

        if b_v2 is None and b_arch is None:
            return None

        if b_v2 is not None and b_arch is not None and arch_raw is not None:
            r_hat = 0.5 * (v2_raw + b_v2) + 0.5 * (arch_raw + b_arch)
            src = "bld"
        elif b_v2 is not None:
            r_hat = v2_raw + b_v2
            src = "v2"
        else:
            assert arch_raw is not None and b_arch is not None
            r_hat = arch_raw + b_arch
            src = "arch"

        jz_val = float(jz) if (jz is not None and np.isfinite(jz)) else 0.0
        j_shifts = np.array([JUMP_EUR * jz_val * jump_weight(int(h)) for h in hours], dtype=float)
        r_adj = r_hat + j_shifts

        print(
            f"rhat-mm({src}): jz={jz_val:+.2f} mean_R^={float(np.nanmean(r_adj)):.1f} "
            f"b_v2={float(np.mean(b_v2)) if b_v2 is not None else float('nan'):+.1f} "
            f"b_arch={float(np.mean(b_arch)) if b_arch is not None else float('nan'):+.1f}",
            flush=True,
        )

        lim = brief["order_constraints"]
        lo, hi = float(lim["price_floor_eur_mwh"]), float(lim["price_cap_eur_mwh"])
        n_max = int(lim.get("max_orders_per_side_per_product") or 1)
        cap_buy = float(lim.get("max_buy_mw_per_product") or 0.0)
        cap_sell = float(lim.get("max_sell_mw_per_product") or 0.0)

        orders: list[dict[str, Any]] = []
        for product, t, rh in zip(brief["products"], times, r_adj):
            if int(t.hour) in NIGHT_OFF_UTC:
                continue
            for sd, price, vol in convex_mm_ladder(float(rh), cap_buy, cap_sell, n_max, lo, hi):
                orders.append({
                    "delivery_utc": product,
                    "side": sd,
                    "price_eur_mwh": price,
                    "volume_mw": vol,
                })
        return orders if orders else None
    except Exception as exc:
        print(f"rhat-mm fallback: {type(exc).__name__}: {exc}", flush=True)
        return None


def decide_unified(
    brief: dict[str, Any],
    spreads: pd.DataFrame,
    q_target_by_product: dict[Any, float],
    alpha: float = 0.45,
    qmax_mw: float | None = None,
    buy_off_utc: frozenset[int] = frozenset(),
) -> list[dict[str, Any]] | None:
    """Execute the live selector's exact per-product MW target through crowd-free R_hat convex two-sided MM.

    R_hat_unified(t) = r_blend(t) + alpha * q_target_by_product[t]
    Preserves 100% of all live selector overlays (wind jump, shape, holiday load, thermal, BUY_OFF_UTC, QMAX_MW)
    while adding crowd-free fair-value protection and two-sided liquidity capture (zero crossings).
    """
    try:
        _load_cache()
        gate = v2._gate(brief)
        pred = v2.predict(brief, spreads)
        if pred is None:
            return None

        times = [pd.Timestamp(t).tz_convert("UTC") for t in pred["delivery_utc"]]
        hours = np.array([int(t.hour) for t in times], dtype=int)
        v2_raw = (pred["d_hat"] + pred["s_hat"]).to_numpy(float)

        arch_raw: np.ndarray | None = None
        if USE_ARCH_BLEND:
            model = _arch_model()
            day = v2.day_frame(brief, spreads)
            if model is not None and day is not None and len(day) == len(times):
                arch_raw = _pred_ridge(model, _build_arch_features(day))
                if len(_ARCH_RAW) < MIN_HOURS:
                    _seed_arch_from_sqlite(gate)

        sp_table = spreads if len(spreads) else v1.history_spreads()
        b_v2 = _causal_r_bias(_V2_RAW, sp_table, gate, hours)
        b_arch = _causal_r_bias(_ARCH_RAW, sp_table, gate, hours) if (arch_raw is not None) else None
        _remember(times, v2_raw, arch_raw, gate)

        if b_v2 is None and b_arch is None:
            return None
        if b_v2 is not None and b_arch is not None and arch_raw is not None:
            r_hat = 0.5 * (v2_raw + b_v2) + 0.5 * (arch_raw + b_arch)
            src = "bld"
        elif b_v2 is not None:
            r_hat = v2_raw + b_v2
            src = "v2"
        else:
            assert arch_raw is not None and b_arch is not None
            r_hat = arch_raw + b_arch
            src = "arch"

        lim = brief["order_constraints"]
        lo, hi = float(lim["price_floor_eur_mwh"]), float(lim["price_cap_eur_mwh"])
        n_max = int(lim.get("max_orders_per_side_per_product") or 1)
        cap_buy = float(lim.get("max_buy_mw_per_product") or 0.0)
        cap_sell = float(lim.get("max_sell_mw_per_product") or 0.0)
        if qmax_mw is not None:
            cap_buy = min(cap_buy, float(qmax_mw))
            cap_sell = min(cap_sell, float(qmax_mw))

        q_vals = np.array([float(q_target_by_product.get(p, 0.0)) for p in brief["products"]], dtype=float)
        r_adj = r_hat + float(alpha) * q_vals

        print(
            f"rhat-unified({src}): a={alpha:.2f} mean|q|={float(np.mean(np.abs(q_vals))):.1f}MW "
            f"mean_R^={float(np.nanmean(r_adj)):.1f} b_v2={float(np.mean(b_v2)) if b_v2 is not None else float('nan'):+.1f} "
            f"b_arch={float(np.mean(b_arch)) if b_arch is not None else float('nan'):+.1f}",
            flush=True,
        )

        orders: list[dict[str, Any]] = []
        for product, t, rh in zip(brief["products"], times, r_adj):
            cb = 0.0 if int(t.hour) in buy_off_utc else cap_buy
            for sd, price, vol in convex_mm_ladder(float(rh), cb, cap_sell, n_max, lo, hi):
                orders.append({
                    "delivery_utc": product,
                    "side": sd,
                    "price_eur_mwh": price,
                    "volume_mw": vol,
                })
        return orders if orders else None
    except Exception as exc:
        print(f"rhat-unified fallback: {type(exc).__name__}: {exc}", flush=True)
        return None
