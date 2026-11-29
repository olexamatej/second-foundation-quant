"""Stage 0 screen for the wind-shortfall SELL->BUY flip. It trades exactly the live reference (orders unchanged).

Per scored hour where the reference net-SELLs, a walk-forward logistic model gives P(common wind shortfall) from
gate-known inputs only. The screen prints, to stderr as one `FLIP_SCREEN {json}` line per fit_predict call, how
flagged hours (P >= threshold) did: count, distinct days, mean realised spread (a sell loses when spread > 0, so a flip
would gain `spread` per MWh), share with spread > 0 and its Wilson lower bound, AUC, by panel and month. Nothing here
changes an order. Archive hours are labelled by the wind outcome too; live hours have no wind actuals in the panel,
so they are scored on the realised spread sign only.

Features per hour (GW unless stated): mean provider capacity factor, lowest and highest provider minus the DA blend,
provider dispersion, DA capacity factor and its square, 4 hour-block dummies, and `wind_rev` when the whole day has it.
Archive hours use a model refit monthly on rows more than one day before the month start; live hours use the model
fit on the whole archive. Event: realised wind - DA-blend wind < -1000 MW.
"""

from __future__ import annotations

import json
import sys
from functools import lru_cache

import numpy as np
import pandas as pd

from bot import _v2_core as v2, strategy_v2
from bot.features import PROVIDERS, da_blend
from sf_harness.problems.live_market import PRICE, SETTLEMENT
from sf_harness.strategies.live_bots import BotOrders

THRESHOLDS = (0.5, 0.6, 0.7, 0.8)
PRIMARY = 0.7
SHORTFALL_MW = -1000.0
ARCHIVE_END = pd.Timestamp("2025-01-01", tz="UTC")
LAM = 1.0


