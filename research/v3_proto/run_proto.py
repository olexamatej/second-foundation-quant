#!/usr/bin/env python3
"""Clean-slate Strategy v3 prototype & REAL live-curve re-clear backtest (60 MW + 180 MW stress).

Strictly gate-causal: for delivery day D (gate = D-1 12:00 UTC), every feature, rolling bias,
and training target uses ONLY settled hours with delivery_end <= gate.
Re-clears every candidate book on the ACTUAL released live DA curves (391 days, 2025-07-31..2026-08-25)
using exact uniform-price clearing + realised self-impact k_RT in {0.0087, 0.02, 0.028}.
"""

from __future__ import annotations

import json
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

ROOT = Path("/home/padak/second-foundation-quant")
sys.path.insert(0, str(ROOT))

from bot import _v1_core as v1
from bot import _v2_core as v2core

DB = ROOT / "data/market_index/live.sqlite3"
CURVES_DIR = ROOT / "data/orders_decode/curves"

DA_WEIGHTS = {
    "solar": np.array([0.366, 0.069, 0.377, 0.188]),
    "wind": np.array([0.664, 0.212, 0.054, 0.070]),
    "load": np.array([0.25, 0.25, 0.25, 0.25]),
}
SPREAD_PER_MW = {"solar": -0.0195, "wind": -0.0191, "load": 0.0211, "thermal": -0.0100}
PROVIDERS = ("forecaster_1", "forecaster_2", "forecaster_3", "forecaster_4")


def load_live_df() -> pd.DataFrame:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = con.execute(
        """
        SELECT r.delivery_day, r.payload_json
        FROM releases r
        INNER JOIN (
            SELECT delivery_day, MAX(id) AS max_id
            FROM releases WHERE complete=1 AND voided_by IS NULL
            GROUP BY delivery_day
        ) m ON r.id = m.max_id
        ORDER BY r.delivery_day
        """
    ).fetchall()
    con.close()

    recs = []
    for day, pj in rows:
        p = json.loads(pj)
        mkt = {pd.Timestamp(r["delivery_start"]).tz_convert("UTC"): r for r in (p.get("market") or [])}
        out = {pd.Timestamp(r.get("delivery_utc") or r["delivery_start"]).tz_convert("UTC"): r for r in (p.get("outlook") or [])}
        fun = {pd.Timestamp(r["delivery_start"]).tz_convert("UTC"): r for r in (p.get("realised_fundamentals") or [])}
        own = {pd.Timestamp(r["delivery_start"]).tz_convert("UTC"): r for r in (p.get("own_results") or [])}
        for t in sorted(mkt):
            m, o, f, w = mkt[t], out.get(t, {}), fun.get(t, {}), own.get(t, {})
            rec = {
                "delivery_utc": t, "day": day, "hour": t.hour, "dow": t.day_of_week,
                "da": m.get("day_ahead_price_eur_mwh"),
                "rt": m.get("settlement_price_eur_mwh"),
                "spread": m.get("spread_eur_mwh"),
                "solar_mw": f.get("solar_mw"), "wind_mw": f.get("wind_mw"),
                "demand_mw": f.get("demand_mw"), "thermal_available_mw": f.get("thermal_available_mw"),
                "thermal_announced_mw": o.get("thermal_announced_mw"),
                "solar_installed_mw": o.get("solar_installed_mw"),
                "wind_installed_mw": o.get("wind_installed_mw"),
                "own_mw": w.get("net_energy_mwh"),
                "own_pnl": w.get("pnl_eur"),
            }
            for tech in ("solar", "wind", "load"):
                for prov in PROVIDERS:
                    rec[f"{tech}_{prov}"] = o.get(f"{tech}_{prov}")
                vals = [rec[f"{tech}_{prov}"] for prov in PROVIDERS]
                rec[f"{tech}_da"] = float(np.dot(DA_WEIGHTS[tech], vals)) if all(v is not None for v in vals) else np.nan
            recs.append(rec)
    df = pd.DataFrame(recs).sort_values("delivery_utc", ignore_index=True)
    df["e_solar"] = (df["solar_mw"] - df["solar_da"]) / 1000.0
    df["e_wind"] = (df["wind_mw"] - df["wind_da"]) / 1000.0
    df["e_load"] = (df["demand_mw"] - df["load_da"]) / 1000.0
    df["e_thermal"] = (df["thermal_available_mw"] - df["thermal_announced_mw"]) / 1000.0
    df["fund_spread"] = (
        -19.5 * df["e_solar"] - 19.1 * df["e_wind"] + 21.1 * df["e_load"] - 10.0 * df["e_thermal"]
    )
    df["resid"] = df["spread"] - df["fund_spread"]
    return df


