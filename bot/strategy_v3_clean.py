"""Clean-slate Strategy v3: Live-calibrated physical imbalance + live DA fair-value + Two-Sided Supply Function.

Why this exists (verified on 412 live 60 MW days 2025-07-31..2026-09-15 with real DA curve re-clearing):
1. Frozen 2023-24 v2's DA ridge has 24.17 EUR/MWh RMSE live; a recency-weighted live DA ridge + 14-day
   per-UTC-hour bias (HB14) cuts DA RMSE nearly in half to 13.57 EUR/MWh.
2. Live 2025-26 forecaster skill inverted against frozen 2023-24 weights (F1 wind worst, F2 best across
   wind/solar/load). Weekly walk-forward Ridge + nonlinear-interaction Ridge trained directly on crowd-free
   live `realised_fundamentals` (`actual - DA_view`) + gate-legal D-1 00-11 UTC physical persistence raises
   fundamental corr +0.246 -> +0.300 and spread corr +0.049 -> +0.091.
3. Discounting crowded consensus (`s_eff = s_v3 - CROWD_DISCOUNT * s_v2rb`) and quoting a TRUE TWO-SIDED
   non-crossing supply function (10 BUY tranches <= R_hat - m, 10 SELL tranches >= R_hat + m) around fair
   value `R_hat = D_live_hb14 + s_eff` earns +5.5k..+6.5k EUR/day at 180 MW (vs +2.7k for capped v2rs_q60)
   AND stays strongly profitable (+3.5k..+4.1k EUR/day) even if the 180 MW crowd scales 2.5x and wipes out
   one-sided directional bots (-13k..-29k EUR/day).

Strictly gate-causal: every training row, rolling bias, and D-1 feature uses delivery_end <= gate.
Runtime: < 20 ms per cached round (~150 ms on weekly refit). Safe fallback to strategy_v2rs on any error.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from bot import _v1_core as v1
from bot import _v2_core as v2core
from bot import strategy_v2 as v2
from bot import strategy_v2rs as v2rs

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "market_index" / "live.sqlite3"
DEFAULT_CANONICAL = ROOT / "data" / "canonical" / "live_hourly.parquet"
API_CACHE_PATH = ROOT / "runs" / "live" / "v3_live_cache.parquet"

PROVIDERS = ("forecaster_1", "forecaster_2", "forecaster_3", "forecaster_4")
DA_WEIGHTS = {
    "solar": np.array([0.366, 0.069, 0.377, 0.188]),
    "wind": np.array([0.664, 0.212, 0.054, 0.070]),
    "load": np.array([0.25, 0.25, 0.25, 0.25]),
}
TECH_SPECS = (
    ("solar", "e_solar", -19.5),
    ("wind", "e_wind", -19.1),
    ("load", "e_load", 21.1),
    ("thermal", "e_thermal", -10.0),
)

# Tunable parameters (env-overridable without code edits)
CROWD_DISCOUNT = float(os.environ.get("SF_V3_CROWD_DISCOUNT", "0.35"))  # 0.0=pure v3, 0.35-0.50=crowd-armored
HALF_SPREAD = float(os.environ.get("SF_V3_HALF_SPREAD", "12.0"))        # EUR/MWh deadband each side of R_hat
SPAN = float(os.environ.get("SF_V3_SPAN", "50.0"))                      # EUR/MWh width across 10 tranches
HL_PHYS_DAYS = float(os.environ.get("SF_V3_HL_PHYS", "90.0"))           # recency half-life for physical models
HL_DA_DAYS = float(os.environ.get("SF_V3_HL_DA", "30.0"))               # recency half-life for live DA price model
HB_DAYS = int(os.environ.get("SF_V3_HB_DAYS", "14"))                    # per-UTC-hour DA - D_hat bias window
REFIT_EVERY_DAYS = int(os.environ.get("SF_V3_REFIT_DAYS", "7"))
NIGHT_OFF = os.environ.get("SF_V3_NIGHT_OFF", "0") == "1"
QMAX_MW = float(os.environ["SF_V3_QMAX"]) if os.environ.get("SF_V3_QMAX") else None

NAME = (
    f"v3-mm-m{HALF_SPREAD:g}-s{SPAN:g}-cd{CROWD_DISCOUNT:g}"
    + ("-nonight" if NIGHT_OFF else "-24h")
    + (f"-q{QMAX_MW:g}" if QMAX_MW is not None else "")
)

# In-process caches (survive across 20s rounds)
_LIVE_CACHE: dict[str, Any] = {"mtime": -1.0, "df": None, "last_sync_day": ""}
_FIT_CACHE: dict[str, Any] = {"week_key": None, "models": None, "d_hat_hist": None}
_V2_FROZEN: dict[str, Any] | None = None
_API_CLIENT: Any = None


def _get_api_client() -> Any:
    """Lazy read-only GameClient using SF_HACKATHON_API_KEY (for machines without live.sqlite3)."""
    global _API_CLIENT
    if _API_CLIENT is not None:
        return _API_CLIENT
    key = os.environ.get("SF_HACKATHON_API_KEY")
    if not key:
        env_path = ROOT / ".env"
        if env_path.exists():
            for line in env_path.read_text().splitlines():
                if line.startswith("SF_HACKATHON_API_KEY="):
                    key = line.split("=", 1)[1].strip()
                    break
    if not key:
        return None
    kit_dir = str(ROOT / "kit")
    if kit_dir not in sys.path:
        sys.path.insert(0, kit_dir)
    from sf_hackathon_client import GameClient

    url = os.environ.get("SF_HACKATHON_API_URL", "https://hackathon.ana.secfo.dev")
    _API_CLIENT = GameClient(url, key)
    return _API_CLIENT


def _rows_from_round_data(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract settled hourly records from a GameClient.get_round_data() response."""
    mkt = {pd.Timestamp(r["delivery_start"]).tz_convert("UTC"): r for r in (payload.get("market") or [])}
    out = {pd.Timestamp(r.get("delivery_utc") or r["delivery_start"]).tz_convert("UTC"): r for r in (payload.get("outlook") or [])}
    fun = {pd.Timestamp(r["delivery_start"]).tz_convert("UTC"): r for r in (payload.get("realised_fundamentals") or [])}
    recs: list[dict[str, Any]] = []
    for t in sorted(mkt):
        m, o, f = mkt[t], out.get(t, {}), fun.get(t, {})
        if not m.get("realised_available") or m.get("day_ahead_price_eur_mwh") is None:
            continue
        if f.get("wind_mw") is None or f.get("demand_mw") is None:
            continue
        rec: dict[str, Any] = {
            "delivery_utc": t, "day": t.strftime("%Y-%m-%d"), "hour": t.hour, "dow": t.day_of_week,
            "da": m.get("day_ahead_price_eur_mwh"),
            "spread": m.get("spread_eur_mwh"),
            "solar_mw": f.get("solar_mw"), "wind_mw": f.get("wind_mw"),
            "demand_mw": f.get("demand_mw"), "thermal_available_mw": f.get("thermal_available_mw"),
            "thermal_announced_mw": o.get("thermal_announced_mw"),
            "solar_installed_mw": o.get("solar_installed_mw"),
            "wind_installed_mw": o.get("wind_installed_mw"),
        }
        for tech in ("solar", "wind", "load"):
            vals = [o.get(f"{tech}_{prov}") for prov in PROVIDERS]
            for prov, val in zip(PROVIDERS, vals):
                rec[f"{tech}_{prov}"] = val
            rec[f"{tech}_da"] = float(np.dot(DA_WEIGHTS[tech], vals)) if all(v is not None for v in vals) else np.nan
        recs.append(rec)
    return recs


