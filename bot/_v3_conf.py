"""v3-conf: confidence sizing wrapped around v2's prediction (bot/strategy_v2.predict, not modified).

v2 sizes every hour as if Ŝ were the true spread: q = min(L, |Ŝ|/(2K)). With noise in Ŝ the expected-profit
optimum shrinks Ŝ toward its realised mean: E[S | Ŝ] ≈ b_h·Ŝ, b_h = OOS calibration slope per UTC hour.
Rules (pure, per hour):
  shrink : s_eff = b_h·Ŝ, q = min(L, |s_eff|/(2K))            (ladder prices from s_eff)
  mv     : s_eff = b_h·Ŝ, q = min(L, |s_eff|/(2K + 2λσ_h²))   (mean-variance with impact)
  skip   : like shrink, but q = 0 when |Ŝ|/σ_h < z
b_h and σ_h come only from v2's walk-forward out-of-sample residuals of finished hours (`conf_table`).
Live: the table is fixed from the archive's recorded walk-forward (runs/research/v3_conf/pred_*.parquet).
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

K_REAL = 0.0195
MIN_TRANCHE_MW = 1.0
ROOT = Path(__file__).resolve().parents[1]
RULE = os.environ.get("SF_V3C_RULE", "shrink")
WINDOW_D = int(os.environ.get("SF_V3C_WINDOW", "120"))
LAMBDA = float(os.environ.get("SF_V3C_LAMBDA", "0"))
Z_SKIP = float(os.environ.get("SF_V3C_Z", "0"))


def ladder_q(s: float, d: float, q: float, n: int, lo: float, hi: float) -> list[tuple[str, float, float]]:
    """strategy_v2.ladder with the total MW q given: n tranches of q/n, tranche i at d + sgn(|s| − 2K(i−½)q/n)."""
    if not (np.isfinite(s) and np.isfinite(d) and np.isfinite(q)) or s == 0 or q <= 0:
        return []
    sgn = 1.0 if s > 0 else -1.0
    m = max(1, min(n, int(q // MIN_TRANCHE_MW)))
    vol = np.floor(q / m * 1000) / 1000
    if vol <= 0:
        return []
    side = "buy" if sgn > 0 else "sell"
    return [(side, round(float(min(hi, max(lo, d + sgn * (abs(s) - 2 * K_REAL * (i - 0.5) * q / m)))), 2), float(vol))
            for i in range(1, m + 1)]


def conf_table(resid: pd.DataFrame, asof: pd.Timestamp, window_d: int) -> pd.DataFrame:
    """Per UTC hour: slope b (S on Ŝ through 0, clipped to [0, 1]) and σ = rms(S − b·Ŝ).

    resid: delivery_utc, s_hat, spread (v2 OOS predictions). Uses hours that ended by `asof`, last window_d days.
    """
    t = resid["delivery_utc"]
    r = resid[(t + pd.Timedelta(hours=1) <= asof) & (t >= asof - pd.Timedelta(days=window_d))]
    r = r[np.isfinite(r["spread"]) & np.isfinite(r["s_hat"])]
    h = r["delivery_utc"].dt.hour
    g = pd.DataFrame({"h": h, "ss": r["s_hat"] * r["spread"], "s2": r["s_hat"] ** 2, "y": r["spread"],
                      "x": r["s_hat"]}).groupby("h")
    b = (g["ss"].sum() / g["s2"].sum()).clip(0.0, 1.0)
    tab = pd.DataFrame({"b": b}).reindex(range(24)).fillna(1.0)
    e = r["spread"] - tab["b"].reindex(h).to_numpy() * r["s_hat"]
    tab["sigma"] = np.sqrt((e ** 2).groupby(h).mean()).reindex(range(24))
    tab["sigma"] = tab["sigma"].fillna(tab["sigma"].median() if tab["sigma"].notna().any() else 40.0)
    return tab


def size(s_hat: np.ndarray, hour: np.ndarray, tab: pd.DataFrame, limit: float, rule: str = RULE,
         lam: float = LAMBDA, z: float = Z_SKIP) -> tuple[np.ndarray, np.ndarray]:
    """(s_eff, q MW) per hour. rule 'v2' reproduces strategy_v2's sizing."""
    s_hat = np.asarray(s_hat, float)
    if rule == "v2":
        return s_hat, np.minimum(limit, np.abs(s_hat) / (2 * K_REAL))
    b = tab["b"].to_numpy()[hour]
    sig = tab["sigma"].to_numpy()[hour]
    s_eff = b * s_hat
    denom = 2 * K_REAL + (2 * lam * sig ** 2 if rule == "mv" else 0.0)
    q = np.minimum(limit, np.abs(s_eff) / denom)
    if rule == "skip":
        q = np.where(np.abs(s_hat) / sig < z, 0.0, q)
    return s_eff, q


@lru_cache(maxsize=2)
def live_table(feeds: bool) -> pd.DataFrame:
    """Table fixed from the recorded walk-forward over the archive (training window only)."""
    f = ROOT / "runs" / "research" / "v3_conf" / ("pred_feeds.parquet" if feeds else "pred_nofeeds.parquet")
    r = pd.read_parquet(f, columns=["delivery_utc", "s_hat", "spread"])
    r["delivery_utc"] = pd.to_datetime(r["delivery_utc"], utc=True)
    return conf_table(r, r["delivery_utc"].max() + pd.Timedelta(hours=1), WINDOW_D)


def decide(brief: dict[str, Any], spreads: pd.DataFrame) -> list[dict[str, Any]]:
    from bot import strategy_v2

    pred = strategy_v2.predict(brief, spreads)
    if pred is None:
        return strategy_v2.decide(brief, spreads)  # never bot.strategy (pitfall R1)
    lim = brief["order_constraints"]
    lo, hi = lim["price_floor_eur_mwh"], lim["price_cap_eur_mwh"]
    n = int(lim.get("max_orders_per_side_per_product") or 1)
    hour = pd.to_datetime(pred["delivery_utc"], utc=True).dt.hour.to_numpy()
    try:
        tab = live_table(bool(brief.get("_forecasts")))
    except Exception:  # missing/broken table: plain v2
        return strategy_v2.decide(brief, spreads)
    orders = []
    for product, r, h in zip(brief["products"], pred.itertuples(index=False), hour):
        side = "buy" if r.s_hat > 0 else "sell"
        cap = float(lim.get(f"max_{side}_mw_per_product") or 0.0)
        s_eff, q = size(np.array([r.s_hat]), np.array([h]), tab, cap)
        for sd, price, vol in ladder_q(float(s_eff[0]), r.d_hat, float(q[0]), n, lo, hi):
            orders.append({"delivery_utc": product, "side": sd, "price_eur_mwh": price, "volume_mw": vol})
    return orders
