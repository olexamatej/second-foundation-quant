"""v1 core: gate-time features, ridge fit and the order book rule. Pure functions plus one cached loader.

Kept out of strategy_v1.py on purpose: bot/run.py reloads only the strategy module each round, so the
history cache here survives reloads.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
TECHS = ("solar", "wind", "load")


def providers(cols) -> list[str]:
    """Provider names present for every technology, e.g. ['forecaster_1', ...]."""
    import re

    sets = [{c[len(t) + 1:] for c in cols if c.startswith(t + "_") and not c.endswith("_mw")} for t in TECHS]
    # drop derived columns (per-run '_l<lead>', DA view 'da', revision 'rev') that research frames add
    return sorted(p for p in set.intersection(*sets) if not re.search(r"_l\d+$", p) and p not in {"da", "rev"})


def features(df: pd.DataFrame, provs: list[str]) -> pd.DataFrame:
    """Gate-time features per hourly row; needs delivery_utc and the outlook columns only.

    Spread ≈ supply-stack slope × (actual − market-implied residual load). The market clears on roughly the
    provider mean, so provider deviations from the mean carry the 'best provider vs market' signal; they are
    interacted with system tightness because the price slope depends on where on the merit order we are.
    """
    t = pd.to_datetime(df["delivery_utc"], utc=True)
    h = t.dt.hour.to_numpy()
    out = {f"h{k}": (h == k).astype(float) for k in range(24)}
    out["weekend"] = (t.dt.dayofweek >= 5).to_numpy().astype(float)
    mean = {tech: df[[f"{tech}_{p}" for p in provs]].mean(axis=1).to_numpy() for tech in TECHS}
    rl = mean["load"] - mean["solar"] - mean["wind"]
    thermal = df["thermal_announced_mw"].to_numpy()
    margin = (thermal - rl) / 1000.0  # GW of thermal headroom over forecast residual load
    out["margin"] = margin
    out["margin2"] = np.clip(margin, -40, 40) ** 2 / 10
    out["rl"] = rl / 1000.0
    out["solar_cf"] = mean["solar"] / df["solar_installed_mw"].to_numpy()
    out["wind_cf"] = mean["wind"] / df["wind_installed_mw"].to_numpy()
    tight = 1.0 / (1.0 + np.exp((margin - 14.0) / 3.0))  # 1 when headroom is small (steep stack)
    for tech in TECHS:
        sgn = 1.0 if tech == "load" else -1.0  # residual-load sign
        for p in provs:
            dev = sgn * (df[f"{tech}_{p}"].to_numpy() - mean[tech]) / 1000.0
            out[f"{tech}_{p}"] = dev
            out[f"{tech}_{p}_t"] = dev * tight
        disp = df[[f"{tech}_{p}" for p in provs]].std(axis=1).to_numpy() / 1000.0
        out[f"{tech}_disp"] = disp
        out[f"{tech}_disp_t"] = disp * tight
    for c in ("gas", "coal", "co2"):  # fuel/carbon for the delivery day, if the caller joined them
        if c in df.columns:
            out[c] = df[c].to_numpy() / 100.0
    if "gas" in df.columns and "co2" in df.columns:
        ccgt = (2.0 * df["gas"].to_numpy() + 0.37 * df["co2"].to_numpy()) / 100.0  # CCGT marginal cost
        out["ccgt"] = ccgt
        out["ccgt_t"] = ccgt * tight
    for c in [c for c in df.columns if c.startswith("recent_")]:  # trailing realised spreads
        out[c] = df[c].to_numpy()
    return pd.DataFrame(out, index=df.index)


def fuel_for_days(quotes: pd.DataFrame, days: pd.Series) -> pd.DataFrame:
    """gas/coal/co2 for maturity d from the latest quote with trade_date <= gate(d) = d−1 12:00 UTC.

    quotes: commodity, trade_date, delivery_date, price. days: UTC-midnight delivery days. Returns one row per
    distinct day (column delivery_day_ts), NaN where no quote exists.
    """
    q = quotes.copy()
    q["trade_date"] = pd.to_datetime(q["trade_date"], utc=True)
    q["delivery_date"] = pd.to_datetime(q["delivery_date"], utc=True)
    ud = pd.Series(sorted(pd.to_datetime(days, utc=True).unique()), name="delivery_day_ts")
    out = pd.DataFrame({"delivery_day_ts": ud})
    for c, g in q.groupby("commodity"):
        g = g.sort_values("trade_date")
        vals = []
        for d in ud:
            gate = d - pd.Timedelta(hours=12)
            m = g[(g["delivery_date"] == d) & (g["trade_date"] <= gate)]
            vals.append(m["price"].iloc[-1] if len(m) else np.nan)
        out[c] = vals
    return out


def recent_spreads(spreads: pd.DataFrame, days: pd.Series, windows=(14, 60)) -> pd.DataFrame:
    """Per (delivery day d, hour) trailing mean spread over days [d−1−N, d−2] (d−1 may be unsettled at gate).

    spreads: delivery_utc, spread. Returns delivery_utc (all 24 hours of each requested day) + recent_h{N}
    (same hour) + recent_d7 (all hours, last 7 days).
    """
    s = spreads.dropna(subset=["spread"]).copy()
    s["delivery_utc"] = pd.to_datetime(s["delivery_utc"], utc=True)
    s["d"] = s["delivery_utc"].dt.floor("D")
    s["h"] = s["delivery_utc"].dt.hour
    want = pd.DatetimeIndex(sorted(pd.to_datetime(days, utc=True).unique()))
    allidx = pd.date_range(min(s["d"].min(), want.min()), max(s["d"].max(), want.max()), freq="D")
    piv = s.pivot_table(index="d", columns="h", values="spread", aggfunc="mean").reindex(allidx)
    res = {}
    for n in windows:
        res[f"recent_h{n}"] = piv.rolling(n, min_periods=max(3, n // 3)).mean().shift(2)
    daymean = piv.mean(axis=1).rolling(7, min_periods=3).mean().shift(2)
    rows = []
    for d in want:
        for h in range(24):
            r = {"delivery_utc": d + pd.Timedelta(hours=h)}
            for k, v in res.items():
                r[k] = v.at[d, h] if h in v.columns else np.nan
            r["recent_d7"] = daymean.get(d, np.nan)
            rows.append(r)
    return pd.DataFrame(rows).fillna(0.0)


def ridge_fit(X: np.ndarray, y: np.ndarray, lam: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Ridge on standardised columns (intercept-free: hour dummies span it). Returns (beta, mu, sd)."""
    mu = X.mean(0)
    sd = X.std(0)
    sd[sd == 0] = 1.0
    is_dummy = np.all((X == 0) | (X == 1), axis=0)
    mu[is_dummy], sd[is_dummy] = 0.0, 1.0
    Z = (X - mu) / sd
    beta = np.linalg.solve(Z.T @ Z + lam * np.eye(Z.shape[1]), Z.T @ y)
    return beta, mu, sd