def features(df: pd.DataFrame, use_rev: bool) -> np.ndarray:
    t = pd.to_datetime(df["delivery_utc"], utc=True)
    h = t.dt.hour.to_numpy()
    cols = np.column_stack([df[f"wind_{p}"].to_numpy(float) for p in PROVIDERS])
    da = da_blend(df.reset_index(drop=True))["wind_da"].to_numpy(float)
    cap = df["wind_installed_mw"].to_numpy(float)
    out = [
        cols.mean(1) / cap,
        (cols.min(1) - da) / 1000.0,
        (cols.max(1) - da) / 1000.0,
        cols.std(1) / 1000.0,
        da / cap,
        (da / cap) ** 2,
        *[((h // 6) == b).astype(float) for b in range(1, 4)],  # block 0 is the baseline
    ]
    if use_rev:
        out.append(df["wind_rev"].to_numpy(float) / 1000.0)
    return np.column_stack(out)


def fit_logistic(X: np.ndarray, y: np.ndarray):
    mu, sd = X.mean(0), X.std(0)
    sd[sd == 0] = 1.0
    Z = np.column_stack([np.ones(len(X)), (X - mu) / sd])
    w = np.zeros(Z.shape[1])
    reg = LAM * np.eye(Z.shape[1])
    reg[0, 0] = 0.0
    for _ in range(30):
        p = 1 / (1 + np.exp(-np.clip(Z @ w, -30, 30)))
        grad = Z.T @ (p - y) + reg @ w
        hess = (Z * (p * (1 - p))[:, None]).T @ Z + reg + 1e-9 * np.eye(len(w))
        step = np.linalg.solve(hess, grad)
        w -= step
        if np.abs(step).max() < 1e-7:
            break
    return w, mu, sd


def predict_logistic(model, X: np.ndarray) -> np.ndarray:
    w, mu, sd = model
    return 1 / (1 + np.exp(-np.clip(np.column_stack([np.ones(len(X)), (X - mu) / sd]) @ w, -30, 30)))


@lru_cache(maxsize=1)
def _history():
    h = v2.history_frame().reset_index()
    h = h.dropna(subset=["wind_mw"] + [f"wind_{p}" for p in PROVIDERS] + ["wind_installed_mw"]).reset_index(drop=True)
    h["delivery_utc"] = pd.to_datetime(h["delivery_utc"], utc=True)
    h["shortfall"] = (h["wind_mw"] - da_blend(h)["wind_da"] < SHORTFALL_MW).astype(float)
    return h


@lru_cache(maxsize=64)
def _model(cutoff_ns: int, use_rev: bool):
    h = _history()
    tr = h[h["delivery_utc"] < pd.Timestamp(cutoff_ns, tz="UTC")]
    if use_rev:
        tr = tr[tr["wind_rev"].notna()]
    if len(tr) < 2000 or tr["shortfall"].nunique() < 2:
        return None
    return fit_logistic(features(tr, use_rev), tr["shortfall"].to_numpy())


def wilson_lower(k: int, n: int) -> float:
    if n == 0:
        return float("nan")
    p, z = k / n, 1.96
    return float((p + z * z / (2 * n) - z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n))


def auc(score: np.ndarray, label: np.ndarray) -> float:
    pos = label > 0
    if pos.sum() == 0 or (~pos).sum() == 0:
        return float("nan")
    ranks = pd.Series(score).rank().to_numpy()
    return float((ranks[pos].sum() - pos.sum() * (pos.sum() + 1) / 2) / (pos.sum() * (~pos).sum()))


def _screen(frame: pd.DataFrame, actions: np.ndarray) -> dict:
    rows = []
    for position in range(0, len(frame), 24):
        day = frame.iloc[position:position + 24]
        gate = day["gate"].iloc[0]
        dframe = strategy_v2.day_frame(gate.brief, gate.spreads)
        if dframe is None or len(dframe) != 24:
            continue
        use_rev = bool(dframe["wind_rev"].notna().all()) if "wind_rev" in dframe else False
        t0 = pd.Timestamp(day["delivery_utc"].iloc[0])
        if t0 < ARCHIVE_END:
            cutoff = t0.normalize().replace(day=1) - pd.Timedelta(days=1)
        else:
            cutoff = ARCHIVE_END - pd.Timedelta(days=1)
        model = _model(cutoff.value, use_rev)
        if model is None:
            continue
        p = predict_logistic(model, features(dframe.reset_index(drop=True), use_rev))
        net = (actions[position:position + 24, :, 0] * actions[position:position + 24, :, 2]).sum(1)
        spread = day[SETTLEMENT].to_numpy(float) - day[PRICE].to_numpy(float)
        hist = _history().set_index("delivery_utc")
        for i in range(24):
            ts = pd.Timestamp(day["delivery_utc"].iloc[i])
            short = float(hist["shortfall"].get(ts, np.nan)) if t0 < ARCHIVE_END else np.nan
            rows.append((ts, p[i], net[i], spread[i], short, use_rev))
    d = pd.DataFrame(rows, columns=["t", "p", "net", "spread", "short", "rev"])
    out = {"hours_scored": len(d), "rev_share": float(d["rev"].mean()) if len(d) else None}
    for panel, sel in (("archive", d["t"] < ARCHIVE_END), ("live", d["t"] >= ARCHIVE_END)):
        e = d[sel & (d["net"] < 0)]  # reference net-sells
        res = {"eligible_sell_hours": len(e), "base_rate_spread_pos": float((e["spread"] > 0).mean()) if len(e) else None,
               "auc_spread_pos": auc(e["p"].to_numpy(), (e["spread"] > 0).astype(float).to_numpy()) if len(e) else None}
        if panel == "archive":
            res["auc_shortfall"] = auc(e["p"].to_numpy(), e["short"].fillna(0).to_numpy())
            res["base_rate_shortfall"] = float(e["short"].mean()) if len(e) else None
        for th in THRESHOLDS:
            f = e[e["p"] >= th]
            k = int((f["spread"] > 0).sum())
            r = {"n": len(f), "days": int(f["t"].dt.floor("D").nunique()),
                 "mean_spread": float(f["spread"].mean()) if len(f) else None,
                 "pos_share": k / len(f) if len(f) else None, "pos_wilson_lo": wilson_lower(k, len(f))}
            if panel == "archive":
                ks = int(f["short"].sum())
                r["shortfall_share"] = ks / len(f) if len(f) else None
                r["shortfall_wilson_lo"] = wilson_lower(ks, len(f))
            if th == PRIMARY:
                r["by_month_n"] = {str(m): int(c) for m, c in f.groupby(f["t"].dt.strftime("%Y-%m")).size().items()}
            res[f"p>={th}"] = r
        out[panel] = res
    return out


class WindFlipScreen(BotOrders):
    DEFAULTS = {}

    def __init__(self):
        super().__init__("active")
        self.name = "wind_flip_screen"

    def fit_predict(self, split, params):
        actions = super().fit_predict(split, params)
        try:
            print("FLIP_SCREEN " + json.dumps(_screen(split.test_df, actions), default=str), file=sys.stderr, flush=True)
        except Exception as error:  # diagnostic only: never fail the control run
            print(f"FLIP_SCREEN_ERROR {type(error).__name__}: {error}", file=sys.stderr, flush=True)
        return actions


STRATEGY = WindFlipScreen()