def compute_frozen_v2_preds(df: pd.DataFrame) -> pd.DataFrame:
    """Compute frozen 2023-24 v2 (no-extras) directly from archive prices_hourly (10x faster than gate_frame!)."""
    t0 = time.monotonic()
    arch_dir = max({f.parents[1] for f in (ROOT / "data/history").glob("*/prices_hourly/*.parquet")}, key=lambda p: p.stat().st_mtime)
    g = pd.concat([pd.read_parquet(f) for f in sorted(arch_dir.glob("prices_hourly/*.parquet"))], ignore_index=True)
    g["delivery_utc"] = pd.to_datetime(g["delivery_utc"], utc=True)
    g = g.sort_values("delivery_utc").dropna(subset=["realised_price_eur_mwh", "day_ahead_price_eur_mwh"]).reset_index(drop=True)
    days_h = g["delivery_utc"].dt.floor("D")
    rec_h = v1.recent_spreads(pd.DataFrame({"delivery_utc": g["delivery_utc"], "spread": g["spread_eur_mwh"]}), days_h)
    g = v2core.with_da_view(g.merge(rec_h, on="delivery_utc", how="left"))
    F_tr = v1.features(g, v1.providers(g.columns))
    I_tr = v2core.imbalance_features(g, False)
    E_tr = np.column_stack([(g[a] - g[b]).to_numpy() / 1000.0 for a, b in v2core.TARGETS.values()])
    ok = np.isfinite(I_tr.to_numpy()).all(1) & np.isfinite(E_tr).all(1) & np.isfinite(F_tr.to_numpy()).all(1)
    I_a, E_a, F_a = I_tr.to_numpy()[ok], E_tr[ok], F_tr.to_numpy()[ok]
    s_a, d_a = g["spread_eur_mwh"].to_numpy()[ok], g["day_ahead_price_eur_mwh"].to_numpy()[ok]
    imb = [v1.ridge_fit(I_a, E_a[:, k], 50.0) for k in range(E_a.shape[1])]
    c, *_ = np.linalg.lstsq(np.column_stack([np.ones(len(E_a)), E_a]), s_a, rcond=None)
    s_struct_tr = c[0] + sum(c[k + 1] * v1.ridge_predict(m, I_a) for k, m in enumerate(imb))
    final = v1.ridge_fit(np.column_stack([F_a, s_struct_tr]), s_a, 50.0)
    da_mod = v1.ridge_fit(F_a, d_a, 50.0)
    model = {"imb": imb, "c": c, "final": final, "da": da_mod, "F_names": list(F_tr.columns), "I_names": list(I_tr.columns)}

    sp = pd.DataFrame({"delivery_utc": df["delivery_utc"], "spread": df["spread"]}).dropna()
    rec = v1.recent_spreads(sp, df["delivery_utc"].dt.floor("D"))
    d2 = df.merge(rec, on="delivery_utc", how="left")
    s_v2, d_v2 = v2core.predict(model, d2)
    out = pd.DataFrame({"delivery_utc": df["delivery_utc"], "s_v2": s_v2, "d_v2": d_v2})

    # Causal 7-day D-hat bias (t + 1h <= gate) & 10-day EWMA drift shift (days <= D-2, K=0.5, cap=15)
    days = sorted(df["day"].unique())
    da_s = df.set_index("delivery_utc")["da"]
    sp_s = df.set_index("delivery_utc")["spread"]
    dv_s = out.set_index("delivery_utc")["d_v2"]
    sv_s = out.set_index("delivery_utc")["s_v2"]

    day_res = (sp_s - sv_s).groupby(df.set_index("delivery_utc")["day"]).mean()
    d_bias_map, drift_map = {}, {}
    day_idx = pd.to_datetime(day_res.index)
    for d in days:
        gate = pd.Timestamp(d, tz="UTC") - pd.Timedelta(hours=12)
        mask_d = (da_s.index >= gate - pd.Timedelta(days=7)) & (da_s.index + pd.Timedelta(hours=1) <= gate)
        b = float((da_s[mask_d] - dv_s[mask_d]).mean()) if mask_d.sum() >= 12 else 0.0
        d_bias_map[d] = b if np.isfinite(b) and abs(b) <= 100 else 0.0
        d_ts = pd.Timestamp(d)
        prev = day_res[day_idx <= d_ts - pd.Timedelta(days=2)].dropna()
        if len(prev) >= 5:
            ages = (d_ts - pd.to_datetime(prev.index)).days.to_numpy(float)
            w = 0.5 ** (ages / 10.0)
            sh = float(np.clip(0.5 * np.sum(w * prev.to_numpy()) / np.sum(w), -15.0, 15.0))
        else:
            sh = 0.0
        drift_map[d] = sh

    out["d_cal"] = out["d_v2"] + df["day"].map(d_bias_map).to_numpy()
    out["s_v2rb"] = out["s_v2"] + df["day"].map(drift_map).to_numpy()
    print(f"Frozen v2 fit/predict done in {time.monotonic() - t0:.1f}s", flush=True)
    return out