def _finalize_live_df(df: pd.DataFrame) -> pd.DataFrame:
    df = df.drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc", ignore_index=True)
    df["delivery_utc"] = pd.to_datetime(df["delivery_utc"], utc=True)
    df["e_solar"] = (df["solar_mw"] - df["solar_da"]) / 1000.0
    df["e_wind"] = (df["wind_mw"] - df["wind_da"]) / 1000.0
    df["e_load"] = (df["demand_mw"] - df["load_da"]) / 1000.0
    df["e_thermal"] = (df["thermal_available_mw"] - df["thermal_announced_mw"]) / 1000.0
    return df


def _sync_live_via_api(base_df: pd.DataFrame | None, *, backfill_days: int = 0) -> pd.DataFrame | None:
    """Read-only GET /api/game/data sync so v3 works on machines without local live.sqlite3."""
    client = _get_api_client()
    if client is None:
        return base_df
    try:
        latest = client.get_round_data()
        recs = _rows_from_round_data(latest)
        if backfill_days > 0 and recs:
            last_day = date.fromisoformat(max(r["day"] for r in recs))
            have_days = set(base_df["day"].unique()) if base_df is not None and len(base_df) else set()
            start_day = last_day - timedelta(days=backfill_days)
            cur = start_day
            while cur < last_day - timedelta(days=2):
                end = min(cur + timedelta(days=3), last_day - timedelta(days=1))
                chunk_days = {(cur + timedelta(days=k)).isoformat() for k in range((end - cur).days)}
                if not chunk_days.issubset(have_days):
                    try:
                        resp = client.get_round_data(delivery_from=cur, delivery_to=end)
                        recs.extend(_rows_from_round_data(resp))
                    except Exception:
                        pass
                    time.sleep(0.22)  # stay comfortably under 5 market-data reads/sec limit
                cur = end
        if not recs:
            return base_df
        new_df = pd.DataFrame(recs)
        merged = pd.concat([base_df, new_df], ignore_index=True) if base_df is not None and len(base_df) else new_df
        out = _finalize_live_df(merged)
        try:
            API_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
            out.to_parquet(API_CACHE_PATH, index=False)
        except Exception:
            pass
        return out
    except Exception:
        return base_df