def ridge_predict(model: tuple[np.ndarray, np.ndarray, np.ndarray], X: np.ndarray) -> np.ndarray:
    beta, mu, sd = model
    return ((X - mu) / sd) @ beta


@lru_cache(maxsize=1)
def load_history(root: str = str(ROOT / "data" / "history")) -> pd.DataFrame:
    """prices_hourly from the newest history archive (outlook columns + DA + realised), finished rows only."""
    files = sorted(Path(root).glob("*/prices_hourly/*.parquet"))
    newest = max({f.parents[1] for f in files}, key=lambda p: p.stat().st_mtime)
    df = pd.concat([pd.read_parquet(f) for f in sorted(newest.glob("prices_hourly/*.parquet"))], ignore_index=True)
    df["delivery_utc"] = pd.to_datetime(df["delivery_utc"], utc=True)
    return df.dropna(subset=["realised_price_eur_mwh", "day_ahead_price_eur_mwh"]).reset_index(drop=True)


# ---------- live/backtest glue (cached; survives bot/run.py's reload of the strategy module) ----------

def history_spreads() -> pd.DataFrame:
    h = load_history()
    return pd.DataFrame({"delivery_utc": h["delivery_utc"], "spread": h["spread_eur_mwh"]})


@lru_cache(maxsize=1)
def training_set() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, list[str]]:
    """(delivery_utc ns int64, X, spread, DA, feature names) over the whole finished history."""
    h = load_history()
    days = h["delivery_utc"].dt.floor("D")
    h = h.merge(recent_spreads(history_spreads(), days), on="delivery_utc", how="left")
    F = features(h, providers(h.columns))
    t = h["delivery_utc"].astype("int64").to_numpy()
    return (t, F.to_numpy(), h["spread_eur_mwh"].to_numpy(), h["day_ahead_price_eur_mwh"].to_numpy(),
            list(F.columns))


@lru_cache(maxsize=4)
def fitted(cutoff_ns: int, lam: float) -> tuple[tuple, tuple, list[str]]:
    """Spread and DA ridge models trained on rows with delivery_utc < cutoff (walk-forward safe)."""
    t, X, ys, yd, names = training_set()
    tr = t < cutoff_ns
    return ridge_fit(X[tr], ys[tr], lam), ridge_fit(X[tr], yd[tr], lam), names


@lru_cache(maxsize=1)
def history_outlook() -> pd.DataFrame:
    """outlook_hourly from the newest archive (gate-time info, also for days without outcomes)."""
    files = sorted((ROOT / "data" / "history").glob("*/outlook_hourly/*.parquet"))
    newest = max({f.parents[1] for f in files}, key=lambda p: p.stat().st_mtime)
    o = pd.concat([pd.read_parquet(f) for f in sorted(newest.glob("outlook_hourly/*.parquet"))], ignore_index=True)
    o["delivery_utc"] = pd.to_datetime(o["delivery_utc"], utc=True)
    return o.drop_duplicates("delivery_utc", keep="last").set_index("delivery_utc")


def outlook_from_brief(brief: dict) -> pd.DataFrame | None:
    """Hourly outlook rows from brief['outlook'] (list of dicts or {'rows': [...]}); None if absent/incomplete."""
    rows = brief.get("outlook")
    if isinstance(rows, dict):
        rows = rows.get("rows") or rows.get("data")
    if not rows:
        return None
    o = pd.DataFrame(rows)
    key = "delivery_utc" if "delivery_utc" in o.columns else "delivery_start" if "delivery_start" in o.columns else None
    if key is None:
        return None
    o["delivery_utc"] = pd.to_datetime(o[key], utc=True).dt.floor("h")  # 15-min rows average into the hour
    num = o.select_dtypes("number").columns
    o = o.groupby("delivery_utc")[list(num)].mean()
    need = {"thermal_announced_mw", "solar_installed_mw", "wind_installed_mw"}
    if not need <= set(o.columns) or not providers(o.columns):
        return None
    return o