def build_phys_features(df: pd.DataFrame) -> np.ndarray:
    """Strictly gate-causal physical features for live imbalance prediction."""
    h = df["hour"].to_numpy()
    # D-1 00-11 UTC physical errors (gate-legal! settled by D-1 12:00 UTC)
    morn = df[df["hour"] < 12].groupby("day")[["e_wind", "e_solar", "e_load", "e_thermal", "resid"]].mean()
    morn.index = (pd.to_datetime(morn.index) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    m_df = df[["day"]].merge(morn, left_on="day", right_index=True, how="left").fillna(0.0)

    cols = []
    # 1. Provider - DA deviations (GW) for all 3 techs (12 cols)
    for tech in ("wind", "solar", "load"):
        da = df[f"{tech}_da"].to_numpy()
        for prov in PROVIDERS:
            cols.append((df[f"{tech}_{prov}"].to_numpy() - da) / 1000.0)
        # Disagreement (std across 4 providers) & level CF
        arr = np.column_stack([df[f"{tech}_{prov}"].to_numpy() for prov in PROVIDERS])
        cols.append(np.std(arr, axis=1) / 1000.0)
        cap = df[f"{tech}_installed_mw"].to_numpy() if tech != "load" else np.full(len(df), 30000.0)
        cf = da / np.maximum(cap, 1.0)
        cols.append(cf)
        cols.append(cf ** 2)
    # 2. Residual load & thermal announced (GW)
    res_load = (df["load_da"] - df["wind_da"] - df["solar_da"]).to_numpy() / 1000.0
    cols.append(res_load)
    cols.append(df["thermal_announced_mw"].to_numpy() / 1000.0)
    # 3. D-1 morning physical errors (persistence!)
    for k in ("e_wind", "e_solar", "e_load", "e_thermal"):
        cols.append(m_df[k].to_numpy())
    # 4. Hour sin/cos + key hour dummies + weekend
    cols.append(np.sin(2 * np.pi * h / 24.0))
    cols.append(np.cos(2 * np.pi * h / 24.0))
    cols.append(np.sin(4 * np.pi * h / 24.0))
    cols.append(np.cos(4 * np.pi * h / 24.0))
    cols.append((df["dow"].to_numpy() >= 5).astype(float))
    for hh in range(24):
        cols.append((h == hh).astype(float))
    X = np.column_stack(cols)
    return np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0)