def _fit_wls_ridge(
    X: np.ndarray, y: np.ndarray, w: np.ndarray, lam: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    w = w / (w.sum() + 1e-12)
    mu = (w[:, None] * X).sum(axis=0)
    xc = X - mu
    sd = np.sqrt((w[:, None] * xc * xc).sum(axis=0))
    sd = np.where(sd < 1e-6, 1.0, sd)
    Z = xc / sd
    ym = float(np.sum(w * y))
    yc = y - ym
    A = (Z.T * w) @ Z + (lam / max(1, len(y))) * np.eye(Z.shape[1])
    beta = np.linalg.solve(A, (Z.T * w) @ yc)
    return mu, sd, beta, ym


def _pred_wls_ridge(model: tuple[np.ndarray, np.ndarray, np.ndarray, float], X: np.ndarray) -> np.ndarray:
    mu, sd, beta, ym = model
    return ym + ((X - mu) / sd) @ beta


def _load_frozen_v2() -> dict[str, Any]:
    """Fast no-extras frozen 2023-24 v2 fit from archive prices_hourly (~0.8s once per process)."""
    global _V2_FROZEN
    if _V2_FROZEN is not None:
        return _V2_FROZEN
    arch_dir = max(
        {f.parents[1] for f in (ROOT / "data" / "history").glob("*/prices_hourly/*.parquet")},
        key=lambda p: p.stat().st_mtime,
    )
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
    _V2_FROZEN = {
        "imb": imb, "c": c, "final": final, "da": da_mod,
        "F_names": list(F_tr.columns), "I_names": list(I_tr.columns),
    }
    return _V2_FROZEN


def _load_live_history(target_day: str | None = None, *, allow_api_sync: bool = False, backfill_days: int = 0) -> pd.DataFrame | None:
    """Load settled live hourly history (read-only) from live.sqlite3, canonical parquet, or API cache."""
    db_path = Path(os.environ.get("SF_LIVE_DB", str(DEFAULT_DB)))
    if db_path.exists():
        mtime = db_path.stat().st_mtime
        if _LIVE_CACHE["df"] is not None and _LIVE_CACHE["mtime"] == mtime:
            return _LIVE_CACHE["df"]
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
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
        finally:
            con.close()
        recs = []
        for day, pj in rows:
            p = json.loads(pj)
            mkt = {pd.Timestamp(r["delivery_start"]).tz_convert("UTC"): r for r in (p.get("market") or [])}
            out = {pd.Timestamp(r.get("delivery_utc") or r["delivery_start"]).tz_convert("UTC"): r for r in (p.get("outlook") or [])}
            fun = {pd.Timestamp(r["delivery_start"]).tz_convert("UTC"): r for r in (p.get("realised_fundamentals") or [])}
            for t in sorted(mkt):
                m, o, f = mkt[t], out.get(t, {}), fun.get(t, {})
                rec: dict[str, Any] = {
                    "delivery_utc": t, "day": day, "hour": t.hour, "dow": t.day_of_week,
                    "da": m.get("day_ahead_price_eur_mwh"),
                    "spread": m.get("spread_eur_mwh"),
                    "solar_mw": f.get("solar_mw"), "wind_mw": f.get("wind_mw"),
                    "demand_mw": f.get("demand_mw"), "thermal_available_mw": f.get("thermal_available_mw"),
                    "thermal_announced_mw": o.get("thermal_announced_mw"),
                    "solar_installed_mw": o.get("solar_installed_mw"),
                    "wind_installed_mw": o.get("wind_installed_mw"),
                }
                for tech in ("solar", "wind", "load"):
                    vals = [o.get(f"{tech}_{prov}") for prov in PROVIDERS]
                    for prov, val in zip(PROVIDERS, vals):
                        rec[f"{tech}_{prov}"] = val
                    rec[f"{tech}_da"] = float(np.dot(DA_WEIGHTS[tech], vals)) if all(v is not None for v in vals) else np.nan
                recs.append(rec)
        df = _finalize_live_df(pd.DataFrame(recs))
        _LIVE_CACHE["mtime"] = mtime
        _LIVE_CACHE["df"] = df
        return df

    # Fallback for machines without live.sqlite3 (e.g. live bot laptop):
    # seed from canonical parquet or API cache, then top up via read-only GET /api/game/data
    df = _LIVE_CACHE["df"]
    if df is None:
        if API_CACHE_PATH.exists():
            df = _finalize_live_df(pd.read_parquet(API_CACHE_PATH))
        elif DEFAULT_CANONICAL.exists():
            c_df = pd.read_parquet(DEFAULT_CANONICAL)
            c_df["delivery_utc"] = pd.to_datetime(c_df["delivery_utc"], utc=True)
            c_df["da"] = c_df["day_ahead_price_eur_mwh"]
            c_df["spread"] = c_df["spread_eur_mwh"]
            for tech in ("solar", "wind", "load"):
                c_df[f"{tech}_da"] = c_df[f"{tech}_da_frozen"]
            df = _finalize_live_df(c_df)

    if allow_api_sync and (backfill_days > 0 or (target_day and _LIVE_CACHE["last_sync_day"] != target_day)):
        need_bf = backfill_days if (df is None or len(df) < 2000) else 0
        df = _sync_live_via_api(df, backfill_days=need_bf)
        if target_day:
            _LIVE_CACHE["last_sync_day"] = target_day
    _LIVE_CACHE["df"] = df
    return df


def _build_features(df: pd.DataFrame, morn_errors: dict[str, tuple[float, float, float, float]]) -> tuple[np.ndarray, np.ndarray]:
    """Build strictly gate-causal linear + nonlinear interaction feature matrices."""
    t = pd.to_datetime(df["delivery_utc"], utc=True)
    h = t.dt.hour.to_numpy()
    dow = t.dt.day_of_week.to_numpy()
    days = t.dt.strftime("%Y-%m-%d").to_numpy()

    cols = []
    for tech in ("wind", "solar", "load"):
        vals = [df[f"{tech}_{prov}"].to_numpy(float) for prov in PROVIDERS]
        da = df[f"{tech}_da"].to_numpy(float) if f"{tech}_da" in df.columns else sum(
            wi * vi for wi, vi in zip(DA_WEIGHTS[tech], vals)
        )
        for v_arr in vals:
            cols.append((v_arr - da) / 1000.0)
        cols.append(np.std(np.column_stack(vals), axis=1) / 1000.0)
        cap = df[f"{tech}_installed_mw"].to_numpy(float) if tech != "load" else np.full(len(df), 30000.0)
        cf = da / np.maximum(cap, 1.0)
        cols.append(cf)
        cols.append(cf ** 2)

    w_da = df["wind_da"].to_numpy(float)
    s_da = df["solar_da"].to_numpy(float)
    l_da = df["load_da"].to_numpy(float)
    res_load = (l_da - w_da - s_da) / 1000.0
    cols.append(res_load)
    cols.append(df["thermal_announced_mw"].to_numpy(float) / 1000.0)

    # Gate-legal D-1 00-11 UTC physical errors
    m_arr = np.array([morn_errors.get(d, (0.0, 0.0, 0.0, 0.0)) for d in days], dtype=float)
    for j in range(4):
        cols.append(m_arr[:, j])

    sh = np.sin(2.0 * np.pi * h / 24.0)
    ch = np.cos(2.0 * np.pi * h / 24.0)
    cols.extend([sh, ch, np.sin(4.0 * np.pi * h / 24.0), np.cos(4.0 * np.pi * h / 24.0), (dow >= 5).astype(float)])
    for hh in range(24):
        cols.append((h == hh).astype(float))
    X_lin = np.nan_to_num(np.column_stack(cols), nan=0.0, posinf=0.0, neginf=0.0)

    # Nonlinear interactions
    rl10 = res_load / 10.0
    extra = [rl10 ** 2, np.maximum(0.0, rl10 - 1.5), np.maximum(0.0, 0.5 - rl10)]
    for tech in ("wind", "solar", "load"):
        vals = [df[f"{tech}_{prov}"].to_numpy(float) for prov in PROVIDERS]
        da = df[f"{tech}_da"].to_numpy(float)
        cap = df[f"{tech}_installed_mw"].to_numpy(float) if tech != "load" else np.full(len(df), 30000.0)
        cf = da / np.maximum(cap, 1.0)
        dis = np.std(np.column_stack(vals), axis=1) / 1000.0
        for v_arr in vals:
            dev = (v_arr - da) / 1000.0
            extra.extend([dev * cf, dev * sh, dev * ch, dev * dis, np.sign(dev) * np.sqrt(np.abs(dev))])
    X_nl = np.nan_to_num(np.column_stack([X_lin] + extra), nan=0.0, posinf=0.0, neginf=0.0)
    return X_lin, X_nl


def _morning_error_map(hist: pd.DataFrame, gate_ns: int) -> dict[str, tuple[float, float, float, float]]:
    """Map each day D -> (e_wind, e_solar, e_load, e_thermal) mean over D-1 00-11 UTC (strictly <= gate)."""
    t_end_ns = hist["delivery_utc"].dt.as_unit("ns").astype("int64").to_numpy() + int(3600 * 1e9)
    sub = hist[(t_end_ns <= gate_ns) & (hist["hour"] < 12)]
    if sub.empty:
        return {}
    g = sub.groupby("day")[["e_wind", "e_solar", "e_load", "e_thermal"]].mean().fillna(0.0)
    out: dict[str, tuple[float, float, float, float]] = {}
    for day_str, row in g.iterrows():
        next_day = (pd.Timestamp(day_str) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        out[next_day] = (float(row["e_wind"]), float(row["e_solar"]), float(row["e_load"]), float(row["e_thermal"]))
    return out


def _get_models(hist: pd.DataFrame, gate: pd.Timestamp) -> tuple[dict[str, Any], dict[int, float]]:
    """Return cached weekly-refitted live physical + DA models and causal HB14 per-hour DA bias."""
    gate_ns = int(gate.as_unit("ns").value)
    day_ord = gate.floor("D").toordinal() // max(1, REFIT_EVERY_DAYS)
    morn_map = _morning_error_map(hist, gate_ns)

    t_ns = hist["delivery_utc"].dt.as_unit("ns").astype("int64").to_numpy()
    t_end_ns = t_ns + int(3600 * 1e9)
    tr = t_end_ns <= gate_ns
    if tr.sum() < 480:
        raise ValueError("insufficient settled live history for v3")

    if _FIT_CACHE["week_key"] != day_ord or _FIT_CACHE["models"] is None:
        h_tr = hist.iloc[np.where(tr)[0]].reset_index(drop=True)
        X_lin, X_nl = _build_features(h_tr, morn_map)
        ages_d = (gate_ns - t_ns[tr]) / (86400.0 * 1e9)
        w_p = 0.5 ** (ages_d / HL_PHYS_DAYS)
        w_da = 0.5 ** (ages_d / HL_DA_DAYS)

        m_lin, m_nl = {}, {}
        for tech, col, _ in TECH_SPECS:
            y = h_tr[col].to_numpy(float)
            ok = np.isfinite(y)
            m_lin[tech] = _fit_wls_ridge(X_lin[ok], y[ok], w_p[ok], lam=200.0)
            m_nl[tech] = _fit_wls_ridge(X_nl[ok], y[ok], w_p[ok], lam=600.0)
        y_da = h_tr["da"].to_numpy(float)
        ok_da = np.isfinite(y_da)
        m_da = _fit_wls_ridge(X_lin[ok_da], y_da[ok_da], w_da[ok_da], lam=50.0)

        _FIT_CACHE["week_key"] = day_ord
        _FIT_CACHE["models"] = {"lin": m_lin, "nl": m_nl, "da": m_da}

    models = _FIT_CACHE["models"]

    # Causal HB14 per-UTC-hour bias on recent settled window [gate - HB_DAYS, gate]
    lo_ns = gate_ns - int(HB_DAYS * 86400 * 1e9)
    rec_mask = (t_end_ns <= gate_ns) & (t_end_ns >= lo_ns)
    hb: dict[int, float] = {h: 0.0 for h in range(24)}
    if rec_mask.sum() >= 24:
        h_rec = hist.iloc[np.where(rec_mask)[0]].reset_index(drop=True)
        X_rec, _ = _build_features(h_rec, morn_map)
        d_pred = _pred_wls_ridge(models["da"], X_rec)
        err = h_rec["da"].to_numpy(float) - d_pred
        hrs = h_rec["hour"].to_numpy(int)
        for hh in range(24):
            ok_h = (hrs == hh) & np.isfinite(err)
            if ok_h.sum() >= 3:
                b = float(np.mean(err[ok_h]))
                hb[hh] = float(np.clip(b, -60.0, 60.0))
    return models, hb


def _predict_v2_consensus(day_df: pd.DataFrame, spreads: pd.DataFrame, gate: pd.Timestamp) -> np.ndarray:
    """Compute frozen v2 + 10d EWMA drift (what crowded consensus bots trade)."""
    mod = _load_frozen_v2()
    sp = spreads if len(spreads) else v1.history_spreads()
    rec = v1.recent_spreads(sp, day_df["delivery_utc"].dt.floor("D"))
    d2 = day_df.drop(columns=[c for c in day_df.columns if c.startswith("recent_")]).merge(rec, on="delivery_utc", how="left")
    s_v2, _ = v2core.predict(mod, d2)
    return s_v2


def twoside_ladder(
    r_hat: float, cap_buy: float, cap_sell: float, n: int, lo: float, hi: float
) -> list[tuple[str, float, float]]:
    """Non-crossing Two-Sided Supply Function: n BUY tranches <= R_hat - m, n SELL tranches >= R_hat + m."""
    if not np.isfinite(r_hat) or n < 1:
        return []
    out: list[tuple[str, float, float]] = []
    if cap_buy > 0:
        cap_b = min(cap_buy, QMAX_MW) if QMAX_MW is not None else cap_buy
        vb = float(np.floor(cap_b / n * 1000.0) / 1000.0)
        if vb > 0:
            for i in range(1, n + 1):
                pb = r_hat - HALF_SPREAD - SPAN * (i - 0.5) / n
                out.append(("buy", round(float(min(hi, max(lo, pb))), 2), vb))
    if cap_sell > 0:
        cap_s = min(cap_sell, QMAX_MW) if QMAX_MW is not None else cap_sell
        vs = float(np.floor(cap_s / n * 1000.0) / 1000.0)
        if vs > 0:
            for i in range(1, n + 1):
                ps = r_hat + HALF_SPREAD + SPAN * (i - 0.5) / n
                out.append(("sell", round(float(min(hi, max(lo, ps))), 2), vs))
    return out


def warm() -> str:
    """Warm caches before live rounds so first 20s round runs in < 200 ms.

    If local `live.sqlite3` is absent (e.g. on ramsay's machine), automatically backfills
    the last 150 settled days via read-only GET /api/game/data (~12s once, cached to disk).
    """
    _load_frozen_v2()
    hist = _load_live_history(allow_api_sync=True, backfill_days=150)
    if hist is not None and len(hist) >= 480:
        last_t = hist["delivery_utc"].max()
        _get_models(hist, last_t + pd.Timedelta(hours=13))
    return NAME


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    """Generate two-sided fair-value supply function orders for one round."""
    try:
        # Only use API sync inside live runner (or when SF_V3_API_SYNC=1), never in offline backtests
        runner = getattr(sys.modules.get("__main__"), "__file__", None)
        is_live = bool(runner and Path(runner).resolve() == Path(__file__).with_name("run.py").resolve())
        allow_sync = is_live or os.environ.get("SF_V3_API_SYNC") == "1"
        hist = _load_live_history(target_day=str(brief.get("delivery_day") or ""), allow_api_sync=allow_sync)
        if hist is None or len(hist) < 480:
            return v2rs.decide(brief, spreads)

        products = [pd.Timestamp(p).tz_convert("UTC") for p in brief["products"]]
        o = v1.outlook_from_brief(brief)
        if o is None or not all(p in o.index for p in products):
            return v2rs.decide(brief, spreads)

        day_df = o.loc[products].copy()
        day_df.index.name = "delivery_utc"
        day_df = day_df.reset_index()
        day_df["delivery_utc"] = products
        for tech in ("solar", "wind", "load"):
            vals = [day_df[f"{tech}_{prov}"].to_numpy(float) for prov in PROVIDERS]
            day_df[f"{tech}_da"] = sum(wi * vi for wi, vi in zip(DA_WEIGHTS[tech], vals))

        gate = v2._gate(brief)
        gate_ns = int(gate.as_unit("ns").value)
        morn_map = _morning_error_map(hist, gate_ns)
        models, hb = _get_models(hist, gate)

        X_lin, X_nl = _build_features(day_df, morn_map)
        s_lin = np.zeros(len(day_df))
        s_nl = np.zeros(len(day_df))
        for tech, _, c_mw in TECH_SPECS:
            s_lin += c_mw * _pred_wls_ridge(models["lin"][tech], X_lin)
            s_nl += c_mw * _pred_wls_ridge(models["nl"][tech], X_nl)
        s_v3 = 0.5 * s_lin + 0.5 * s_nl

        d_live = _pred_wls_ridge(models["da"], X_lin)
        hrs = pd.to_datetime(day_df["delivery_utc"], utc=True).dt.hour.to_numpy(int)
        d_fair = d_live + np.array([hb.get(int(hh), 0.0) for hh in hrs])

        if CROWD_DISCOUNT != 0.0:
            s_v2 = _predict_v2_consensus(day_df, spreads, gate)
            s_eff = s_v3 - CROWD_DISCOUNT * s_v2
        else:
            s_eff = s_v3

        r_hat_arr = d_fair + s_eff

        lim = brief["order_constraints"]
        lo = float(lim["price_floor_eur_mwh"])
        hi = float(lim["price_cap_eur_mwh"])
        cap_buy = float(lim.get("max_buy_mw_per_product") or 0.0)
        cap_sell = float(lim.get("max_sell_mw_per_product") or 0.0)
        n = int(lim.get("max_orders_per_side_per_product") or 1)

        orders: list[dict[str, Any]] = []
        for prod_str, hh, r_hat in zip(brief["products"], hrs, r_hat_arr):
            if NIGHT_OFF and int(hh) < 6:
                continue
            for side, price, vol in twoside_ladder(float(r_hat), cap_buy, cap_sell, n, lo, hi):
                orders.append({
                    "delivery_utc": prod_str,
                    "side": side,
                    "price_eur_mwh": price,
                    "volume_mw": vol,
                })
        return orders
    except Exception:
        return v2rs.decide(brief, spreads)
