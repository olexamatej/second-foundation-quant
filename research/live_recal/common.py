"""Shared loaders for research/live_recal (read-only on repo data and /tmp/sfx/snap)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bot.features import DA_WEIGHTS, SPREAD_PER_MW  # noqa: E402

CACHE = ROOT / "research/scripts/live_impact/cache"
SNAP = Path("/tmp/sfx/snap")
PROV = ["forecaster_1", "forecaster_2", "forecaster_3", "forecaster_4"]
K_SELF = 0.028  # EUR/MWh per MW (DA 0.0087 + imbalance 0.0195)


def live_hours() -> pd.DataFrame:
    """Hourly live outlook + market + realised fundamentals from cached get_round_data (latest file wins)."""
    rows = {}
    for f in sorted(CACHE.glob("data_*.json")):
        d = json.loads(f.read_text())
        mk = {r["delivery_start"]: r for r in d["market"]}
        rf = {r["delivery_start"]: r for r in d["realised_fundamentals"]}
        for o in d["outlook"]:
            k = o["delivery_start"]
            m, r = mk.get(k, {}), rf.get(k, {})
            if not (m.get("realised_available") and r.get("realised_available")):
                continue
            rows[k] = {**o, **{kk: v for kk, v in m.items() if kk not in ("delivery_start", "delivery_end")},
                       **{kk: v for kk, v in r.items() if kk not in ("delivery_start", "delivery_end", "realised_available")}}
    df = pd.DataFrame(rows.values())
    df["t"] = pd.to_datetime(df["delivery_start"], utc=True)
    df = df.sort_values("t", ignore_index=True)
    df["day"] = df["t"].dt.strftime("%Y-%m-%d")
    df["hour"] = df["t"].dt.hour
    df = df.rename(columns={"day_ahead_price_eur_mwh": "da", "settlement_price_eur_mwh": "realised",
                            "spread_eur_mwh": "spread"})
    return add_views(df)


def add_views(df: pd.DataFrame, weights: dict | None = None) -> pd.DataFrame:
    w = weights or DA_WEIGHTS
    df = df.copy()
    for tech in ("solar", "wind", "load"):
        df[f"{tech}_view"] = sum(wi * df[f"{tech}_{p}"] for wi, p in zip(w[tech], PROV))
    df["d_solar"] = df["solar_mw"] - df["solar_view"]
    df["d_wind"] = df["wind_mw"] - df["wind_view"]
    df["d_load"] = df["demand_mw"] - df["load_view"]
    df["d_thermal"] = df["thermal_available_mw"] - df["thermal_announced_mw"]
    return df


def live_curves() -> pd.DataFrame:
    """Per live hour: supply offered at price <= 0 and min demand (at the top price)."""
    out = []
    for f in sorted(CACHE.glob("curves_*.json")):
        d = json.loads(f.read_text())
        for p in d["products"]:
            pr = np.asarray(p["price_eur_mwh"], float)
            sup = np.asarray(p["cumulative_supply_mw"], float)
            dem = np.asarray(p["cumulative_demand_mw"], float)
            i0 = np.searchsorted(pr, 0.0, side="right") - 1
            out.append({"t": pd.Timestamp(p["delivery_start"]).tz_convert("UTC"),
                        "sup_le0": float(sup[i0]) if i0 >= 0 else 0.0,
                        "sup_lt_neg50": float(sup[np.searchsorted(pr, -50.0, side="right") - 1]) if pr[0] <= -50 else 0.0,
                        "dem_min": float(dem.min()), "dem_max": float(dem.max()), "sup_max": float(sup.max())})
    return pd.DataFrame(out).drop_duplicates("t", keep="last")


def snap_live() -> pd.DataFrame:
    """Hourly live DA/realised from the frozen snapshot (latest non-voided revision per day) joined with live Ŝ."""
    by_day = {}
    for line in (SNAP / "pnl.jsonl").read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("voided_by"):
            continue
        key = r["day"]
        if key not in by_day or (r.get("submitted_utc", ""), r.get("revision", 0)) >= (by_day[key].get("submitted_utc", ""), by_day[key].get("revision", 0)):
            by_day[key] = r
    rows = []
    for d, r in by_day.items():
        for h in r["hours"]:
            if h.get("realised") is None or h.get("da") is None:
                continue
            rows.append({"t": pd.Timestamp(f"{d} {int(h['hour']):02d}:00", tz="UTC"), "da": float(h["da"]),
                         "realised": float(h["realised"]), "strategy": r.get("strategy"),
                         "side": h.get("side"), "filled": h.get("filled"), "pnl": h.get("pnl")})
    sp = pd.DataFrame(rows).drop_duplicates("t", keep="last")
    sp["spread"] = sp["realised"] - sp["da"]
    sh = []
    for line in (SNAP / "v2rb_shat.jsonl").read_text().splitlines():
        try:
            j = json.loads(line)
            sh.append((pd.Timestamp(j["delivery_utc"]).tz_convert("UTC"), float(j["s_hat"])))
        except Exception:
            pass
    sh = pd.DataFrame(sh, columns=["t", "s_hat"]).drop_duplicates("t", keep="last")
    df = sp.merge(sh, on="t", how="inner").sort_values("t", ignore_index=True)
    df["day"] = df["t"].dt.strftime("%Y-%m-%d")
    df["hour"] = df["t"].dt.hour
    return df


def cluster_ols(X: np.ndarray, y: np.ndarray, groups: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """OLS with cluster-robust (by group) standard errors."""
    XtX_inv = np.linalg.pinv(X.T @ X)
    b = XtX_inv @ X.T @ y
    e = y - X @ b
    meat = np.zeros((X.shape[1], X.shape[1]))
    for g in np.unique(groups):
        m = groups == g
        s = X[m].T @ e[m]
        meat += np.outer(s, s)
    G = len(np.unique(groups))
    n, k = X.shape
    c = G / (G - 1) * (n - 1) / (n - k)
    V = c * XtX_inv @ meat @ XtX_inv
    return b, np.sqrt(np.diag(V))


def tstat(x) -> float:
    a = np.asarray(x, float)
    a = a[np.isfinite(a)]
    if len(a) < 2 or a.std(ddof=1) == 0:
        return 0.0
    return float(a.mean() / a.std(ddof=1) * np.sqrt(len(a)))


def hist_hours() -> pd.DataFrame:
    from bot.features import load_category
    d = next((ROOT / "data/history").glob("*/"))
    h = load_category(d, "prices_hourly").rename(columns={"day_ahead_price_eur_mwh": "da",
                                                          "realised_price_eur_mwh": "realised",
                                                          "spread_eur_mwh": "spread"})
    h["t"] = pd.to_datetime(h["delivery_utc"], utc=True)
    h["day"] = h["t"].dt.strftime("%Y-%m-%d")
    h["hour"] = h["t"].dt.hour
    h = h.dropna(subset=["spread", "solar_mw"]).reset_index(drop=True)
    return add_views(h)