def fit_wls_ridge(X: np.ndarray, y: np.ndarray, w: np.ndarray, lam: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    w = w / (w.sum() + 1e-12)
    mu = (w[:, None] * X).sum(axis=0)
    xc = X - mu
    sd = np.sqrt((w[:, None] * xc * xc).sum(axis=0))
    sd = np.where(sd < 1e-6, 1.0, sd)
    Z = xc / sd
    ym = float(np.sum(w * y))
    yc = y - ym
    A = (Z.T * w) @ Z + (lam / len(y)) * np.eye(Z.shape[1])
    beta = np.linalg.solve(A, (Z.T * w) @ yc)
    return mu, sd, beta, ym


def pred_wls_ridge(model, X: np.ndarray) -> np.ndarray:
    mu, sd, beta, ym = model
    return ym + ((X - mu) / sd) @ beta


def build_nl_features(df: pd.DataFrame, X_lin: np.ndarray) -> np.ndarray:
    """Fast nonlinear interaction basis (provider x CF, provider x disagreement, provider x hour, residual load regimes)."""
    h = df["hour"].to_numpy()
    sh = np.sin(2 * np.pi * h / 24.0)
    ch = np.cos(2 * np.pi * h / 24.0)
    res_load = (df["load_da"] - df["wind_da"] - df["solar_da"]).to_numpy() / 10000.0
    extra = [res_load ** 2, np.maximum(0.0, res_load - 1.5), np.maximum(0.0, 0.5 - res_load)]
    for tech in ("wind", "solar", "load"):
        da = df[f"{tech}_da"].to_numpy()
        cap = df[f"{tech}_installed_mw"].to_numpy() if tech != "load" else np.full(len(df), 30000.0)
        cf = da / np.maximum(cap, 1.0)
        arr = np.column_stack([df[f"{tech}_{prov}"].to_numpy() for prov in PROVIDERS])
        dis = np.std(arr, axis=1) / 1000.0
        for prov in PROVIDERS:
            dev = (df[f"{tech}_{prov}"].to_numpy() - da) / 1000.0
            extra.append(dev * cf)
            extra.append(dev * sh)
            extra.append(dev * ch)
            extra.append(dev * dis)
            extra.append(np.sign(dev) * np.sqrt(np.abs(dev)))
    return np.nan_to_num(np.column_stack([X_lin] + extra), nan=0.0, posinf=0.0, neginf=0.0)


def walk_forward_v3(df: pd.DataFrame) -> pd.DataFrame:
    """Strictly causal walk-forward live physical Ridge & Nonlinear-Interaction Ridge (refit weekly on live settled data)."""
    X = build_phys_features(df)
    X_nl = build_nl_features(df, X)
    days = sorted(df["day"].unique())
    day_arr = df["day"].to_numpy()
    t_ns = df["delivery_utc"].dt.as_unit("ns").astype("int64").to_numpy()
    t_end_ns = t_ns + int(3600 * 1e9)  # delivery_end

    techs = [("solar", "e_solar", -19.5), ("wind", "e_wind", -19.1), ("load", "e_load", 21.1), ("thermal", "e_thermal", -10.0)]
    y_map = {t: df[col].to_numpy(float) for t, col, _ in techs}
    y_da = df["da"].to_numpy(float)

    s_ridge60 = np.full(len(df), np.nan)
    s_ridge120 = np.full(len(df), np.nan)
    s_gbdt = np.full(len(df), np.nan)
    d_live = np.full(len(df), np.nan)

    score_days = [d for d in days if d >= "2025-07-01"]
    m_r60, m_r120, m_nl, m_da = {}, {}, {}, None

    t0 = time.monotonic()
    for idx, d in enumerate(score_days):
        gate_ns = int((pd.Timestamp(d, tz="UTC") - pd.Timedelta(hours=12)).value)
        if idx % 7 == 0:
            tr = t_end_ns <= gate_ns
            ages_d = (gate_ns - t_ns[tr]) / (86400.0 * 1e9)
            w60 = 0.5 ** (ages_d / 60.0)
            w120 = 0.5 ** (ages_d / 120.0)
            w30 = 0.5 ** (ages_d / 30.0)
            X_tr, Xnl_tr = X[tr], X_nl[tr]
            for tech, _, _ in techs:
                y_tr = y_map[tech][tr]
                ok = np.isfinite(y_tr)
                m_r60[tech] = fit_wls_ridge(X_tr[ok], y_tr[ok], w60[ok], lam=200.0)
                m_r120[tech] = fit_wls_ridge(X_tr[ok], y_tr[ok], w120[ok], lam=200.0)
                m_nl[tech] = fit_wls_ridge(Xnl_tr[ok], y_tr[ok], w120[ok], lam=600.0)
            ok_da = np.isfinite(y_da[tr])
            m_da = fit_wls_ridge(X_tr[ok_da], y_da[tr][ok_da], w30[ok_da], lam=50.0)

        te = day_arr == d
        X_te, Xnl_te = X[te], X_nl[te]
        sr60 = np.zeros(te.sum())
        sr120 = np.zeros(te.sum())
        snl = np.zeros(te.sum())
        for tech, _, c_mw in techs:
            sr60 += c_mw * pred_wls_ridge(m_r60[tech], X_te)
            sr120 += c_mw * pred_wls_ridge(m_r120[tech], X_te)
            snl += c_mw * pred_wls_ridge(m_nl[tech], Xnl_te)
        s_ridge60[te] = sr60
        s_ridge120[te] = sr120
        s_gbdt[te] = snl
        d_live[te] = pred_wls_ridge(m_da, X_te)

    print(f"Walk-forward v3 fit/predict ({len(score_days)} days) done in {time.monotonic() - t0:.1f}s", flush=True)
    return pd.DataFrame({
        "delivery_utc": df["delivery_utc"],
        "s_r60": s_ridge60,
        "s_r120": s_ridge120,
        "s_gbdt": s_gbdt,
        "s_ens": 0.5 * s_ridge60 + 0.5 * s_gbdt,
        "d_live": d_live,
    })


def clear_orders_on_curve(
    px: np.ndarray, sup: np.ndarray, dem: np.ndarray,
    orders: list[tuple[str, float, float]], own_actual_mw: float,
) -> tuple[float, float]:
    """Strip approximate own_actual_mw (as market order) and re-clear `orders` on exact DA curve.
    Returns (filled_net_mw, clearing_price).
    """
    # Strip own actual position from aggregate curve so counterfactual doesn't double-count us
    s_base = sup.copy()
    d_base = dem.copy()
    if own_actual_mw > 0:
        d_base = np.maximum(0.0, d_base - own_actual_mw)
    elif own_actual_mw < 0:
        s_base = np.maximum(0.0, s_base - (-own_actual_mw))

    if not orders:
        net_sd = s_base - d_base
        idx = min(len(px) - 1, int(np.searchsorted(net_sd, 0.0)))
        cp = float(px[idx - 1]) if (idx > 0 and s_base[idx - 1] >= d_base[idx]) else float(px[idx])
        return 0.0, cp

    # Insert all unique order prices into grid
    opx = np.array([o[1] for o in orders], dtype=float)
    all_px = np.unique(np.concatenate([px, opx]))
    # Evaluate step functions on all_px:
    # sup is right-continuous (<= p): searchsorted(px, all_px, side='right') - 1
    isup = np.searchsorted(px, all_px, side="right") - 1
    s_new = np.where(isup >= 0, s_base[np.clip(isup, 0, len(px) - 1)], 0.0)
    # dem is left-continuous (>= p): searchsorted(px, all_px, side='left')
    idem = np.searchsorted(px, all_px, side="left")
    d_new = np.where(idem < len(px), d_base[np.clip(idem, 0, len(px) - 1)], 0.0)

    for side, p_lim, vol in orders:
        if side == "buy":
            d_new[all_px <= p_lim + 1e-9] += vol
        else:
            s_new[all_px >= p_lim - 1e-9] += vol

    net_sd = s_new - d_new
    idx = min(len(all_px) - 1, int(np.searchsorted(net_sd, 0.0)))
    if idx > 0 and s_new[idx - 1] >= d_new[idx]:
        cp = float(all_px[idx - 1])
    else:
        cp = float(all_px[idx])

    # Filled net MW for our orders at clearing price cp (strictly in-the-money full, at-the-money 50% tie approx)
    filled = 0.0
    for side, p_lim, vol in orders:
        if side == "buy":
            if p_lim > cp + 1e-6:
                filled += vol
            elif abs(p_lim - cp) <= 1e-6:
                filled += 0.5 * vol
        else:
            if p_lim < cp - 1e-6:
                filled -= vol
            elif abs(p_lim - cp) <= 1e-6:
                filled -= 0.5 * vol
    return filled, cp


def make_ladder_v2rs(s_hat: float, d_hat: float, cap: float, n: int = 10, k_size: float = 0.0195, agg_off: float = 20.0, weak_s: float = 13.0) -> list[tuple[str, float, float]]:
    if not (np.isfinite(s_hat) and np.isfinite(d_hat)) or abs(s_hat) < 1e-6 or cap <= 0:
        return []
    sgn = 1.0 if s_hat > 0 else -1.0
    side = "buy" if sgn > 0 else "sell"
    q = min(cap, abs(s_hat) / (2.0 * k_size))
    if q < 1.0:
        return []
    na = n // 2
    np_ = n - na
    off = 10.0 if abs(s_hat) < weak_s else agg_off
    out = []
    qa = q * 0.5
    for i in range(1, na + 1):
        p = d_hat + sgn * (abs(s_hat) - 2.0 * 0.0195 * (i - 0.5) * qa / na + off)
        out.append((side, round(float(np.clip(p, -500, 1200)), 2), qa / na))
    qp = q * 0.5
    for i in range(1, np_ + 1):
        p = d_hat + sgn * (abs(s_hat) - 2.0 * 0.0195 * (i - 0.5) * qp / np_)
        out.append((side, round(float(np.clip(p, -500, 1200)), 2), qp / np_))
    return out


def make_twoside_tail(base_orders: list[tuple[str, float, float]], s_hat: float, d_hat: float, cap: float, margin: float = 25.0, span: float = 60.0) -> list[tuple[str, float, float]]:
    """Add 10 passive tranches on the OPPOSITE side of base_orders, starting `margin` beyond R_hat."""
    if not (np.isfinite(s_hat) and np.isfinite(d_hat)) or cap <= 0:
        return list(base_orders)
    out = list(base_orders)
    sgn = 1.0 if s_hat > 0 else -1.0
    opp_side = "sell" if sgn > 0 else "buy"
    r_hat = d_hat + s_hat
    n = 10
    vol = cap / n
    for j in range(1, n + 1):
        # If primary is buy (sgn>0), sell above r_hat + margin; if primary is sell (sgn<0), buy below r_hat - margin
        p = r_hat + sgn * (margin + span * (j - 0.5) / n)
        out.append((opp_side, round(float(np.clip(p, -500, 1200)), 2), vol))
    return out


def make_twoside_mm(s_hat: float, d_hat: float, cap: float, half_spread: float = 8.0, span: float = 45.0) -> list[tuple[str, float, float]]:
    """Pure Two-Sided Fair-Value Market Maker around R_hat = d_hat + s_hat (10 BUY + 10 SELL tranches)."""
    if not (np.isfinite(s_hat) and np.isfinite(d_hat)) or cap <= 0:
        return []
    r_hat = d_hat + s_hat
    n = 10
    vol = cap / n
    out = []
    # 10 BUY tranches at r_hat - half_spread - span*(i-0.5)/n
    for i in range(1, n + 1):
        pb = r_hat - half_spread - span * (i - 0.5) / n
        out.append(("buy", round(float(np.clip(pb, -500, 1200)), 2), vol))
    # 10 SELL tranches at r_hat + half_spread + span*(i-0.5)/n
    for i in range(1, n + 1):
        ps = r_hat + half_spread + span * (i - 0.5) / n
        out.append(("sell", round(float(np.clip(ps, -500, 1200)), 2), vol))
    return out


def evaluate_all(df: pd.DataFrame) -> None:
    # Load all curves for 2025-07-31..2026-08-25
    df60 = df[df["day"] >= "2025-07-31"].copy().reset_index(drop=True)
    curves: dict[pd.Timestamp, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
    for cf in sorted(CURVES_DIR.glob("curves_*.json")):
        day = cf.stem.replace("curves_", "")
        if day < "2025-07-31":
            continue
        raw = json.loads(cf.read_text())
        for pr in raw.get("products") or []:
            t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
            curves[t] = (
                np.asarray(pr["price_eur_mwh"], dtype=float),
                np.asarray(pr["cumulative_supply_mw"], dtype=float),
                np.asarray(pr["cumulative_demand_mw"], dtype=float),
            )
    df60 = df60[df60["delivery_utc"].isin(curves)].reset_index(drop=True)
    print(f"\nEvaluating on {len(df60)} live 60 MW hours ({df60['day'].nunique()} days, {df60['day'].min()}..{df60['day'].max()})")

    # 1. Physics signal quality (crowd-free!)
    print("\n================ 1. SIGNAL QUALITY (2025 vs 2026) ================")
    for label, sub in [("2025 (07-31..12-31)", df60[df60["day"] < "2026-01-01"]),
                       ("2026 (01-01..08-25)", df60[df60["day"] >= "2026-01-01"]),
                       ("ALL 60 MW", df60)]:
        print(f"\n--- {label} ({sub['day'].nunique()} d) ---")
        for col in ["s_v2", "s_v2rb", "s_r60", "s_r120", "s_gbdt", "s_ens", "s_blend_v2_ens"]:
            x = sub[col].to_numpy()
            cf = np.corrcoef(x, sub["fund_spread"].to_numpy())[0, 1]
            cs = np.corrcoef(x, sub["spread"].to_numpy())[0, 1]
            cr = np.corrcoef(x, sub["resid"].to_numpy())[0, 1]
            hit = np.mean(np.sign(x) == np.sign(sub["spread"].to_numpy()))
            print(f"  {col:16s}: corr(fund)={cf:+.3f} | corr(spread)={cs:+.3f} | corr(crowd_res)={cr:+.3f} | sign_hit={hit*100:5.1f}%")

    # 2. Curve-recleared PnL comparison at 60 MW and 180 MW
    strategies = {
        "base_v2rs_nonight": lambda r, cap: [] if r.hour < 6 else make_ladder_v2rs(r.s_v2rb, r.d_cal, cap),
        "base_v2rs_24h":     lambda r, cap: make_ladder_v2rs(r.s_v2rb, r.d_cal, cap),
        "base_v2rs_twotail": lambda r, cap: make_twoside_tail([] if r.hour < 6 else make_ladder_v2rs(r.s_v2rb, r.d_cal, cap), r.s_v2rb, r.d_cal, cap, margin=25.0, span=60.0),
        "v3_r60_24h":        lambda r, cap: make_ladder_v2rs(r.s_r60, r.d_live, cap),
        "v3_r60_nonight":    lambda r, cap: [] if r.hour < 6 else make_ladder_v2rs(r.s_r60, r.d_live, cap),
        "v3_gbdt_24h":       lambda r, cap: make_ladder_v2rs(r.s_gbdt, r.d_live, cap),
        "v3_ens_24h":        lambda r, cap: make_ladder_v2rs(r.s_ens, r.d_live, cap),
        "v3_ens_nonight":    lambda r, cap: [] if r.hour < 6 else make_ladder_v2rs(r.s_ens, r.d_live, cap),
        "v3_ens_k04":        lambda r, cap: make_ladder_v2rs(r.s_ens, r.d_live, cap, k_size=0.04),
        "v3_ens_twotail":    lambda r, cap: make_twoside_tail(make_ladder_v2rs(r.s_ens, r.d_live, cap), r.s_ens, r.d_live, cap, margin=25.0, span=60.0),
        "v3_ens_mm_8":       lambda r, cap: make_twoside_mm(r.s_ens, r.d_live, cap, half_spread=8.0, span=45.0),
        "v3_ens_mm_15":      lambda r, cap: make_twoside_mm(r.s_ens, r.d_live, cap, half_spread=15.0, span=55.0),
        "v3_blend_24h":      lambda r, cap: make_ladder_v2rs(r.s_blend_v2_ens, r.d_live, cap),
        "v3_uncrowded_24h":  lambda r, cap: make_ladder_v2rs(r.s_uncrowded, r.d_live, cap),
        "v3_uncrowded_mm":   lambda r, cap: make_twoside_mm(r.s_uncrowded, r.d_live, cap, half_spread=10.0, span=45.0),
    }

    print("\n================ 2. LIVE 60 MW CURVE RE-CLEAR (ALL 391 DAYS, kr=0.02) ================")
    res60: dict[str, pd.Series] = {}
    res60_k: dict[tuple[str, float], pd.Series] = {}
    # Precompute net_mw and cp per strategy at cap=60
    fills60: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    t0 = time.monotonic()
    for name, fn in strategies.items():
        nets = np.zeros(len(df60))
        cps = np.zeros(len(df60))
        for i, r in enumerate(df60.itertuples(index=False)):
            px, sup, dem = curves[r.delivery_utc]
            own_act = float(r.own_mw) if pd.notna(r.own_mw) else 0.0
            ords = fn(r, 60.0)
            net, cp = clear_orders_on_curve(px, sup, dem, ords, own_act)
            nets[i] = net; cps[i] = cp
        fills60[name] = (nets, cps)
        own_act_arr = df60["own_mw"].fillna(0.0).to_numpy()
        rt_arr = df60["rt"].to_numpy()
        for kr in (0.0087, 0.02, 0.028):
            rt_adj = rt_arr - kr * (nets - own_act_arr)
            pnl_h = nets * (rt_adj - cps)
            daily = pd.Series(pnl_h, index=df60["day"]).groupby(level=0).sum()
            res60_k[(name, kr)] = daily
        res60[name] = res60_k[(name, 0.02)]
    print(f"Re-cleared {len(strategies)} strategies x {len(df60)} hours in {time.monotonic() - t0:.1f}s")

    base = res60["base_v2rs_nonight"]
    print(f"\n{'Strategy':20s} | {'All/d':>7s} {'2025/d':>7s} {'2026/d':>7s} | {'ΔvsBase':>8s} {'t':>5s} {'ex5/d':>7s} | {'Mo+/-':>6s} {'Shrp':>5s} {'MaxDD':>8s} | {'Δk0087':>7s} {'Δk028':>7s}")
    for name in strategies:
        s = res60[name]
        s25 = s[s.index < "2026-01-01"]
        s26 = s[s.index >= "2026-01-01"]
        diff = s - base
        tstat = diff.mean() / (diff.std() / np.sqrt(len(diff)) + 1e-9)
        ex5 = diff.sort_values().iloc[:-5].mean()
        mo = diff.groupby(diff.index.str[:7]).sum()
        m_pos, m_neg = int((mo > 0).sum()), int((mo < 0).sum())
        sh = s.mean() / (s.std() + 1e-9) * np.sqrt(365)
        cum = s.cumsum()
        dd = (cum - cum.cummax().clip(lower=0)).min()
        d_lo = (res60_k[(name, 0.0087)] - res60_k[("base_v2rs_nonight", 0.0087)]).mean()
        d_hi = (res60_k[(name, 0.028)] - res60_k[("base_v2rs_nonight", 0.028)]).mean()
        print(f"{name:20s} | {s.mean():+7,.0f} {s25.mean():+7,.0f} {s26.mean():+7,.0f} | {diff.mean():+8,.0f} {tstat:+5.2f} {ex5:+7,.0f} | {m_pos:2d}+/{m_neg:2d}- {sh:5.2f} {dd/1e3:+7.0f}k | {d_lo:+7,.0f} {d_hi:+7,.0f}")

    # 3. 180 MW CROWD-SCALING STRESS TEST!
    # At 180 MW, if crowd scales by factor M in {1.0, 1.7, 2.5}, extra crowd impact on spread is (M - 1.0) * resid_crowd_component!
    # We approximate crowd_component = projection of resid on s_v2rb (since corr(crowd, s_v2rb) ≈ 0.77, K_br*slope ≈ 0.54)
    # Wait: even cleaner — use BOTH (a) resid_hat = slope(resid ~ s_v2rb)*s_v2rb AND (b) full resid!
    ok = df60["s_v2rb"].notna() & df60["resid"].notna()
    b_res = np.cov(df60.loc[ok, "s_v2rb"], df60.loc[ok, "resid"])[0, 1] / np.var(df60.loc[ok, "s_v2rb"])
    crowd_drag_60 = b_res * df60["s_v2rb"].to_numpy()  # negative when s_v2rb > 0!
    print(f"\n================ 3. 180 MW STRESS TEST (slope(resid~s_v2rb) = {b_res:+.3f}, kr=0.02) ================")
    print("At 180 MW under crowd multiplier M, extra crowd impact = (M - 1) * (b_res * s_v2rb) split 30% DA / 70% RT.")
    print(f"{'Strategy (@180 MW)':22s} | {'M=1.0 (base)':>13s} | {'M=1.7 (x2cal)':>13s} | {'M=2.5 (x3cal)':>13s} | {'Worst-Case':>11s}")

    # Also test QMAX=60 on base_v2rs_nonight for direct comparison with currently deployed bot/strategy.py!
    strats_180 = [
        ("LIVE_v2rs_q60",    lambda r: [] if r.hour < 6 else make_ladder_v2rs(r.s_v2rb, r.d_cal, 60.0)),
        ("base_v2rs_180",    lambda r: [] if r.hour < 6 else make_ladder_v2rs(r.s_v2rb, r.d_cal, 180.0)),
        ("base_twotail_180", lambda r: make_twoside_tail([] if r.hour < 6 else make_ladder_v2rs(r.s_v2rb, r.d_cal, 180.0), r.s_v2rb, r.d_cal, 180.0, 25.0, 60.0)),
        ("v3_ens_180",       lambda r: make_ladder_v2rs(r.s_ens, r.d_live, 180.0)),
        ("v3_ens_k04_180",   lambda r: make_ladder_v2rs(r.s_ens, r.d_live, 180.0, k_size=0.04)),
        ("v3_ens_twotail",   lambda r: make_twoside_tail(make_ladder_v2rs(r.s_ens, r.d_live, 180.0), r.s_ens, r.d_live, 180.0, 25.0, 60.0)),
        ("v3_ens_mm_12",     lambda r: make_twoside_mm(r.s_ens, r.d_live, 180.0, half_spread=12.0, span=50.0)),
        ("v3_ens_mm_20",     lambda r: make_twoside_mm(r.s_ens, r.d_live, 180.0, half_spread=20.0, span=60.0)),
        ("v3_uncrowded_180", lambda r: make_ladder_v2rs(r.s_uncrowded, r.d_live, 180.0)),
        ("v3_uncrowded_mm",  lambda r: make_twoside_mm(r.s_uncrowded, r.d_live, 180.0, half_spread=12.0, span=50.0)),
    ]
    own_act_arr = df60["own_mw"].fillna(0.0).to_numpy()
    rt_arr = df60["rt"].to_numpy()
    kr = 0.02

    for name, fn in strats_180:
        means = []
        for mult in (1.0, 1.7, 2.5):
            # Extra crowd shift: DA shifts by -0.3*(mult-1)*crowd_drag_60 (since crowd_drag_60 < 0 when crowd buys -> DA rises!),
            # RT shifts by +0.7*(mult-1)*crowd_drag_60 (crowd buys -> RT falls!)
            d_da_crowd = -0.30 * (mult - 1.0) * crowd_drag_60
            d_rt_crowd = +0.70 * (mult - 1.0) * crowd_drag_60
            pnl_h = np.zeros(len(df60))
            for i, r in enumerate(df60.itertuples(index=False)):
                px, sup, dem = curves[r.delivery_utc]
                px_shifted = px + d_da_crowd[i]
                own_act = float(r.own_mw) if pd.notna(r.own_mw) else 0.0
                ords = fn(r)
                net, cp = clear_orders_on_curve(px_shifted, sup, dem, ords, own_act)
                rt_eff = rt_arr[i] + d_rt_crowd[i] - kr * (net - own_act)
                pnl_h[i] = net * (rt_eff - cp)
            daily = pd.Series(pnl_h, index=df60["day"]).groupby(level=0).sum()
            means.append(daily.mean())
        print(f"{name:22s} | {means[0]:+12,.0f} | {means[1]:+12,.0f} | {means[2]:+12,.0f} | {min(means):+10,.0f}")


def main() -> None:
    df = load_live_df()
    print(f"Loaded live df: {len(df)} h ({df['day'].min()}..{df['day'].max()})")
    v2p = compute_frozen_v2_preds(df)
    v3p = walk_forward_v3(df)
    df = df.merge(v2p, on="delivery_utc").merge(v3p, on="delivery_utc")
    # Also construct blend & uncrowded alpha (s_ens - 0.5*s_v2rb = downweight consensus!)
    df["s_blend_v2_ens"] = 0.5 * df["s_v2rb"] + 0.5 * df["s_ens"]
    df["s_uncrowded"] = df["s_ens"] - 0.5 * df["s_v2rb"]
    evaluate_all(df)


if __name__ == "__main__":
    main()
